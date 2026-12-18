"""CareBridge database connectivity.

A small DB-API-style layer over PostgreSQL. It uses psycopg2 when that package is installed
(the usual case on a developer machine) and otherwise binds directly to libpq, PostgreSQL's
own C client library, through ctypes (the case in our build sandbox, where no driver
package could be installed). Both paths expose the same API:

    db = Database(dsn)                       # e.g. postgresql://user:pw@host:5432/postgres
    with db.transaction() as cx:             # BEGIN ... COMMIT, or ROLLBACK on error
        rows = cx.query("SELECT ... WHERE id = $1", [42])     # list of dicts
        cx.execute("UPDATE ...", [...])                        # returns affected row count

Placeholders are PostgreSQL-native ($1, $2, ...). Values are sent as parameters, never
spliced into SQL text, so user input cannot change a statement (no SQL injection).
"""
from __future__ import annotations

import ctypes
import ctypes.util
import datetime as dt
import decimal
import json
import os
import re
import threading
import time
from contextlib import contextmanager

try:                                   # preferred driver when available
    import psycopg2                    # type: ignore
    import psycopg2.extras             # type: ignore
except Exception:                      # pragma: no cover - sandbox path
    psycopg2 = None


class DatabaseError(Exception):
    """Raised for any error reported by PostgreSQL; .sqlstate holds the SQLSTATE code."""

    def __init__(self, message: str, sqlstate: str | None = None):
        super().__init__(message.strip())
        self.sqlstate = sqlstate


# ----------------------------------------------------------------------------- value adapters
class Json:
    """Marks a value to be sent as JSON (needed for lists stored in json/jsonb columns)."""

    def __init__(self, value):
        self.value = value


def _json_default(o):
    if isinstance(o, decimal.Decimal):
        return float(o)
    if isinstance(o, (dt.date, dt.datetime)):
        return o.isoformat()
    return str(o)


def to_param(v):
    """Python value -> text parameter for PostgreSQL (None stays None = SQL NULL)."""
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return v.isoformat()
    if isinstance(v, Json):
        return json.dumps(v.value, default=_json_default)
    if isinstance(v, dict):
        return json.dumps(v, default=_json_default)
    if isinstance(v, (list, tuple, set)):                      # PostgreSQL array literal
        return "{" + ",".join("NULL" if x is None else
                              '"' + to_param(x).replace('\\', '\\\\').replace('"', '\\"') + '"' for x in v) + "}"
    return str(v)


def _parse_ts(s: str):
    s = s.replace(" ", "T", 1)
    if re.search(r"[+-]\d\d$", s):
        s += ":00"
    return dt.datetime.fromisoformat(s)


def _text_array(s: str) -> list:
    """Parse a PostgreSQL text[] literal such as {a,"b c",NULL}."""
    out, cur, quoted, i, inner = [], "", False, 0, s[1:-1]
    if not inner:
        return []
    while i < len(inner):
        ch = inner[i]
        if quoted:
            if ch == "\\":
                i += 1
                cur += inner[i]
            elif ch == '"':
                quoted = False
            else:
                cur += ch
        elif ch == '"':
            quoted = True
            cur = cur or ""
            cur += ""
        elif ch == ",":
            out.append(None if cur == "NULL" else cur)
            cur = ""
        else:
            cur += ch
        i += 1
    out.append(None if cur == "NULL" else cur)
    return out


_DECODERS = {
    16: lambda s: s == "t",                                   # bool
    20: int, 21: int, 23: int, 26: int,                        # int8, int2, int4, oid
    700: float, 701: float,                                    # float4, float8
    1700: decimal.Decimal,                                     # numeric
    1082: dt.date.fromisoformat,                               # date
    1114: _parse_ts, 1184: _parse_ts,                          # timestamp, timestamptz
    114: json.loads, 3802: json.loads,                         # json, jsonb
    1007: lambda s: [None if x == "NULL" else int(x) for x in s.strip("{}").split(",") if x],   # int4[]
    1016: lambda s: [None if x == "NULL" else int(x) for x in s.strip("{}").split(",") if x],   # int8[]
    1009: _text_array, 1015: _text_array,                                                         # text[], varchar[]
}


# ----------------------------------------------------------------------------- libpq binding
class _LibPQ:
    _lib = None

    @classmethod
    def lib(cls):
        if cls._lib is None:
            name = ctypes.util.find_library("pq") or "libpq.so.5"
            lib = ctypes.CDLL(name)
            vp, cp, ci = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
            lib.PQconnectdb.restype, lib.PQconnectdb.argtypes = vp, [cp]
            lib.PQstatus.restype, lib.PQstatus.argtypes = ci, [vp]
            lib.PQerrorMessage.restype, lib.PQerrorMessage.argtypes = cp, [vp]
            lib.PQfinish.argtypes = [vp]
            lib.PQexecParams.restype = vp
            lib.PQexecParams.argtypes = [vp, cp, ci, vp, ctypes.POINTER(cp), vp, vp, ci]
            lib.PQresultStatus.restype, lib.PQresultStatus.argtypes = ci, [vp]
            lib.PQresultErrorMessage.restype, lib.PQresultErrorMessage.argtypes = cp, [vp]
            lib.PQresultErrorField.restype, lib.PQresultErrorField.argtypes = cp, [vp, ci]
            lib.PQntuples.restype, lib.PQntuples.argtypes = ci, [vp]
            lib.PQnfields.restype, lib.PQnfields.argtypes = ci, [vp]
            lib.PQfname.restype, lib.PQfname.argtypes = cp, [vp, ci]
            lib.PQftype.restype, lib.PQftype.argtypes = ctypes.c_uint, [vp, ci]
            lib.PQgetvalue.restype, lib.PQgetvalue.argtypes = ctypes.POINTER(ctypes.c_char), [vp, ci, ci]
            lib.PQgetlength.restype, lib.PQgetlength.argtypes = ci, [vp, ci, ci]
            lib.PQgetisnull.restype, lib.PQgetisnull.argtypes = ci, [vp, ci, ci]
            lib.PQcmdTuples.restype, lib.PQcmdTuples.argtypes = cp, [vp]
            lib.PQclear.argtypes = [vp]
            cls._lib = lib
        return cls._lib


