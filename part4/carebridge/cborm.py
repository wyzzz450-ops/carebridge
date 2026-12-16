"""cborm: a small object-relational mapper for the CareBridge schema.

Built because no ORM package could be installed in our build environment; it follows the
patterns of SQLAlchemy's ORM so the code reads the same way:

* Declarative mapping   class Quote(Model): __table__ = "ods.quote"; quote_id = Column(pk=True, generated=True)
* Session + unit of work new objects are INSERTed and changed attributes UPDATEd at flush(),
                         in one transaction per commit(); only columns that changed are written
* Identity map           one Python object per database row within a session (no duplicates,
                         no second SELECT for a row already loaded)
* Relationships          ManyToOne / OneToMany, loaded lazily (one SELECT per access, the
                         "N+1" pattern) or eagerly with .options(selectin("rel")), which loads the
                         related rows for a whole result in ONE extra query (WHERE key IN (...))
* Query API              session.query(Quote).filter_by(status="PRICED").where("created_at > $1", d)
                         .order_by("created_at DESC").limit(20).all()
* Statement log          session.stats() counts statements, used to measure the effect of eager loading
"""
from __future__ import annotations

from typing import Any

from .cbdb import Database, Json


class Column:
    def __init__(self, pk: bool = False, generated: bool = False, db_default: bool = False,
                 name: str | None = None, json: bool = False):
        self.pk, self.generated, self.db_default, self.name, self.json = pk, generated, db_default, name, json

    def bind(self, value):
        return Json(value) if self.json and value is not None else value

    def __set_name__(self, owner, name):
        self.attr = name
        self.name = self.name or name


class _Rel:
    def __init__(self, target: str, local: tuple, remote: tuple, order_by: str | None = None):
        self.target_name, self.local, self.remote, self.order_by = target, local, remote, order_by

    def __set_name__(self, owner, name):
        self.attr = name

    @property
    def target(self):
        return Model.registry[self.target_name]


class ManyToOne(_Rel):
    """Child -> parent (e.g. Quote.plan). local = FK columns on this class, remote = parent key."""

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        cache = obj.__dict__.setdefault("_rel", {})
        if self.attr not in cache:
            key = tuple(getattr(obj, c) for c in self.local)
            cache[self.attr] = None if None in key else obj._session.get(self.target, key if len(key) > 1 else key[0])
        return cache[self.attr]


class OneToMany(_Rel):
    """Parent -> children (e.g. Quote.members). local = parent key, remote = child FK columns."""

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        cache = obj.__dict__.setdefault("_rel", {})
        if self.attr not in cache:
            q = obj._session.query(self.target)
            for lc, rc in zip(self.local, self.remote):
                q = q.filter_by(**{rc: getattr(obj, lc)})
            if self.order_by:
                q = q.order_by(self.order_by)
            cache[self.attr] = q.all()
        return cache[self.attr]


class _Meta(type):
    def __new__(mcs, name, bases, ns):
        cls = super().__new__(mcs, name, bases, ns)
        cols = {}
        for b in reversed(cls.__mro__):
            cols.update({k: v for k, v in vars(b).items() if isinstance(v, Column)})
        cls.__columns__ = cols
        cls.__pk__ = tuple(c.name for c in cols.values() if c.pk)
        if name != "Model":
            Model.registry[name] = cls
        return cls


class Model(metaclass=_Meta):
    registry: dict = {}
    __table__ = ""

    def __init__(self, **kw):
        for a in self.__columns__:
            self.__dict__[a] = kw.pop(a, None)
        if kw:
            raise TypeError(f"{type(self).__name__}: unknown fields {sorted(kw)}")
        self.__dict__["_loaded"] = None          # snapshot of column values as last read/written
        self.__dict__["_session"] = None

    # column attributes are plain instance attributes; Column objects live on the class
    def __getattribute__(self, item):
        v = object.__getattribute__(self, item)
        return None if isinstance(v, Column) else v

    def pk_value(self):
        v = tuple(getattr(self, c) for c in self.__pk__)
        return v if len(v) > 1 else v[0]

    def to_dict(self, *extra: str) -> dict:
        d = {a: getattr(self, a) for a in self.__columns__}
        for e in extra:
            d[e] = getattr(self, e)
        return d

    def __repr__(self):
        return f"<{type(self).__name__} {self.pk_value()!r}>"


