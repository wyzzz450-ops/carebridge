"""CareBridge data-driven pipeline: from files landing in the lake to approved risk scores.

    landing/  --ingest-->  bronze/ (immutable, versioned by content hash) + lake.data_asset
      notes   --nlp----->  lake.document, lake.document_entity, ods.patient_risk_factor
      NHANES  --retrain->  silver/ table -> Model A candidate  -> insight.model_registry (VALIDATED)
      PLACES  --retrain->  Model B candidate (segments)       -> insight.model_registry (VALIDATED)
      human approval (app or CLI)  -> APPROVED, previous champion RETIRED
      --score->  insight.patient_risk_score (APPROVED model + ANALYTICS consent, enforced by trigger)
      --drift->  population stability of member features vs. the training data
Every run is logged in insight.pipeline_run with what each step did.

Only what changed is processed: a file whose SHA-256 matches the catalog is skipped, a model
is retrained only when one of the files it was trained on changed, and members are re-scored
only when their inputs or the approved model changed.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import pickle
import re
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from carebridge.cbdb import Database, Json  # noqa: E402
from carebridge.cborm import Session  # noqa: E402
from carebridge.models import (DataAsset, ModelVersion, ModelVersionInfo,  # noqa: E402
                               PipelineRun)
from pipeline import ml, nlp  # noqa: E402
from pipeline.prepare_nhanes import build_silver  # noqa: E402

LAKE = Path(os.environ.get("CAREBRIDGE_LAKE", ROOT / "data_lake"))
LOCK_KEY = 2433_2026                    # pg_advisory_lock key: one pipeline run at a time

# where each source lands, and which model families depend on it
SOURCES = {
    "cdc_nhanes": {"source_id": "CDC_NHANES", "format": "XPT", "families": ["T2D-LIFESTYLE"]},
    "cdc_places": {"source_id": "CDC_PLACES", "format": "CSV", "families": ["COUNTY-SEG"]},
    "carebridge_app/visit_notes": {"source_id": "CAREBRIDGE_APP", "format": "TXT", "families": []},
}
FAMILY = {
    "T2D-LIFESTYLE": {"name": "Type 2 diabetes risk from lifestyle factors (NHANES)", "task": "RISK_SCORE",
                      "condition": "DIABETES", "min_quality": {"test_auc": 0.75}},
    "COUNTY-SEG": {"name": "County health-risk segments (CDC PLACES)", "task": "AREA_SEGMENT",
                   "condition": None, "min_quality": {"silhouette": 0.12}},
}
# member data -> model features (units match the NHANES definitions; the rest are imputed)
MEMBER_FEATURES = {"BMI": "bmi", "WAIST_CM": "waist_cm", "ACTIVE_MINUTES": "active_minutes_week",
                   "SLEEP_HOURS": "sleep_hours"}


def s3_uri(local: Path) -> str:
    return "s3://" + local.relative_to(LAKE).as_posix()


def local_path(uri: str) -> Path:
    return LAKE / uri[len("s3://"):]


def logical(uri: str) -> str:
    return re.sub(r"/v=[0-9a-f]{12}/", "/", uri)


class Pipeline:
    def __init__(self, db: Database | None = None, trigger: str = "MANUAL", log=print):
        self.db = db or Database()
        self.trigger = trigger
        self.log = log
        self.steps: list[dict] = []
        self.run_id = None

    # ------------------------------------------------------------------ helpers
    def step(self, name, **info):
        info = {"step": name, "at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), **info}
        self.steps.append(info)
        self.log(f"  [{name}] " + ", ".join(f"{k}={v}" for k, v in info.items() if k not in ("step", "at")))

    def q(self, sql, params=()):
        return self.db.connection().query(sql, params)

    # ------------------------------------------------------------------ main entry
    def run(self, score_only: bool = False) -> int:
        cx = self.db.connection()
        got = cx.query("SELECT pg_try_advisory_lock($1) AS ok", [LOCK_KEY])[0]["ok"]
        if not got:
            self.log("another pipeline run is in progress - skipped")
            return -1
        try:
            with Session(self.db) as s:
                r = s.add(PipelineRun(trigger=self.trigger))
            self.run_id = r.run_id
            self.log(f"pipeline run {self.run_id} ({self.trigger})")
            status = "FAILED"
            try:
                if score_only:                                       # e.g. right after a model approval
                    landed, notes, trained = {"assets": [], "documents": []}, {"factors": 0}, []
                    scored = self.score(force=True)
                else:
                    landed = self.ingest()
                    notes = self.extract_notes(landed["documents"])
                    trained = self.retrain(landed["changed_families"])
                    scored = self.score(force=False, new_factors=notes["factors"])
                changed = landed["assets"] or landed["documents"] or trained or scored
                status = "SUCCEEDED" if changed else "NO_CHANGE"
                summary = (f"{len(landed['assets'])} files, {len(landed['documents'])} notes ingested; "
                           f"{notes['factors']} risk factors extracted; models trained: {', '.join(trained) or 'none'}; "
                           f"members scored: {scored}")
            except Exception as e:                                   # record the failure, never lose it
                self.step("error", error=str(e)[:300], trace=traceback.format_exc()[-800:])
                summary = f"failed: {str(e)[:200]}"
            cx.query("""UPDATE insight.pipeline_run SET finished_at = now(), status = $2, steps = $3::jsonb,
                        summary = $4 WHERE run_id = $1 RETURNING run_id""",
                     [self.run_id, status, Json(self.steps), summary])
            self.log(f"run {self.run_id}: {status} - {summary}")
            return self.run_id
        finally:
            cx.query("SELECT pg_advisory_unlock($1)", [LOCK_KEY])

    # ------------------------------------------------------------------ 1. ingest
    def ingest(self) -> dict:
        landing = LAKE / "landing"
        known_assets = {logical(r["storage_uri"]): r["sha256"] for r in self.q(
            """SELECT DISTINCT ON (regexp_replace(storage_uri, '/v=[0-9a-f]{12}/', '/'))
                      storage_uri, sha256 FROM lake.data_asset WHERE storage_uri LIKE 's3://bronze/%'
               ORDER BY regexp_replace(storage_uri, '/v=[0-9a-f]{12}/', '/'), ingested_at DESC, asset_id DESC""")}
        known_docs = {logical(r["storage_uri"]): r["sha256"] for r in self.q(
            "SELECT storage_uri, sha256 FROM lake.document WHERE storage_uri LIKE 's3://bronze/%'")}
        new_assets, new_docs, families, quarantined, unchanged = [], [], set(), [], 0
        note_batches: dict[str, list] = {}
        for f in sorted(p for p in landing.rglob("*") if p.is_file() and not p.name.startswith(".")):
            rel = f.relative_to(landing).as_posix()
            src_key = next((k for k in SOURCES if rel.startswith(k + "/")), None)
            if src_key is None:
                continue
            src = SOURCES[src_key]
            sha = ml.sha256_file(f)
            key = "s3://bronze/" + rel
            is_note = src_key.endswith("visit_notes")
            if (known_docs if is_note else known_assets).get(key) == sha:
                unchanged += 1
                continue
            bronze = LAKE / "bronze" / Path(rel).parent / f"v={sha[:12]}" / f.name
            bronze.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, bronze)                                  # bronze is append-only
            if is_note:
                note_batches.setdefault(str(Path(rel).parent), []).append((bronze, sha))
                continue
            ok, rows, problem = self.quality_check(bronze, src["format"])
            with Session(self.db) as s:
                a = s.add(DataAsset(source_id=src["source_id"], zone="BRONZE", storage_uri=s3_uri(bronze),
                                    file_format=src["format"], schema_version="1", row_count=rows,
                                    byte_size=bronze.stat().st_size, sha256=sha,
                                    quality_status="PASSED" if ok else "QUARANTINED"))
            new_assets.append({"asset_id": a.asset_id, "file": f.name, "status": a.quality_status})
            if ok:
                families.update(src["families"])
            else:
                quarantined.append(f"{f.name}: {problem}")
        for folder, items in note_batches.items():
            new_docs += [{"folder": folder, "path": b, "sha": h} for b, h in items]
        stale = self.stale_families()
        self.step("ingest", files_new_or_changed=len(new_assets), notes=len(new_docs), unchanged=unchanged,
                  quarantined=quarantined, retrain_needed=stale)
        return {"assets": new_assets, "documents": new_docs, "changed_families": stale}

    def stale_families(self) -> list[str]:
        """A family needs training when its current input files differ from those its latest version used.
        Comparing with the catalog (not with 'what arrived in this run') makes a failed run self-healing."""
        out = []
        for fam, src in (("T2D-LIFESTYLE", "CDC_NHANES"), ("COUNTY-SEG", "CDC_PLACES")):
            cur = {a["asset_id"] for a in self.current_assets(src)}
            if not cur:
                continue
            last = self.q("""SELECT array_agg(t.asset_id) AS ids FROM insight.model_training_asset t
                             JOIN lake.data_asset a USING (asset_id)
                             WHERE a.zone = 'BRONZE' AND t.model_id = (
                                 SELECT model_id FROM insight.model_version_info WHERE model_family = $1
                                 ORDER BY version_no DESC LIMIT 1)""", [fam])[0]["ids"] or []
            if cur != set(last):
                out.append(fam)
        return out

    @staticmethod
    def quality_check(path: Path, fmt: str):
        try:
            if fmt == "XPT":
                df = pd.read_sas(path, format="xport")
                if "SEQN" not in [c.upper() for c in df.columns] or len(df) == 0:
                    return False, len(df), "no SEQN column or no rows"
                return True, len(df), None
            if fmt == "CSV":
                head = pd.read_csv(path, nrows=5)
                need = {"LocationID", "MeasureId", "Data_Value", "TotalPopulation"}
                miss = need - set(head.columns)
                if miss:
                    return False, 0, f"missing columns {sorted(miss)}"
                with open(path, "rb") as fh:
                    rows = sum(1 for _ in fh) - 1
                return rows > 0, rows, None if rows > 0 else "empty file"
        except Exception as e:  # unreadable file
            return False, 0, f"unreadable: {e}"[:120]
        return False, 0, "unknown format"

    # ------------------------------------------------------------------ 2. NLP on visit notes
    def extract_notes(self, docs: list) -> dict:
        if not docs:
            self.step("nlp", notes=0)
            return {"factors": 0}
        consent = {r["patient_party_id"] for r in self.q(
            """SELECT patient_party_id FROM ods.data_use_consent
               WHERE consent_type = 'ANALYTICS' AND revoked_at IS NULL""")}
        appts = {r["appointment_number"]: r["patient_party_id"] for r in self.q(
            "SELECT appointment_number, patient_party_id FROM ods.appointment WHERE status = 'COMPLETED'")}
        D = {k: [] for k in ("folder", "uri", "sha", "meta", "appt", "pid")}
        E = {k: [] for k in ("doc", "seq", "type", "sys", "code", "s", "e", "conf")}
        F = {k: [] for k in ("pid", "factor", "on", "num", "txt", "cond", "doc")}
        skipped = {"no_consent": 0, "unknown_visit": 0}
        parsed = []
        for d in docs:
            note = nlp.extract(d["path"].read_text(encoding="utf-8"))
            if note.appointment_number not in appts or appts[note.appointment_number] != note.patient_party_id:
                skipped["unknown_visit"] += 1                      # header does not match a completed visit
                continue
            if note.patient_party_id not in consent:
                skipped["no_consent"] += 1                         # no ANALYTICS consent: do not process
                continue
            parsed.append((d, note))
            D["folder"].append(d["folder"]); D["uri"].append(s3_uri(d["path"])); D["sha"].append(d["sha"])
            D["meta"].append(json.dumps({"note_type": "visit", "synthetic": True, "extracted_by": nlp.MODEL_ID,
                                         "run_id": self.run_id}))
            D["appt"].append(note.appointment_number); D["pid"].append(note.patient_party_id)
        if not parsed:
            self.step("nlp", notes=0, skipped=skipped)
            return {"factors": 0}
        cx = self.db.connection()
        cx.execute("BEGIN")
        try:
            # one asset per landing folder per run (the delivered batch), registered with its notes
            assets = {}
            for folder in sorted(set(D["folder"])):
                paths = [d["path"] for d, _ in parsed if d["folder"] == folder]
                assets[folder] = cx.query("""
                    INSERT INTO lake.data_asset (source_id, zone, storage_uri, file_format, schema_version,
                                                 row_count, byte_size, quality_status)
                    VALUES ('CAREBRIDGE_APP', 'BRONZE', $1, 'TXT', '1', $2, $3, 'PASSED') RETURNING asset_id""",
                    [f"s3://bronze/{folder}/batch=run{self.run_id}/", len(paths),
                     sum(p.stat().st_size for p in paths)])[0]["asset_id"]
            # one INSERT per table for the whole batch (set-based, not one statement per note)
            ids = cx.query("""
                INSERT INTO lake.document (asset_id, document_type, storage_uri, mime_type, sha256, language, metadata)
                SELECT a, 'VISIT_NOTE', u, 'text/plain', h, 'en', m::jsonb
                FROM unnest($1::bigint[], $2::text[], $3::text[], $4::text[]) AS t(a, u, h, m)
                RETURNING document_id, storage_uri""", [[assets[f] for f in D["folder"]], D["uri"], D["sha"], D["meta"]])
            doc_id = {r["storage_uri"]: r["document_id"] for r in ids}
            cx.execute("""INSERT INTO lake.appointment_document (appointment_number, document_id)
                          SELECT x, y FROM unnest($1::text[], $2::bigint[]) AS t(x, y)""",
                       [D["appt"], [doc_id[u] for u in D["uri"]]])
            cx.execute("""INSERT INTO lake.patient_document (patient_party_id, document_id)
                          SELECT x, y FROM unnest($1::bigint[], $2::bigint[]) AS t(x, y) ON CONFLICT DO NOTHING""",
                       [D["pid"], [doc_id[u] for u in D["uri"]]])
            for d, note in parsed:
                did = doc_id[s3_uri(d["path"])]
                for i, e in enumerate(note.entities, 1):
                    E["doc"].append(did); E["seq"].append(i); E["type"].append(e.entity_type)
                    E["sys"].append(e.code_system); E["code"].append(e.code); E["s"].append(e.start)
                    E["e"].append(e.end); E["conf"].append(e.confidence)
                    if e.entity_type == "RISK_FACTOR":
                        F["pid"].append(note.patient_party_id); F["factor"].append(e.code)
                        F["on"].append(note.visit_date); F["num"].append(e.value_numeric)
                        F["txt"].append(e.value_text); F["cond"].append(e.condition_code); F["doc"].append(did)
            cx.execute("""INSERT INTO lake.document_entity (document_id, entity_seq, entity_type, code_system, code,
                                                            span_start, span_end, confidence, model_id)
                          SELECT d, s, t, cs, c, a, b, cf, $9
                          FROM unnest($1::bigint[], $2::int[], $3::text[], $4::text[], $5::text[], $6::int[],
                                      $7::int[], $8::numeric[]) AS x(d, s, t, cs, c, a, b, cf)""",
                       [E["doc"], E["seq"], E["type"], E["sys"], E["code"], E["s"], E["e"], E["conf"], nlp.MODEL_ID])
            n = cx.execute("""
                INSERT INTO ods.patient_risk_factor (patient_party_id, factor_code, observed_on, source,
                                                     value_numeric, value_text, condition_code, document_id)
                SELECT p, f, o, 'NLP_EXTRACTED', v, t, c, d
                FROM unnest($1::bigint[], $2::text[], $3::date[], $4::numeric[], $5::text[], $6::text[], $7::bigint[])
                     AS x(p, f, o, v, t, c, d)
                ON CONFLICT (patient_party_id, factor_code, observed_on, source) DO UPDATE
                   SET value_numeric = EXCLUDED.value_numeric, value_text = EXCLUDED.value_text,
                       document_id = EXCLUDED.document_id""",
                [F["pid"], F["factor"], F["on"], F["num"], F["txt"], F["cond"], F["doc"]])
            cx.execute("COMMIT")
        except Exception:
            cx.execute("ROLLBACK")
            raise
        self.step("nlp", notes=len(parsed), batches=len(assets), entities=len(E["doc"]), risk_factors=n,
                  skipped=skipped, model=nlp.MODEL_ID)
        return {"factors": n}

    # ------------------------------------------------------------------ 3. retrain on change
    def current_assets(self, source_id: str) -> list[dict]:
        return self.q("""SELECT DISTINCT ON (regexp_replace(storage_uri, '/v=[0-9a-f]{12}/', '/'))
                                asset_id, storage_uri, sha256 FROM lake.data_asset
                         WHERE source_id = $1 AND zone = 'BRONZE' AND quality_status = 'PASSED'
                           AND storage_uri ~ '/v=[0-9a-f]{12}/'
                         ORDER BY regexp_replace(storage_uri, '/v=[0-9a-f]{12}/', '/'), ingested_at DESC, asset_id DESC""",
                      [source_id])

    def next_version(self, family: str) -> int:
        r = self.q("SELECT coalesce(max(version_no), 0) + 1 AS n FROM insight.model_version_info WHERE model_family = $1",
                   [family])
        return r[0]["n"]

    def champion(self, family: str):
        r = self.q("""SELECT r.model_id, i.metrics FROM insight.model_registry r
                      JOIN insight.model_version_info i USING (model_id)
                      WHERE i.model_family = $1 AND r.status = 'APPROVED'""", [family])
        return r[0] if r else None

    def retrain(self, families: list[str]) -> list[str]:
        trained = []
        for fam in families:
            v = self.next_version(fam)
            model_id = f"{fam}-{v}"
            out = LAKE / "gold" / "models" / model_id
            if fam == "T2D-LIFESTYLE":
                assets = self.current_assets("CDC_NHANES")
                with tempfile.TemporaryDirectory() as tmp:          # the current version of every file
                    for a in assets:
                        p = local_path(a["storage_uri"])
                        os.symlink(p, Path(tmp) / p.name)
                    silver = LAKE / "silver" / "nhanes_adults" / f"run={self.run_id}" / "nhanes_adults.csv"
                    silver.parent.mkdir(parents=True, exist_ok=True)
                    sdf = build_silver(tmp, silver)
                silver_id = self.register_silver(silver, len(sdf), "CDC_NHANES", assets, "pipeline/prepare_nhanes.py")
                res = ml.train_t2d(silver, out)
                quality = {"test_auc": res["metrics"]["test_auc"]}
                lineage = [a["asset_id"] for a in assets] + [silver_id]
                algorithm = f"{res['metrics']['selected']}; test AUC {res['metrics']['test_auc']:.3f}"
            else:
                assets = self.current_assets("CDC_PLACES")
                res = ml.segment_counties(local_path(assets[0]["storage_uri"]), out)
                quality = {"silhouette": res["metrics"]["silhouette"]}
                lineage = [a["asset_id"] for a in assets]
                algorithm = f"K-means k={res['metrics']['k']}; silhouette {res['metrics']['silhouette']:.3f}"
            meta = FAMILY[fam]
            passed = all(quality[k] >= t for k, t in meta["min_quality"].items())
            champ = self.champion(fam)
            compare = None
            if champ:
                key = next(iter(meta["min_quality"]))
                compare = {"champion": champ["model_id"], "champion_value": champ["metrics"].get(key),
                           "challenger_value": quality[key],
                           "delta": round(quality[key] - (champ["metrics"].get(key) or 0), 4)}
            metrics = {**res["metrics"], "quality_gate": {"rules": meta["min_quality"], "passed": passed},
                       "champion_comparison": compare}
            metrics.pop("feature_deciles", None) if fam != "T2D-LIFESTYLE" else None
            fair_uri = s3_uri(out / ("fairness.csv" if fam == "T2D-LIFESTYLE" else "metrics.json"))
            with Session(self.db) as s:
                s.add(ModelVersion(model_id=model_id, model_name=meta["name"], model_version=f"{v}.0",
                                   model_task=meta["task"], target_condition=meta["condition"], algorithm=algorithm,
                                   fairness_report_uri=fair_uri, status="VALIDATED" if passed else "DRAFT"))
                s.flush()
                s.add(ModelVersionInfo(model_id=model_id, model_family=fam, version_no=v,
                                       artifact_uri=s3_uri(res["artifact"]), artifact_sha256=ml.sha256_file(res["artifact"]),
                                       trained_at=dt.datetime.now().astimezone(), training_rows=res["rows"],
                                       features=res["features"], metrics=metrics,
                                       replaces_model_id=champ["model_id"] if champ else None, trained_by_run=self.run_id))
                s.flush()
                s.execute("""INSERT INTO insight.model_training_asset (model_id, asset_id)
                             SELECT $1, unnest($2::bigint[])""", [model_id, lineage])
                if fam == "COUNTY-SEG":
                    pr = res["profiles"]
                    s.execute("""INSERT INTO insight.county_segment_profile
                                 (model_id, segment_no, segment_label, counties, population_m, mean_profile)
                                 SELECT $1, n, l, c, p, m::jsonb FROM unnest($2::int[], $3::text[], $4::int[],
                                        $5::numeric[], $6::text[]) AS t(n, l, c, p, m)""",
                              [model_id, [x["segment_no"] for x in pr], [x["segment_label"] for x in pr],
                               [x["counties"] for x in pr], [x["population_m"] for x in pr],
                               [json.dumps(x["mean_profile"]) for x in pr]])
                    a = res["assign"]
                    s.execute("""INSERT INTO insight.county_segment (model_id, county_fips, segment_no, distance)
                                 SELECT $1, f, n, d FROM unnest($2::text[], $3::int[], $4::numeric[]) AS t(f, n, d)
                                 JOIN ref.county c ON c.county_fips = t.f""",
                              [model_id, a.county_fips.tolist(), a.segment.astype(int).tolist(), a.distance.tolist()])
            trained.append(model_id)
            self.step("retrain", model=model_id, status="VALIDATED" if passed else "DRAFT (failed quality gate)",
                      quality=quality, features=len(res["features"]), rows=res["rows"],
                      compared_with=compare and compare["champion"], delta=compare and compare["delta"])
        if not families:
            self.step("retrain", models=0, reason="no training data changed")
        return trained

    def register_silver(self, path: Path, rows: int, source_id: str, parents: list, transform: str) -> int:
        with Session(self.db) as s:
            a = s.add(DataAsset(source_id=source_id, zone="SILVER", storage_uri=s3_uri(path), file_format="CSV",
                                schema_version="1", row_count=rows, byte_size=path.stat().st_size,
                                sha256=ml.sha256_file(path), quality_status="PASSED"))
            s.flush()
            s.execute("""INSERT INTO lake.asset_lineage (child_asset_id, parent_asset_id, transform_name)
                         SELECT $1, unnest($2::bigint[]), $3""", [a.asset_id, [p["asset_id"] for p in parents], transform])
        return a.asset_id

    # ------------------------------------------------------------------ 4. score + drift
    def score(self, force: bool = False, new_factors: int = 0) -> int:
        champ = self.champion("T2D-LIFESTYLE")
        if not champ:
            self.step("score", members=0, reason="no APPROVED T2D-LIFESTYLE model yet (needs human approval)")
            return 0
        mid = champ["model_id"]
        scored_before = self.q("SELECT count(*) AS n FROM insight.patient_risk_score WHERE model_id = $1", [mid])[0]["n"]
        if not force and scored_before and not new_factors:
            self.step("score", members=0, model=mid, reason="no new member data and model unchanged")
            return 0
        art = self.q("SELECT artifact_uri FROM insight.model_version_info WHERE model_id = $1", [mid])[0]["artifact_uri"]
        bundle = pickle.load(open(local_path(art), "rb"))
        feats, thr = bundle["features"], bundle["thresholds"]
        rows = self.q("""
            WITH latest AS (
                SELECT DISTINCT ON (f.patient_party_id, f.factor_code) f.patient_party_id, f.factor_code,
                       f.value_numeric, f.value_text
                FROM ods.patient_risk_factor f
                ORDER BY f.patient_party_id, f.factor_code, f.observed_on DESC)
            SELECT p.party_id, date_part('year', age(current_date, p.date_of_birth))::int AS age,
                   (p.sex_at_birth = 'F')::int AS female,
                   jsonb_object_agg(l.factor_code, coalesce(to_jsonb(l.value_numeric), to_jsonb(l.value_text))) AS f,
                   bool_or(EXISTS (SELECT 1 FROM lake.document_entity e JOIN lake.patient_document pd USING (document_id)
                                   WHERE pd.patient_party_id = p.party_id AND e.code LIKE 'E11%')) AS has_diabetes
            FROM ods.person p
            JOIN ods.data_use_consent c ON c.patient_party_id = p.party_id AND c.consent_type = 'ANALYTICS'
                                       AND c.revoked_at IS NULL
            JOIN latest l ON l.patient_party_id = p.party_id
            GROUP BY p.party_id, p.date_of_birth, p.sex_at_birth""")
        X, ids, used, excluded = [], [], [], {"diagnosed_diabetes": 0, "too_little_data": 0}
        for r in rows:
            if r["has_diabetes"]:
                excluded["diagnosed_diabetes"] += 1                 # refer to care management, not prevention
                continue
            f = r["f"]
            x = {k: np.nan for k in feats}
            x["age"], x["female"] = r["age"], r["female"]
            for code, col in MEMBER_FEATURES.items():
                if code in f and col in x:
                    x[col] = float(f[code])
            if "SMOKING_STATUS" in f:
                x["current_smoker"] = 1.0 if f["SMOKING_STATUS"] == "CURRENT" else 0.0
                x["former_smoker"] = 1.0 if f["SMOKING_STATUS"] == "FORMER" else 0.0
            observed = [k for k in feats if k not in ("age", "female") and not (isinstance(x[k], float) and math.isnan(x[k]))]
            measures = {"smoking" if k.endswith("_smoker") else k for k in observed}
            # rule found in testing: without a body-size measure the imputed values pushed 64% of such
            # members into HIGH (vs 22% of members with BMI), so a body-size measure is required
            if len(measures) < 3 or not ({"bmi", "waist_cm"} & measures):
                excluded["too_little_data"] += 1                    # do not score on mostly imputed inputs
                continue
            X.append(x); ids.append(r["party_id"]); used.append(observed)
        if not X:
            self.step("score", members=0, model=mid, excluded=excluded)
            return 0
        Xdf = pd.DataFrame(X)[feats]
        p = bundle["model"].predict_proba(Xdf)[:, 1]
        band = np.where(p >= thr["HIGH"], "HIGH", np.where(p >= thr["MODERATE"], "MODERATE", "LOW"))
        tops = [json.dumps({"inputs_observed": u, "inputs_imputed": [k for k in feats if k not in u and k not in ("age", "female")],
                            "thresholds": thr, "use": "prevention outreach only; not for pricing or claims"})
                for u in used]
        n = self.db.connection().execute("""
            INSERT INTO insight.patient_risk_score (patient_party_id, condition_code, model_id, scored_at,
                                                    risk_score, risk_band, top_factors)
            SELECT pid, 'DIABETES', $1, now(), s, b, t::jsonb
            FROM unnest($2::bigint[], $3::numeric[], $4::text[], $5::text[]) AS x(pid, s, b, t)""",
            [mid, ids, [round(float(v), 4) for v in p], band.tolist(), tops])
        drift = self.drift(mid, Xdf)
        self.step("score", members=n, model=mid, bands={b: int((band == b).sum()) for b in ("HIGH", "MODERATE", "LOW")},
                  excluded=excluded)
        self.step("drift", model=mid, psi=drift, alert=[k for k, v in drift.items() if v is not None and v > 0.25])
        return n

    def drift(self, model_id: str, Xdf: pd.DataFrame) -> dict:
        """Population stability index of member inputs against the training deciles."""
        m = self.q("SELECT metrics FROM insight.model_version_info WHERE model_id = $1", [model_id])[0]["metrics"]
        out = {}
        for f, edges in (m.get("feature_deciles") or {}).items():
            if f in ("female",) or f not in Xdf:
                continue
            v = Xdf[f].dropna().to_numpy()
            if len(set(edges)) < 3:                                  # binary inputs: not a decile check
                continue
            if len(v) < 50:
                out[f] = None
                continue
            e = np.unique(edges)
            e[0], e[-1] = -np.inf, np.inf
            exp = np.full(len(e) - 1, 1 / (len(e) - 1))
            act = np.histogram(v, e)[0] / len(v)
            act = np.clip(act, 1e-4, None)
            out[f] = round(float(np.sum((act - exp) * np.log(act / exp))), 3)
        return out


# ---------------------------------------------------------------------- governance actions
def approve(model_id: str, approver_party_id: int, note: str, db: Database | None = None) -> dict:
    """Human approval: VALIDATED -> APPROVED; the family's previous champion -> RETIRED."""
    if not note or len(note.strip()) < 10:
        raise ValueError("an approval note (at least 10 characters) is required")
    db = db or Database()
    with Session(db) as s:
        m = s.get(ModelVersion, model_id)
        if m is None:
            raise LookupError(f"unknown model {model_id}")
        if m.status != "VALIDATED":
            raise ValueError(f"{model_id} is {m.status}; only VALIDATED models can be approved")
        if not m.fairness_report_uri:
            raise ValueError("no fairness report on file")
        info = s.get(ModelVersionInfo, model_id)
        retired = []
        if info:
            for old in s.query(ModelVersion).where(
                    "model_id IN (SELECT model_id FROM insight.model_version_info WHERE model_family = $1)",
                    info.model_family).filter_by(status="APPROVED").all():
                old.status = "RETIRED"
                retired.append(old.model_id)
            info.approval_note = note.strip()[:500]
        m.status = "APPROVED"
        m.approved_by_party_id = approver_party_id
        m.approved_at = dt.datetime.now().astimezone()
    return {"approved": model_id, "retired": retired}
