"""Human approval bound to an exact content version.

Content = {notion_payload, email}. Its SHA-256 (canonical JSON) is stored with
each version. Approval names a version AND its hash; any edit creates a new
version and supersedes earlier ones (including an approved one), so a stale
approval can never authorise changed content. External writes check
`assert_approved()` against the content they are about to send.
"""
from __future__ import annotations

import copy
from typing import Any

from config import constants as C
from src.approval.audit_logger import AuditLogger
from src.database.run_repository import RunRepository
from src.generation.fee_explainer import STATUS_COMPLETE, render_explainer, ungrounded_numbers
from src.generation.report_validator import PROMOTIONAL, validate_fee_bullets, validate_pulse_text
from src.utils.dates import today_utc
from src.utils.text_utils import stable_hash


class ApprovalError(RuntimeError):
    pass


def email_subject(run_date: str) -> str:
    return C.EMAIL_SUBJECT_TEMPLATE.format(date=run_date)


def compose_email_body(pulse_text: str, fee_text: str) -> str:
    return (
        "Section 1: Weekly Product Pulse\n\n"
        f"{pulse_text}\n\n"
        "Section 2: Fee Explanation (reusable customer support snippet)\n\n"
        f"{fee_text}\n"
    )


def build_content(state: dict[str, Any], recipient: str = "") -> dict[str, Any]:
    """Assemble the exact payloads that would be written to Notion and Gmail."""
    run_date = (state.get("run_date") or today_utc().isoformat())
    fee = state.get("fee_issue") or {}
    expl = state.get("fee_explanation") or {}
    pulse = state.get("weekly_pulse") or {}
    top = state.get("top_themes") or []
    fee_summary = (
        {
            "status": "identified",
            "fee_name": fee.get("fee_name"),
            "confusion_description": fee.get("confusion_description"),
            "supporting_review_ids": fee.get("supporting_review_ids", []),
            "evidence_count": fee.get("evidence_count"),
            "confidence": fee.get("confidence"),
        }
        if fee.get("status") == "identified"
        else {"status": C.INSUFFICIENT_EVIDENCE, "detail": fee.get("confusion_description")}
    )
    notion_payload = {
        "run_id": state["run_id"],
        "date": run_date,
        "analysis_period": {"start": state.get("start_date"), "end": state.get("end_date")},
        "reviews_analyzed": len(state.get("cleaned_reviews") or []),
        "top_themes": [t["name"] for t in top],
        "top_theme_details": [
            {"name": t["name"], "review_count": t["review_count"], "percentage": t["percentage"],
             "priority_score": t.get("priority_score"), "representative_review_ids": t["representative_review_ids"][:5]}
            for t in top
        ],
        "weekly_pulse": pulse.get("text", ""),
        "quotes": [{k: q[k] for k in ("quote", "review_id", "review_date", "rating")} for q in state.get("quotes") or []],
        "identified_fee_issue": fee_summary,
        "fee_explanation_status": expl.get("status"),
        "fee_explanation_heading": expl.get("heading"),
        "explanation_bullets": [b["text"] for b in expl.get("bullets", [])],
        "fee_explanation_text": expl.get("text", ""),
        "source_links": [s["url"] for s in expl.get("sources", [])] if expl.get("status") == STATUS_COMPLETE else [],
        "source_excerpts": (expl.get("source_text") or {}) if expl.get("status") == STATUS_COMPLETE else {},
        "last_checked": expl.get("last_checked"),
        "dataset": {
            "source": state.get("source"),
            "total_reviews": state.get("total_reviews"),
            "valid_reviews": state.get("valid_reviews"),
            "analyzed_reviews": len(state.get("cleaned_reviews") or []),
            "sentiment": state.get("sentiment_summary"),
        },
        "run_metadata": {
            "pulse_generator": pulse.get("generator"),
            "explainer_generator": expl.get("generator"),
            "embedding_backend": state.get("embedding_backend"),
            "validation_passed": (state.get("validation_results") or {}).get("passed"),
        },
    }
    email = {
        "to": recipient,
        "subject": email_subject(run_date),
        "body": compose_email_body(pulse.get("text", ""), expl.get("text", "")),
    }
    return {"notion_payload": notion_payload, "email": email}


def content_hash(content: dict[str, Any]) -> str:
    return stable_hash(content)


def validate_content(content: dict[str, Any]) -> dict[str, Any]:
    checks = validate_pulse_text(content["notion_payload"]["weekly_pulse"])
    checks += validate_fee_bullets(content["notion_payload"]["explanation_bullets"])
    np_ = content["notion_payload"]
    checks.append({"name": "Run ID present", "passed": bool(np_.get("run_id")), "detail": ""})
    checks.append({"name": "Email subject format", "passed": content["email"]["subject"] == email_subject(np_["date"]),
                   "detail": content["email"]["subject"]})
    checks.append({"name": "Email body contains approved pulse",
                   "passed": np_["weekly_pulse"] in content["email"]["body"], "detail": ""})
    if np_.get("explanation_bullets"):
        all_source_text = " ".join(" ".join(v) for v in (np_.get("source_excerpts") or {}).values())
        bad = [b[:50] for b in np_["explanation_bullets"] if ungrounded_numbers(b, all_source_text)]
        checks.append({"name": "Fee bullets: every number appears in an official source", "passed": not bad,
                       "detail": "; ".join(bad)})
        promo = [b[:50] for b in np_["explanation_bullets"] if PROMOTIONAL.search(b)]
        checks.append({"name": "Fee bullets: neutral wording", "passed": not promo, "detail": "; ".join(promo)})
    return {"passed": all(c["passed"] for c in checks), "checks": checks}


