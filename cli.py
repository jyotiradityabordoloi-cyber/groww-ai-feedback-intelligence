"""Command-line entry points (the Streamlit app is the main interface).

    python cli.py analyze --source google_play
    python cli.py analyze --source csv --csv data/sample_reviews.csv
    python cli.py runs
    python cli.py show RUN_ID
    python cli.py status --live

Approval and execution are deliberately NOT available here: they happen in the
Streamlit Approval Center, where the full payload is displayed first.
"""
from __future__ import annotations

import argparse
import json
import sys

from config.settings import get_settings
from src.database.db import init_db
from src.database.run_repository import RunRepository
from src.generation.groq_client import get_llm
from src.ingestion.csv_loader import dataframe_to_records, load_reviews_csv
from src.integrations.integration_status import integration_status
from src.utils.logging import setup_logging
from src.workflow.graph import run_analysis
from src.workflow.nodes import WorkflowDeps


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Groww AI Feedback Intelligence")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze")
    a.add_argument("--source", choices=["google_play", "csv"], default="google_play")
    a.add_argument("--csv")
    a.add_argument("--start")
    a.add_argument("--end")
    sub.add_parser("runs")
    sh = sub.add_parser("show")
    sh.add_argument("run_id")
    st = sub.add_parser("status")
    st.add_argument("--live", action="store_true")
    args = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    settings = get_settings()
    setup_logging(settings.log_level)
    problems = settings.validate()
    if problems["errors"]:
        print("Configuration errors:\n- " + "\n- ".join(problems["errors"]), file=sys.stderr)
        return 2
    init_db(settings.database_url)
    repo = RunRepository(settings.database_url)

    if args.cmd == "analyze":
        records = None
        source = "google_play"
        if args.source == "csv":
            if not args.csv:
                print("--csv is required with --source csv", file=sys.stderr)
                return 2
            records = dataframe_to_records(load_reviews_csv(args.csv))
            source = "csv_upload"
        deps = WorkflowDeps(settings=settings, repo=repo, llm=get_llm(settings))
        state = run_analysis(deps, source, records, args.start, args.end)
        print(json.dumps({
            "run_id": state["run_id"], "status": state.get("run_status"), "error": state.get("error"),
            "period": [state.get("start_date"), state.get("end_date")],
            "collection": state.get("collection"), "validation": state.get("validation_summary"),
            "analyzed": len(state.get("cleaned_reviews") or []), "embedding_backend": state.get("embedding_backend"),
            "clustering": state.get("clustering"),
            "themes": [(t["name"], t["review_count"], t["priority_score"]) for t in state.get("themes") or []],
            "fee_issue": {k: (state.get("fee_issue") or {}).get(k) for k in
                          ("status", "fee_name", "evidence_count", "confidence", "candidate_counts")},
            "fee_explainer_status": (state.get("fee_explanation") or {}).get("status"),
            "validation_passed": (state.get("validation_results") or {}).get("passed"),
            "failed_checks": [c for c in (state.get("validation_results") or {}).get("checks", []) if not c["passed"]],
        }, indent=2, ensure_ascii=False, default=str))
        print("\n" + (state.get("weekly_pulse") or {}).get("text", ""))
        print("\n" + (state.get("fee_explanation") or {}).get("text", ""))
    elif args.cmd == "runs":
        for r in repo.list_runs():
            print(f"{r['run_id']}  {r['status']:<20} {r['approval_status']:<10} {r['analyzed_reviews']:>5} reviews  "
                  f"{', '.join(r['top_themes'])}")
    elif args.cmd == "show":
        print(json.dumps(repo.get_run(args.run_id), indent=2, ensure_ascii=False, default=str)[:20000])
    elif args.cmd == "status":
        print(json.dumps(integration_status(settings, live=args.live), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
