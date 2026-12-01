# Evaluation

## Automated tests (73, all passing on 2026-12-01)

`python -m pytest` — runs in about 35 s, offline except for one test that starts the MCP server as a
local subprocess. Notion and Gmail are **mocks** (`tests/conftest.py`: `FakeNotion`,
`FakeGmailService`); no test writes to a real service. Review texts in tests are synthetic fixtures
and are labelled as such.

| Required scenario | Test |
|---|---|
| Empty CSV → clear error | `test_ingestion::test_empty_csv_gives_clear_error` |
| Duplicate reviews removed | `test_preprocessing::test_duplicate_ids_removed`, `test_generated_id_content_duplicates_removed_but_distinct_ids_kept` |
| Invalid ratings flagged | `test_ingestion::test_invalid_ratings_and_dates_are_flagged_not_dropped_silently` |
| Reviews outside window excluded | `test_preprocessing::test_reviews_outside_window_excluded` |
| Too few reviews → graceful fallback | `test_clustering::test_too_few_reviews_graceful_fallback`, `test_workflow::test_too_few_reviews_graceful` |
| More than five clusters → max five themes | `test_clustering::test_more_than_five_clusters_capped_at_five_themes` |
| Quote extraction exact | `test_clustering::test_quotes_are_exact_original_text` |
| No recurring fee issue → insufficient evidence | `test_fee_detection::test_no_fee_issue_returns_insufficient_evidence`, `test_workflow::test_no_fee_issue_path_skips_retrieval_and_flags_insufficient_evidence` |
| Unofficial source rejected | `test_report_validation::test_unofficial_sources_rejected`, `test_soft_404_and_offdomain_rejected_and_incomplete_flagged` |
| > 250 pulse words fails | `test_report_validation::test_pulse_over_250_words_fails`, `test_approval_gate::test_approval_blocked_when_edit_breaks_limits` |
| > 6 fee bullets fails | `test_report_validation::test_more_than_six_bullets_fails` |
| Approval rejected → no writes | `test_approval_gate::test_rejected_report_executes_nothing` |
| No approval → no writes | `test_approval_gate::test_no_approval_means_no_external_writes`, `test_workflow::test_execution_graph_blocks_without_approval_then_writes_once` |
| Content edited after approval → invalidated | `test_approval_gate::test_editing_after_approval_invalidates_it` |
| Notion succeeds, Gmail fails → only Gmail retried | `test_notion_integration::test_notion_succeeds_gmail_fails_only_gmail_retried` |
| Duplicate run retry → no duplicate Notion entry | `test_notion_integration::test_duplicate_run_retry_does_not_create_second_entry` |
| Gmail draft remains unsent | `test_gmail_integration::test_approved_run_creates_unsent_draft` |

## Live checks performed

- **Google Play**: collected 1,000 real reviews (5 batches via continuation tokens) for
  `com.nextbillion.groww`, `in`/`en`. With the default cap of 1,000 the newest reviews covered only
  ~10 days of the 12-week window; the report states this.
- **Official sources**: `https://groww.in/pricing` and `https://groww.in/calculators/brokerage-calculator`
  fetched and parsed live; `/pricing/stocks` correctly rejected as duplicate content of `/pricing`;
  a non-existent path was confirmed to return HTTP 200 without a title (soft-404) and is rejected.
- **MCP stdio**: the real server process was spawned and called; it listed exactly the two tools and
  refused an unapproved write with the reason visible to the client.
- **Streamlit**: all six pages rendered against a live run with no server errors.

## Live end-to-end approval (2026-12-01)

Run `run_20261130_180156_daa6f6` (1,000 real reviews) was approved by a human in the Approval Center
and executed over MCP stdio:

- **Notion:** exactly one new entry in "Groww Weekly Product Pulse" (Run ID set, Approval =
  Approved, Notion Write Status = Succeeded, Gmail Draft Status = Draft created, Reviews Analyzed =
  1000) with all 8 report sections (35 blocks). The database was created by
  `python -m src.integrations.notion_client --create-database`.
- **Gmail:** one draft, label `DRAFT` only (not sent), subject
  `Weekly Product Pulse + Customer Clarification — 2026-11-30`, `X-Pulse-Run-Id` header set,
  token scope `gmail.compose` only.
- Both actions succeeded on the first attempt; audit events `approved`, `notion_succeeded`,
  `gmail_draft_created (sent: false)` recorded.

Retry/duplicate behaviour is covered by the automated tests; it was not re-run against the live
services.

## Live Groq run (2026-12-01)

- `llama-3.3-70b-versatile` is no longer offered to this key; `openai/gpt-oss-120b` is now the default.
- A full analysis of the 1,000 sample reviews passed validation (pulse 237 words; explainer bullets
  grounded in groww.in text, including the "contract note" reference).
- First run exposed an over-claim: the largest cluster (98 reviews, only 29 mentioning charges) was
  named "High brokerage charges" from its 3 most central reviews. Fix: the model now sees 10 reviews
  spread across each theme and is told to name a mixed theme as mixed; the theme is now
  "Money deduction and high charges complaints".
- Remaining limitation: grounding checks numbers, not every qualitative phrase; the human approval
  step is the final check on wording.

## Known quality limitations from the live run

- Without Groq, theme names are keyword triples (e.g. "Money / Customer / Charges"); a Hinglish
  cluster appears because many `en` reviews are written in romanised Hindi.
- Sentiment is rating-led with a small lexicon; sarcasm and mixed reviews are approximated.
- Fee detection is lexicon-based; it found "overall trading charges (hidden / unexplained charges)"
  with 12 supporting reviews (confidence 0.70, heuristic). Misspellings are partly covered.
