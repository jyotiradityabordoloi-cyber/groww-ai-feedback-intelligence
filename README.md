# Groww AI Feedback Intelligence

Turns public Groww Google Play reviews into an evidence-backed weekly product pulse and a
customer-support fee explanation, then — **only after a human approves the exact content** —
appends a Notion entry and creates an unsent Gmail draft through two narrowly scoped MCP tools.

> Portfolio prototype. Not affiliated with Groww. Uses only public reviews and public groww.in pages.

## 1. Problem

Hundreds of reviews arrive every week. Reading them, spotting recurring problems, writing an internal
update and drafting a consistent answer to a common fee question is slow and error-prone. This app
automates the analysis while keeping every claim traceable to review IDs or official pages, and keeps
a human in control of anything that leaves the machine.

## 2. Architecture

```text
Google Play / CSV → validate → clean, dedupe, date-filter → sentiment → embeddings → clusters (≤5)
  → ranked themes → 3 verbatim quotes → fee-issue evidence ─┬─ insufficient → explicit status
                                                            └─ identified → official groww.in docs
  → weekly pulse (≤250 words) + fee explainer (≤6 bullets, 2 sources) → validation
  → approval request (versioned, SHA-256 bound)  ── STOP ──
Human: preview · edit · approve/reject (Streamlit)
  → execution graph → MCP stdio → append_weekly_pulse_to_notion / create_gmail_draft
  → per-action status + audit log (SQLite + JSONL)
```

Details: [docs/architecture.md](docs/architecture.md) · approval rules: [docs/mcp_approval_flow.md](docs/mcp_approval_flow.md)

## 3. Technology

Streamlit · Python 3.11+ · Groq SDK · LangGraph · google-play-scraper · Pandas ·
Sentence Transformers (`all-MiniLM-L6-v2`) + scikit-learn · Pydantic · SQLite/SQLAlchemy ·
Notion API · Gmail API (OAuth, `gmail.compose`) · MCP Python SDK v2 · Plotly · Pytest.
Exact tested versions are pinned in `requirements.txt`.

## 4. Installation

```bash
python -m venv .venv
.venv\Scripts\activate                       # macOS/Linux: source .venv/bin/activate
pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu   # optional, smaller
pip install -r requirements-ml.txt           # or requirements.txt for the light TF-IDF install
copy .env.example .env                       # macOS/Linux: cp .env.example .env
```

On Windows keep the project in a short path (PyTorch has very long file names). Full guide:
[docs/setup.md](docs/setup.md). Free hosting: [docs/deploy.md](docs/deploy.md).

## 5. Environment variables

See `.env.example`. Key ones: `GROQ_API_KEY`, `GROQ_MODEL`, `GOOGLE_PLAY_APP_ID`
(`com.nextbillion.groww`), `GOOGLE_PLAY_COUNTRY` (`in`), `GOOGLE_PLAY_LANGUAGE` (`en`),
`REVIEW_WINDOW_WEEKS` (12), `MAX_REVIEWS` (1000), `MIN_FEE_EVIDENCE` (3), `NOTION_API_KEY`,
`NOTION_DATABASE_ID`, `GMAIL_CREDENTIALS_FILE`, `GMAIL_TOKEN_FILE`, `MCP_TRANSPORT` (stdio).
Secrets are never shown in the UI (Configuration shows only *set / not set*).

## 6. Google Play collection

Review Intelligence → *Google Play (live)* → choose dates and *Max reviews* → **Run analysis**.
Reviews are fetched newest-first in batches of 200 using continuation tokens until the window start,
the cap, or the end of available data. Raw responses (without reviewer names) are saved to
`data/raw/`; the processed set to `data/processed/`. If the cap is reached, the report says that only
the newest reviews were analysed. Alternatively upload a CSV with `review_text`, `review_date`,
`rating` (and ideally `review_id`); `data/sample_reviews.csv` holds 1,000 real reviews collected on
2026-11-30.

## 7. Groq

Set `GROQ_API_KEY`. The model names themes, writes theme summaries / observation / three
recommendations, rewrites the fee confusion summary, and drafts explainer bullets. Code inserts all
counts, names and quotes; outputs are schema-validated and grounded (unknown theme IDs, uncited
bullets and bullets with numbers not in the cited source are dropped). Without a key, labelled
deterministic generators are used.

## 8. Notion

Create the **Groww Weekly Product Pulse** database (properties in [docs/setup.md](docs/setup.md)),
share it with your integration, set `NOTION_API_KEY` and `NOTION_DATABASE_ID`. Each approved run
creates a **new** page (Run ID checked first) with sections: Executive Summary, Top Three Customer
Themes, Customer Quotations, Identified Fee Misunderstanding, Fee Explanation, Official Sources,
Dataset Information, Run Metadata (including the structured JSON payload).

## 9. Gmail OAuth