class ApprovalManager:
    def __init__(self, repo: RunRepository, audit: AuditLogger):
        self.repo = repo
        self.audit = audit

    # ----------------------------------------------------------- versions
    def prepare(self, state: dict[str, Any], recipient: str = "") -> dict[str, Any]:
        """Create version 1 for a run (idempotent: returns the latest version if one exists)."""
        run_id = state["run_id"]
        existing = self.repo.latest_approval(run_id)
        if existing:
            return existing
        content = build_content(state, recipient)
        row = self.repo.add_approval_version(run_id, content, content_hash(content))
        self.audit.log(run_id, "approval_requested", version=row["version"], content_hash=row["content_hash"],
                       analysis_validation_passed=(state.get("validation_results") or {}).get("passed"))
        return row

    def current(self, run_id: str) -> dict[str, Any] | None:
        return self.repo.latest_approval(run_id)

    def edit(self, run_id: str, *, pulse_text: str | None = None, fee_heading: str | None = None,
             fee_bullets: list[str] | None = None, recipient: str | None = None) -> dict[str, Any]:
        latest = self.repo.latest_approval(run_id)
        if not latest:
            raise ApprovalError("No content to edit for this run.")
        content = copy.deepcopy(latest["content"])
        np_ = content["notion_payload"]
        if pulse_text is not None:
            np_["weekly_pulse"] = pulse_text.strip()
        if fee_bullets is not None or fee_heading is not None:
            if np_.get("fee_explanation_status") != STATUS_COMPLETE:
                raise ApprovalError("The fee explanation is not complete; it cannot be edited into a customer snippet.")
            if fee_bullets is not None:
                np_["explanation_bullets"] = [b.strip() for b in fee_bullets if b.strip()]
            if fee_heading is not None:
                np_["fee_explanation_heading"] = fee_heading.strip()
            sources = [{"url": u, "title": None} for u in np_["source_links"]]
            fee = np_["identified_fee_issue"]
            np_["fee_explanation_text"] = render_explainer(
                {"fee_name": fee["fee_name"], "confusion_description": fee["confusion_description"]},
                np_["fee_explanation_heading"], [{"text": b, "sources": []} for b in np_["explanation_bullets"]],
                sources, np_["last_checked"],
            )
        if recipient is not None:
            content["email"]["to"] = recipient.strip()
        content["email"]["body"] = compose_email_body(np_["weekly_pulse"], np_["fee_explanation_text"])
        new_hash = content_hash(content)
        if new_hash == latest["content_hash"]:
            return latest
        row = self.repo.add_approval_version(run_id, content, new_hash)
        self.audit.log(run_id, "content_edited", new_version=row["version"], content_hash=new_hash,
                       superseded_version=latest["version"], previous_status=latest["status"])
        return row

    # ----------------------------------------------------------- decisions
    def approve(self, run_id: str, version: int, expected_hash: str, approver: str = "reviewer") -> dict[str, Any]:
        latest = self.repo.latest_approval(run_id)
        if not latest:
            raise ApprovalError("Nothing to approve.")
        if latest["version"] != version or latest["content_hash"] != expected_hash:
            raise ApprovalError("Stale approval: the content changed after it was displayed. Review the latest version.")
        if latest["status"] != C.APPROVAL_PENDING:
            raise ApprovalError(f"Version {version} is {latest['status']}, not pending.")
        if content_hash(latest["content"]) != latest["content_hash"]:
            raise ApprovalError("Stored content does not match its hash; approval refused.")
        check = validate_content(latest["content"])
        if not check["passed"]:
            failed = ", ".join(c["name"] for c in check["checks"] if not c["passed"])
            raise ApprovalError(f"Content fails validation ({failed}); edit it before approving.")
        row = self.repo.set_approval_status(run_id, version, C.APPROVAL_APPROVED, decided_by=approver)
        self.repo.update_run_status(run_id, "approved")
        self.audit.log(run_id, "approved", version=version, content_hash=expected_hash, approver=approver)
        return row

    def reject(self, run_id: str, version: int, reason: str = "", approver: str = "reviewer") -> dict[str, Any]:
        latest = self.repo.latest_approval(run_id)
        if not latest or latest["version"] != version:
            raise ApprovalError("Stale rejection: version is not the latest.")
        row = self.repo.set_approval_status(run_id, version, C.APPROVAL_REJECTED, decided_by=approver, note=reason)
        self.repo.update_run_status(run_id, "rejected")
        self.audit.log(run_id, "rejected", version=version, reason=reason, approver=approver)
        return row

    # ------------------------------------------------------------- guard
    def assert_approved(self, run_id: str, content: dict[str, Any] | None = None) -> dict[str, Any]:
        """Raise unless the latest version is approved and (if given) `content` is exactly that version."""
        latest = self.repo.latest_approval(run_id)
        if not latest:
            raise ApprovalError("No approval exists for this run.")
        if latest["status"] != C.APPROVAL_APPROVED:
            raise ApprovalError(f"Latest version is {latest['status']}; external writes require approval.")
        if content_hash(latest["content"]) != latest["content_hash"]:
            raise ApprovalError("Approved content hash mismatch.")
        if content is not None and content_hash(content) != latest["content_hash"]:
            raise ApprovalError("Content differs from the approved version.")
        return latest