def selectin(rel: str):
    return ("selectin", rel)


class Query:
    def __init__(self, session, cls):
        self.s, self.cls = session, cls
        self._where, self._params, self._order, self._limit, self._offset, self._opts = [], [], None, None, None, []

    def _p(self, v):
        self._params.append(v)
        return f"${len(self._params)}"

    def filter_by(self, **eq):
        for k, v in eq.items():
            col = self.cls.__columns__[k].name
            self._where.append(f"{col} IS NULL" if v is None else f"{col} = {self._p(v)}")
        return self

    def where(self, fragment: str, *params):
        """Raw SQL condition with its own $1..$n numbering, renumbered into this query."""
        off = len(self._params)
        import re
        frag = re.sub(r"\$(\d+)", lambda m: f"${int(m.group(1)) + off}", fragment)
        self._params.extend(params)
        self._where.append(f"({frag})")
        return self

    def order_by(self, clause: str):
        self._order = clause
        return self

    def limit(self, n: int):
        self._limit = int(n)
        return self

    def offset(self, n: int):
        self._offset = int(n)
        return self

    def options(self, *opts):
        self._opts.extend(opts)
        return self

    def _sql(self, select="*"):
        sql = f"SELECT {select} FROM {self.cls.__table__}"
        if self._where:
            sql += " WHERE " + " AND ".join(self._where)
        if self._order and select == "*":
            sql += f" ORDER BY {self._order}"
        if self._limit is not None and select == "*":
            sql += f" LIMIT {self._limit}"
        if self._offset is not None and select == "*":
            sql += f" OFFSET {self._offset}"
        return sql

    def all(self) -> list:
        rows = self.s.cx.query(self._sql(), self._params)
        objs = [self.s._materialize(self.cls, r) for r in rows]
        for kind, rel in self._opts:
            if kind == "selectin":
                self.s._eager_load(objs, rel)
        return objs

    def first(self):
        self._limit = 1
        r = self.all()
        return r[0] if r else None

    def one(self):
        r = self.all()
        if len(r) != 1:
            raise LookupError(f"expected one {self.cls.__name__}, found {len(r)}")
        return r[0]

    def count(self) -> int:
        return self.s.cx.query(self._sql("count(*) AS n"), self._params)[0]["n"]