Create a Desktop OAuth client, save it as `credentials.json`, then run
`python -m src.integrations.gmail_client --authorize`. Scope is `gmail.compose` only. Drafts use the
subject `Weekly Product Pulse + Customer Clarification — <date>` and contain the approved pulse and
fee snippet. Nothing is ever sent.

## 10. MCP server

`src/mcp_server/server.py` exposes exactly `append_weekly_pulse_to_notion` and `create_gmail_draft`
(no send tool). Each tool independently re-checks the SQLite approval record, the content hash and
the payload, and refuses duplicates. The app calls them over stdio; you can also run
`python -m src.mcp_server.server` for another MCP client.

## 11. Approval workflow

1. Analysis ends at **awaiting approval** — there is no write node in the analysis graph.
2. Approval Center shows the full Notion entry, the full email (to/subject/body), sources and the
   content hash.
3. **Edit before approval** saves a new version; any earlier approval is superseded.
4. **Approve and execute** approves that exact version+hash and runs both actions; **Reject** records
   a reason and nothing runs.
5. Statuses are tracked separately; a failed action can be retried without repeating a successful one.

The UI labels the three stages distinctly: report *generated* → *approved* → action *succeeded*.

## 12. Run

The interface is a dark analytics dashboard with a persistent left sidebar: Overview, Review
Intelligence, AI Insights, Reports, Approval Center, Run History and Configuration. Page modules live in
`views/`, reusable components (KPI cards, status pills, theme cards, timeline, review table, charts) in
`ui/`, and the colour tokens in `.streamlit/config.toml` plus `ui/theme.py`.

**First-time tutorial.** New users get a welcome modal and a three-step tour (Analyse reviews → Explore
insights → Approve reports) that highlights the relevant controls. Finishing or skipping it is saved per user
in the `user_settings` table, so it never reappears on its own; replay it from **Configuration → Help &
tutorial** or the sidebar's **Replay tutorial** button.

**Feedback assistant (Beta).** The suggested questions on Review Intelligence are answered by computing
from the current run's data (counts, themes, fee evidence and verbatim quotes with review IDs). No text is
generated, so answers cannot invent facts.

```bash
streamlit run app.py
python cli.py analyze --source google_play          # headless analysis (no approval/execution in CLI)
python cli.py analyze --source csv --csv data/sample_reviews.csv
python cli.py runs
python cli.py status --live
```

## 13. Tests

```bash
python -m pytest        # 92 tests, ~65 s; Notion/Gmail mocked; one test spawns the MCP server;
                        # tests/test_ui_pages.py renders every page with Streamlit AppTest
```

Coverage of every required scenario: [docs/evaluation.md](docs/evaluation.md).

## 14. Sample outputs

Real output from live reviews, written with Groq (`openai/gpt-oss-120b`):
[docs/sample_outputs.md](docs/sample_outputs.md).

| Overview | Review Intelligence |
|---|---|
| ![overview](docs/screenshots/overview.jpg) | ![reviews](docs/screenshots/review_intelligence.jpg) |
| **AI Insights** | **Reports** |
| ![insights](docs/screenshots/ai_insights.jpg) | ![reports](docs/screenshots/reports.jpg) |
| **Approval Center** | **Run History** |
| ![approval](docs/screenshots/approval_center.jpg) | ![history](docs/screenshots/run_history.jpg) |
| **Configuration** | |
| ![configuration](docs/screenshots/configuration.jpg) | |

Notion entry and Gmail draft screenshots: pending (need credentials, see checklist).

## 15. Limitations and data caveats

- Google Play returns what its public endpoint exposes; volume per window varies and the
  `MAX_REVIEWS` cap may cover only the most recent days. Reviews are a self-selected sample.
- Language `en` still includes romanised Hindi; these form their own cluster.
- Sentiment is rating-led plus a lexicon; fee detection is lexicon-based with a configurable minimum
  of independent reviews. Confidence values are heuristics, labelled as such.
- The priority score is an analytical ranking aid, not a measure of business impact.
- Official-source extraction is tuned to groww.in's current page structure; pages can change. URLs are
  re-validated on every run and the explainer is withheld if two valid sources are not found.
- Groq, Notion and Gmail were verified live on 2026-12-01 (see docs/evaluation.md). Groq retired the Llama 3.3 70B model for this key; the default is now `openai/gpt-oss-120b` (set `GROQ_MODEL` to change it).

## Manual setup checklist

- [x] Create `.env` from `.env.example`
- [x] `GROQ_API_KEY` (optional) and confirm the model under Configuration → Check connections
- [x] Notion integration + **Groww Weekly Product Pulse** database shared with it; set ID and key
- [x] Gmail API enabled, Desktop OAuth client → `credentials.json`; run the `--authorize` command
- [x] Run one analysis, approve it, and confirm one Notion entry + one unsent Gmail draft
- [ ] Add Notion and Gmail screenshots to `docs/screenshots/`
- [ ] Optional: record the ≤3-minute demo video
