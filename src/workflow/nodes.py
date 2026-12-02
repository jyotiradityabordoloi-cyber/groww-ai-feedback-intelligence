"""LangGraph node implementations. Each node returns a partial state update."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable

import numpy as np

from config import constants as C
from config.settings import Settings
from src.approval.action_executor import ActionExecutor
from src.approval.approval_manager import ApprovalError, ApprovalManager
from src.approval.audit_logger import AuditLogger
from src.database.run_repository import RunRepository
from src.generation.analysis_llm import make_fee_describer, make_theme_namer
from src.generation.fee_explainer import generate_fee_explainer
from src.generation.groq_client import JSONLLM
from src.generation.product_pulse import generate_pulse
from src.generation.report_validator import validate_reports
from src.ingestion.google_play import fetch_google_play_reviews
from src.ingestion.review_validator import validate_reviews
from src.intelligence.clustering import cluster_embeddings
from src.intelligence.embeddings import Embedder
from src.intelligence.fee_issue_detection import FEE_CATEGORIES, detect_fee_issue
from src.intelligence.quote_extraction import extract_quotes
from src.intelligence.sentiment import analyze_sentiment, sentiment_distribution
from src.intelligence.theme_extraction import build_themes, top_themes
from src.preprocessing.cleaning import clean_reviews
from src.preprocessing.date_filter import filter_by_date, resolve_window
from src.preprocessing.deduplication import deduplicate
from src.retrieval.groww_sources import sources_for
from src.retrieval.official_source_fetcher import OfficialSourceFetcher
from src.retrieval.source_validator import validate_sources
from src.utils.dates import today_utc
from src.utils.logging import get_logger
from src.workflow.state import FeedbackState

log = get_logger(__name__)


@dataclass
class WorkflowDeps:
    settings: Settings
    repo: RunRepository
    llm: JSONLLM | None = None
    fetcher: OfficialSourceFetcher | None = None
    play_fetch_fn: Callable | None = None  # injectable google_play_scraper.reviews
    embedder: Embedder | None = None
    recipient: str = ""
    executor_service: Any = None  # WriteToolService for in-process MCP (tests)
    runtime: dict[str, Any] = field(default_factory=dict)  # non-serialisable per-run data (embeddings)

    @property
    def audit(self) -> AuditLogger:
        return AuditLogger(self.repo, self.settings.data_dir / "exports" / "audit_log.jsonl")

    @property
    def approvals(self) -> ApprovalManager:
        return ApprovalManager(self.repo, self.audit)


def make_nodes(deps: WorkflowDeps) -> dict[str, Callable[[FeedbackState], dict]]:
    s = deps.settings

    # 1 ------------------------------------------------------------------
    def collect_reviews(state: FeedbackState) -> dict:
        deps.repo.create_run(state["run_id"], state.get("source", "unknown"))
        if state.get("source") == "csv_upload":
            return {"reviews": state.get("input_records") or [],
                    "collection": {"mode": "csv_upload", "rows": len(state.get("input_records") or [])}}
        end = date.fromisoformat(state["end_date"]) if state.get("end_date") else None
        weeks = s.review_window_weeks
        if state.get("start_date") and end:
            weeks = max(1, -(-((end - date.fromisoformat(state["start_date"])).days + 1) // 7))
        res = fetch_google_play_reviews(
            s.google_play_app_id, s.google_play_country, s.google_play_language, weeks=weeks,
            max_reviews=s.max_reviews, batch_size=s.review_batch_size, raw_dir=s.data_dir / "raw",
            fetch_fn=deps.play_fetch_fn, today=end,
        )
        collection = {"mode": "google_play", "batches": res.batches, "fetched": res.fetched,
                      "kept": len(res.reviews), "stopped_because": res.stopped_because,
                      "raw_path": res.raw_path, "errors": res.errors}
        out: dict = {"reviews": res.reviews, "collection": collection}
        if not res.reviews and res.errors:
            out["error"] = "Google Play collection failed: " + "; ".join(res.errors)
        return out

    # 2 ------------------------------------------------------------------
    def validate_reviews_node(state: FeedbackState) -> dict:
        report = validate_reviews(state.get("reviews") or [])
        invalid = [{k: v for k, v in r.items() if k != "record"} | {"text": str((r.get("record") or {}).get("review_text") or "")[:200]}
                   for r in report.invalid]
        out = {"total_reviews": len(state.get("reviews") or []), "valid_reviews": len(report.valid),
               "invalid_rows": invalid, "validation_summary": report.summary, "reviews": report.valid}
        if not report.valid and not state.get("error"):
            out["error"] = "No valid reviews to analyse (all rows failed validation or no data was collected)."
        return out

    # 3 ------------------------------------------------------------------
    def clean_and_dedupe(state: FeedbackState) -> dict:
        unique, removed = deduplicate(state["reviews"])
        start, end = resolve_window(s.review_window_weeks, state.get("start_date"), state.get("end_date"))
        inside, outside = filter_by_date(unique, start, end)
        cleaned = clean_reviews(inside)
        processed = s.data_dir / "processed"
        processed.mkdir(parents=True, exist_ok=True)
        cols = ["review_id", "review_text", "rating", "review_date", "source"]
        # Short file name (run id suffix) keeps paths under the Windows 260-character limit.
        with (processed / f"r_{state['run_id'].rsplit('_', 1)[-1]}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(cleaned)
        return {"cleaned_reviews": cleaned, "duplicates_removed": [
                    {"review_id": r["review_id"], "duplicate_of": r["duplicate_of"], "reason": r["duplicate_reason"]}
                    for r in removed],
                "outside_window": len(outside), "start_date": start.isoformat(), "end_date": end.isoformat()}

    # 4 ------------------------------------------------------------------
    def sentiment_node(state: FeedbackState) -> dict:
        reviews = analyze_sentiment(state["cleaned_reviews"])
        return {"cleaned_reviews": reviews, "sentiment_summary": sentiment_distribution(reviews)}

    # 5 ------------------------------------------------------------------
    def embeddings_node(state: FeedbackState) -> dict:
        informative = [r for r in state["cleaned_reviews"] if r.get("informative")]
        embedder = deps.embedder or Embedder(s.embedding_backend, s.embedding_model, s.data_dir / "processed")
        X = embedder.encode([r["clean_text"] for r in informative]) if informative else np.zeros((0, 0))
        deps.runtime[state["run_id"]] = {"X": X, "ids": [r["review_id"] for r in informative]}
        return {"embedding_backend": embedder.backend_used or "none"}

    # 6 ------------------------------------------------------------------
    def cluster_node(state: FeedbackState) -> dict:
        rt = deps.runtime.get(state["run_id"], {})
        X = rt.get("X")
        if X is None or X.shape[0] == 0:
            res = cluster_embeddings(np.zeros((0, 2)), method=s.clustering_method)
        else:
            res = cluster_embeddings(X, method=s.clustering_method)
        rt["clustering"] = res
        label_by_id = {rid: int(l) for rid, l in zip(rt.get("ids", []), res.labels)}
        reviews = [{**r, "theme_id": (label_by_id.get(r["review_id"]) if label_by_id.get(r["review_id"], -1) >= 0 else None)}
                   for r in state["cleaned_reviews"]]
        return {"cleaned_reviews": reviews,
                "clustering": {"k": res.k, "method": res.method, "silhouette": res.silhouette, "note": res.note,
                               "unassigned": int((res.labels == -1).sum()) if len(res.labels) else 0}}

    # 7 ------------------------------------------------------------------
    def rank_node(state: FeedbackState) -> dict:
        rt = deps.runtime.get(state["run_id"], {})
        res = rt.get("clustering")
        by_id = {r["review_id"]: r for r in state["cleaned_reviews"]}
        aligned = [by_id[i] for i in rt.get("ids", [])]
        if res is None or res.k == 0:
            return {"themes": [], "top_themes": []}
        namer = make_theme_namer(deps.llm) if deps.llm else None
        themes = build_themes(aligned, res, total_reviews=len(state["cleaned_reviews"]),
                              end_date=date.fromisoformat(state["end_date"]), namer=namer, ranking=s.theme_ranking)
        return {"themes": themes, "top_themes": top_themes(themes)}

    # 8 ------------------------------------------------------------------
    def quotes_node(state: FeedbackState) -> dict:
        by_id = {r["review_id"]: r for r in state["cleaned_reviews"]}
        result = extract_quotes(state.get("top_themes") or [], by_id)
        return {"quotes_result": {k: v for k, v in result.items() if k != "quotes"}, "quotes": result["quotes"]}

    # 9 ------------------------------------------------------------------
    def fee_node(state: FeedbackState) -> dict:
        describer = make_fee_describer(deps.llm) if deps.llm else None
        return {"fee_issue": detect_fee_issue(state["cleaned_reviews"], s.min_fee_evidence, describer)}

    # 10 -----------------------------------------------------------------
    def retrieval_node(state: FeedbackState) -> dict:
        fee = state["fee_issue"]
        cat = fee["fee_category"]
        patterns = list(FEE_CATEGORIES[cat]["patterns"])
        if cat == "unspecified_charges":  # overall charges: any named fee on the page is relevant
            patterns = list(dict.fromkeys(p for spec in FEE_CATEGORIES.values() for p in spec["patterns"]))
        urls = sources_for(cat, s.official_sources_file)
        fetcher = deps.fetcher or OfficialSourceFetcher()
        docs = [d.to_dict() for d in fetcher.fetch_many(urls, patterns)]
        validation = validate_sources(docs, patterns)
        return {"official_sources": docs, "source_validation": validation}

    # 11 -----------------------------------------------------------------
    def generate_node(state: FeedbackState) -> dict:
        attempts = int(state.get("generation_attempts", 0)) + 1
        reviews = state["cleaned_reviews"]
        coverage = ""
        if reviews:
            # One plain line for readers: the actual review dates and how many were analysed.
            from datetime import date

            dates = sorted(r["review_date"] for r in reviews)
            a, b = date.fromisoformat(dates[0][:10]), date.fromisoformat(dates[-1][:10])
            first = f"{a.day} {a.strftime('%b')}" + ("" if a.year == b.year else f" {a.year}")
            coverage = f"Reporting period: {first} – {b.day} {b.strftime('%b %Y')} · {len(reviews):,} reviews"
        pulse = generate_pulse(state.get("top_themes") or [], state.get("quotes") or [], state["start_date"],
                               state["end_date"], len(reviews), deps.llm, coverage)
        explainer = generate_fee_explainer(state.get("fee_issue") or {}, state.get("source_validation"),
                                           today_utc().isoformat(), deps.llm)
        return {"weekly_pulse": pulse, "fee_explanation": explainer, "generation_attempts": attempts}

    # 12 -----------------------------------------------------------------
    def validate_node(state: FeedbackState) -> dict:
        return {"validation_results": validate_reports(state)}

    # 13 -----------------------------------------------------------------
    def prepare_approval_node(state: FeedbackState) -> dict:
        full = dict(state)
        full.pop("input_records", None)
        full["run_status"] = "awaiting_approval"
        full["approval_status"] = C.APPROVAL_PENDING
        full["notion_status"] = C.ACTION_NOT_STARTED
        full["gmail_status"] = C.ACTION_NOT_STARTED
        approval = deps.approvals.prepare(full, deps.recipient or s.gmail_default_recipient)
        full["approval"] = {"version": approval["version"], "content_hash": approval["content_hash"]}
        deps.repo.save_run_result(state["run_id"], full)
        deps.audit.log(state["run_id"], "analysis_completed", validation_passed=state["validation_results"]["passed"],
                       themes=len(state.get("themes") or []), fee_status=(state.get("fee_issue") or {}).get("status"))
        deps.runtime.pop(state["run_id"], None)
        return {"run_status": "awaiting_approval", "approval_status": C.APPROVAL_PENDING,
                "notion_status": C.ACTION_NOT_STARTED, "gmail_status": C.ACTION_NOT_STARTED,
                "approval": full["approval"]}

    def fail_node(state: FeedbackState) -> dict:
        full = dict(state)
        full.pop("input_records", None)
        full["run_status"] = "failed"
        deps.repo.create_run(state["run_id"], state.get("source", "unknown"))
        deps.repo.save_run_result(state["run_id"], full)
        deps.audit.log(state["run_id"], "analysis_failed", error=state.get("error"))
        return {"run_status": "failed"}

    # 14 -----------------------------------------------------------------
    def execute_node(state: FeedbackState) -> dict:
        executor = ActionExecutor(s, deps.repo, deps.approvals, service=deps.executor_service)
        try:
            out = executor.execute(state["run_id"])
        except ApprovalError as exc:
            deps.audit.log(state["run_id"], "execution_blocked", reason=str(exc))
            return {"execution": {"blocked": str(exc)}, "notion_status": C.ACTION_NOT_STARTED,
                    "gmail_status": C.ACTION_NOT_STARTED}
        a = out["actions"]
        return {"execution": out, "notion_status": a.get(C.ACTION_NOTION, {}).get("status", C.ACTION_NOT_STARTED),
                "gmail_status": a.get(C.ACTION_GMAIL, {}).get("status", C.ACTION_NOT_STARTED)}

    return {
        "collect_reviews": collect_reviews,
        "validate_reviews": validate_reviews_node,
        "clean_and_deduplicate": clean_and_dedupe,
        "analyze_sentiment": sentiment_node,
        "generate_embeddings": embeddings_node,
        "cluster_themes": cluster_node,
        "rank_themes": rank_node,
        "extract_quotes": quotes_node,
        "detect_fee_issue": fee_node,
        "retrieve_official_docs": retrieval_node,
        "generate_reports": generate_node,
        "validate_reports": validate_node,
        "prepare_approval": prepare_approval_node,
        "fail": fail_node,
        "execute_approved_actions": execute_node,
    }