class Session:
    """Unit of work over one database transaction."""

    def __init__(self, db: Database):
        self.db = db
        self.cx = db.connection()
        self.identity: dict = {}
        self.new: list = []
        self._log_start = len(self.cx.log)
        self.cx.execute("BEGIN")
        self.open = True

    # ---- reading
    def _materialize(self, cls, row: dict):
        cols = cls.__columns__
        key = (cls, tuple(row[cols[c].name if c in cols else c] for c in [a for a, col in cols.items() if col.pk]))
        obj = self.identity.get(key)
        if obj is None:                                  # identity map: one object per row
            obj = cls.__new__(cls)
            obj.__dict__["_rel"] = {}
            for a, col in cols.items():
                obj.__dict__[a] = row.get(col.name)
            obj.__dict__["_session"] = self
            self.identity[key] = obj
        obj.__dict__["_loaded"] = {a: obj.__dict__[a] for a in cols}
        return obj

    def get(self, cls, pk):
        pkv = pk if isinstance(pk, tuple) else (pk,)
        hit = self.identity.get((cls, pkv))
        if hit is not None:                              # no SQL at all for a known row
            return hit
        q = self.query(cls)
        for c, v in zip(cls.__pk__, pkv):
            q = q.filter_by(**{c: v})
        return q.first()

    def query(self, cls) -> Query:
        return Query(self, cls)

    def _eager_load(self, objs: list, rel_name: str):
        """Load one relationship for many objects with a single SELECT ... WHERE key IN (...)."""
        if not objs:
            return
        cls = type(objs[0])
        rel = getattr(cls, rel_name)
        tgt = rel.target
        if isinstance(rel, ManyToOne):
            keys = {tuple(getattr(o, c) for c in rel.local) for o in objs}
            keys.discard(tuple([None] * len(rel.local)))
            missing = [k for k in keys if (tgt, k) not in self.identity]
            if missing and len(rel.remote) == 1:
                self.query(tgt).where(f"{tgt.__columns__[rel.remote[0]].name} = ANY($1)", [k[0] for k in missing]).all()
            for o in objs:
                k = tuple(getattr(o, c) for c in rel.local)
                o.__dict__.setdefault("_rel", {})[rel.attr] = self.identity.get((tgt, k))
        else:
            if len(rel.local) != 1:
                raise NotImplementedError("selectin on composite one-to-many keys")
            ids = list({getattr(o, rel.local[0]) for o in objs})
            q = self.query(tgt).where(f"{tgt.__columns__[rel.remote[0]].name} = ANY($1)", ids)
            if rel.order_by:
                q = q.order_by(rel.order_by)
            children = q.all()
            by = {}
            for ch in children:
                by.setdefault(getattr(ch, rel.remote[0]), []).append(ch)
            for o in objs:
                o.__dict__.setdefault("_rel", {})[rel.attr] = by.get(getattr(o, rel.local[0]), [])

    def execute(self, sql: str, params=()) -> list[dict]:
        """Escape hatch for set-based SQL (reports on materialized views, bulk updates)."""
        return self.cx.query(sql, params)

    # ---- writing
    def add(self, obj):
        if obj._session is None:
            obj.__dict__["_session"] = self
            obj.__dict__.setdefault("_rel", {})
            self.new.append(obj)
        return obj

    def add_all(self, objs):
        for o in objs:
            self.add(o)

    def flush(self):
        for obj in self.new:                             # INSERTs, in the order objects were added
            cls = type(obj)
            cols = [(a, c) for a, c in cls.__columns__.items()
                    if not ((c.generated or c.db_default) and obj.__dict__[a] is None)]
            names = ", ".join(c.name for _, c in cols)
            ph = ", ".join(f"${i + 1}" for i in range(len(cols)))
            row = self.cx.query(f"INSERT INTO {cls.__table__} ({names}) VALUES ({ph}) RETURNING *",
                                [c.bind(obj.__dict__[a]) for a, c in cols])[0]
            for a, c in cls.__columns__.items():          # pick up identity / default values
                obj.__dict__[a] = row.get(c.name)
            obj.__dict__["_loaded"] = {a: obj.__dict__[a] for a in cls.__columns__}
            self.identity[(cls, tuple(obj.__dict__[a] for a, c in cls.__columns__.items() if c.pk))] = obj
        self.new = []
        for (cls, pk), obj in list(self.identity.items()):  # UPDATE only changed columns
            snap = obj.__dict__.get("_loaded") or {}
            changed = [a for a in cls.__columns__ if obj.__dict__[a] != snap.get(a)]
            if not changed:
                continue
            sets = ", ".join(f"{cls.__columns__[a].name} = ${i + 1}" for i, a in enumerate(changed))
            conds = " AND ".join(f"{cls.__columns__[a].name} = ${len(changed) + i + 1}"
                                 for i, a in enumerate(a for a, c in cls.__columns__.items() if c.pk))
            self.cx.execute(f"UPDATE {cls.__table__} SET {sets} WHERE {conds}",
                            [cls.__columns__[a].bind(obj.__dict__[a]) for a in changed] + list(pk))
            obj.__dict__["_loaded"] = {a: obj.__dict__[a] for a in cls.__columns__}

    def commit(self):
        self.flush()
        self.cx.execute("COMMIT")
        self.open = False

    def rollback(self):
        if self.open:
            self.cx.execute("ROLLBACK")
            self.open = False

    def stats(self) -> dict:
        entries = self.cx.log[self._log_start:]
        stm = [s for s, _ in entries if s not in ("BEGIN", "COMMIT", "ROLLBACK")]
        return {"statements": len(stm), "ms": round(sum(t for s, t in entries if s in stm), 2)}

    def __enter__(self):
        return self

    def __exit__(self, et, ev, tb):
        if et is None:
            self.commit()
        else:
            self.rollback()