class _PQConnection:
    PGRES_COMMAND_OK, PGRES_TUPLES_OK = 1, 2
    PG_DIAG_SQLSTATE = ord("C")

    def __init__(self, dsn: str):
        self.lib = _LibPQ.lib()
        self.h = self.lib.PQconnectdb(dsn.encode())
        if self.lib.PQstatus(self.h) != 0:
            msg = self.lib.PQerrorMessage(self.h).decode(errors="replace")
            self.lib.PQfinish(self.h)
            raise DatabaseError(f"cannot connect: {msg}")

    def run(self, sql: str, params=()):
        lib = self.lib
        vals = [to_param(p) for p in params]
        arr = (ctypes.c_char_p * max(1, len(vals)))(*[None if v is None else v.encode() for v in vals])
        res = lib.PQexecParams(self.h, sql.encode(), len(vals), None, arr, None, None, 0)
        try:
            st = lib.PQresultStatus(res)
            if st not in (self.PGRES_COMMAND_OK, self.PGRES_TUPLES_OK):
                msg = (lib.PQresultErrorMessage(res) or lib.PQerrorMessage(self.h) or b"").decode(errors="replace")
                code = lib.PQresultErrorField(res, self.PG_DIAG_SQLSTATE)
                raise DatabaseError(msg, code.decode() if code else None)
            rows = []
            if st == self.PGRES_TUPLES_OK:
                nf, nt = lib.PQnfields(res), lib.PQntuples(res)
                names = [lib.PQfname(res, j).decode() for j in range(nf)]
                decs = [_DECODERS.get(lib.PQftype(res, j)) for j in range(nf)]
                for i in range(nt):
                    row = {}
                    for j in range(nf):
                        if lib.PQgetisnull(res, i, j):
                            row[names[j]] = None
                            continue
                        raw = ctypes.string_at(lib.PQgetvalue(res, i, j), lib.PQgetlength(res, i, j)).decode()
                        row[names[j]] = decs[j](raw) if decs[j] else raw
                    rows.append(row)
            affected = lib.PQcmdTuples(res).decode() if res else ""
            return rows, int(affected) if affected.isdigit() else 0
        finally:
            lib.PQclear(res)

    def close(self):
        if self.h:
            self.lib.PQfinish(self.h)
            self.h = None

    def __del__(self):                          # a finished thread drops its connection: free it
        try:
            self.close()
        except Exception:
            pass


class _Psycopg2Connection:                      # pragma: no cover - used outside the sandbox
    _ph = re.compile(r"\$(\d+)")

    def __init__(self, dsn: str):
        self.c = psycopg2.connect(dsn)
        self.c.autocommit = True

    def run(self, sql: str, params=()):
        named = {f"p{i + 1}": to_param(v) for i, v in enumerate(params)}
        q = self._ph.sub(lambda m: f"%(p{m.group(1)})s", sql.replace("%", "%%"))
        with self.c.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            try:
                cur.execute(q, named)
            except psycopg2.Error as e:
                raise DatabaseError(str(e), e.pgcode) from e
            rows = [dict(r) for r in cur.fetchall()] if cur.description else []
            return rows, max(cur.rowcount, 0)

    def close(self):
        self.c.close()


# ----------------------------------------------------------------------------- public API
class Connection:
    """One open connection plus a statement log (used to prove query counts)."""

    def __init__(self, raw):
        self.raw = raw
        self.log: list[tuple[str, float]] = []

    def query(self, sql: str, params=()) -> list[dict]:
        t = time.perf_counter()
        rows, _ = self.raw.run(sql, params)
        self.log.append((sql, (time.perf_counter() - t) * 1000))
        return rows

    def execute(self, sql: str, params=()) -> int:
        t = time.perf_counter()
        _, n = self.raw.run(sql, params)
        self.log.append((sql, (time.perf_counter() - t) * 1000))
        return n

    def close(self):
        self.raw.close()


class Database:
    """Hands out one connection per thread (the web server is multi-threaded)."""

    def __init__(self, dsn: str | None = None):
        self.dsn = dsn or os.environ.get("CAREBRIDGE_DSN", "host=/tmp port=5433 dbname=p4 user=postgres")
        self.driver = "psycopg2" if psycopg2 else "libpq (ctypes)"
        self._local = threading.local()

    def connection(self) -> Connection:
        cx = getattr(self._local, "cx", None)
        if cx is None:
            raw = _Psycopg2Connection(self.dsn) if psycopg2 else _PQConnection(self.dsn)
            cx = self._local.cx = Connection(raw)
            cx.execute("SET search_path = \"$user\", public, extensions")
        return cx

    def release(self):
        """Close this thread's connection (the web server calls it at the end of each request)."""
        cx = getattr(self._local, "cx", None)
        if cx is not None:
            self._local.cx = None
            cx.close()

    @contextmanager
    def transaction(self):
        cx = self.connection()
        cx.execute("BEGIN")
        try:
            yield cx
        except BaseException:
            cx.execute("ROLLBACK")
            raise
        else:
            cx.execute("COMMIT")
