"""Command line for the CareBridge pipeline.

  python -m pipeline run                  process whatever changed in data_lake/landing
  python -m pipeline watch [--quiet 10]   run automatically whenever files land (watchdog, or polling)
  python -m pipeline approve MODEL_ID --by 13 --note "why this model may be used"
  python -m pipeline score                re-score members with the approved model now
  python -m pipeline status               runs, models and assets at a glance
"""
import argparse
import sys
import threading
import time
from pathlib import Path

from pipeline.run import LAKE, Pipeline, approve


def watch(quiet: float, poll: float):
    landing = LAKE / "landing"
    print(f"watching {landing} (runs {quiet:.0f}s after the last change; Ctrl+C to stop)")
    pending = threading.Event()
    last = [time.time()]

    def touched():
        last[0] = time.time()
        pending.set()

    try:
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer

        class H(FileSystemEventHandler):
            def on_any_event(self, event):
                # react to writes only: the pipeline itself opens and reads these files
                if not event.is_directory and event.event_type in ("created", "modified", "moved", "deleted", "closed"):
                    touched()
        obs = Observer()
        obs.schedule(H(), str(landing), recursive=True)
        obs.start()
        print("using file-system events (watchdog)")
    except ImportError:                                   # fall back to polling the folder
        print(f"watchdog not installed - polling every {poll:.0f}s")

        def poller():
            sig = None
            while True:
                s = sorted((str(p), p.stat().st_mtime, p.stat().st_size) for p in landing.rglob("*") if p.is_file())
                if sig is not None and s != sig:
                    touched()
                sig = s
                time.sleep(poll)
        threading.Thread(target=poller, daemon=True).start()
    while True:
        pending.wait()
        while time.time() - last[0] < quiet:              # wait until deliveries settle
            time.sleep(1)
        pending.clear()
        Pipeline(trigger="WATCH").run()


def main():
    ap = argparse.ArgumentParser(prog="python -m pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    w = sub.add_parser("watch")
    w.add_argument("--quiet", type=float, default=10)
    w.add_argument("--poll", type=float, default=15)
    a = sub.add_parser("approve")
    a.add_argument("model_id")
    a.add_argument("--by", type=int, required=True)
    a.add_argument("--note", required=True)
    sub.add_parser("score")
    sub.add_parser("status")
    args = ap.parse_args()
    if args.cmd == "run":
        Pipeline(trigger="MANUAL").run()
    elif args.cmd == "watch":
        watch(args.quiet, args.poll)
    elif args.cmd == "approve":
        print(approve(args.model_id, args.by, args.note))
    elif args.cmd == "score":
        Pipeline(trigger="MANUAL").run(score_only=True)
    elif args.cmd == "status":
        p = Pipeline()
        for r in p.q("SELECT run_id, trigger, status, started_at, summary FROM insight.pipeline_run ORDER BY run_id"):
            print(r)
        for r in p.q("""SELECT r.model_id, r.status, i.training_rows, i.metrics->'quality_gate' AS gate
                        FROM insight.model_registry r LEFT JOIN insight.model_version_info i USING (model_id)
                        ORDER BY r.model_id"""):
            print(r)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    main()
