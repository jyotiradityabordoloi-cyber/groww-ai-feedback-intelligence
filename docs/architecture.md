# Architecture

## Flow

```text
 Google Play (google-play-scraper)      CSV upload
            │                               │
            └──────────────┬────────────────┘
                           ▼
 ┌──────────────────── LangGraph: analysis graph ─────────────────────┐
 │ collect → validate ──(no valid rows)──► fail → END                  │
 │              │                                                      │
 │              ▼                                                      │
 │ clean+dedupe+date filter → sentiment → embeddings → cluster (≤5)    │
 │   → rank themes → verbatim quotes → fee-issue detection             │
 │                                   │                                 │
 │          identified ◄────────────┴──────────► insufficient evidence │
 │              ▼                                       │              │
 │   fetch official groww.in docs → validate sources    │              │
 │              └──────────────► generate reports ◄─────┘              │
 │                               (Groq or labelled template)           │
 │                                     ▼                               │
 │                     validate reports ──fail & LLM──► regenerate (1×) │
 │                                     ▼                               │
 │                prepare approval (content v1 + SHA-256) → END        │
 └─────────────────────────────────────────────────────────────────────┘
                           │   (no write path exists in this graph)
                           ▼
           Streamlit Approval Center: preview · edit (new version) · approve / reject
                           │  approve(version, hash)
                           ▼
 ┌──────────── LangGraph: execution graph ────────────┐
 │ execute_approved_actions → ActionExecutor          │
 │   └─ MCP client (stdio) ──► MCP server process     │
 │        append_weekly_pulse_to_notion  ──► Notion   │
 │        create_gmail_draft             ──► Gmail    │
 │        (each re-verifies approval + hash, dedupes) │
 └────────────────────────────────────────────────────┘
                           ▼
         SQLite: runs · reviews · themes · approvals · integration_actions · audit_events
         + data/exports/audit_log.jsonl
```

## Modules

| Area | Files | Notes |
|---|---|---|
| Config | `config/settings.py`, `config/constants.py` | Env-driven settings; hard limits (5 themes, 3 quotes, 250 words, 6 bullets, 2 sources) are constants, not settings. |
| Ingestion | `src/ingestion/*` | Play Store paging with continuation tokens, newest first, stops at window start / cap / end of data. CSV aliasing. Row validator reports every invalid row with reasons. |
| Preprocessing | `src/preprocessing/*` | Original `review_text` is never changed; `clean_text` is a masked, lower-cased copy. Content-dedupe only applies to rows without a source ID. |
| Intelligence | `src/intelligence/*` | Rating + lexicon sentiment; MiniLM embeddings (TF-IDF fallback) with disk cache; K-Means with silhouette-chosen k (3–5), outliers left unassigned; c-TF-IDF keywords; analytical priority score; verbatim quotes; rule-based fee evidence. |
| Retrieval | `src/retrieval/*` | Configured groww.in URLs only; Next.js page data parsed; navigation removed via a not-found-page fingerprint; soft-404s rejected; conflict and staleness flags. |
| Generation | `src/generation/*` | Prompts live in `prompts/`. Groq JSON mode + Pydantic validation + retries. Code inserts names, counts and quotes; the model only writes summaries/recommendations/bullets. Numbers in explainer bullets must appear in the cited source. |
| Workflow | `src/workflow/*` | Two compiled LangGraph graphs. |
| Approval | `src/approval/*` | Versioned content, hash-bound approval, audit log, executor. |
| Integrations | `src/integrations/*` | Notion API 2022-06-28 (`pages.create` with children in one call), Gmail `gmail.compose` drafts only. |
| MCP | `src/mcp_server/server.py` | `MCPServer` (MCP Python SDK v2) with exactly two tools. |
| Persistence | `src/database/*` | SQLAlchemy over SQLite; unique `(run_id, action_type)` prevents duplicate writes. |

## Design decisions

- **Evidence before prose.** Every number, theme membership, quote and fee-evidence ID is computed
  by deterministic code. The LLM is used only to *describe* already-selected evidence, and its output
  is checked (theme IDs must exist, cited review IDs must be in the evidence, explainer numbers must
  appear in the cited official text).
- **Works without an LLM.** Without `GROQ_API_KEY` the same pipeline runs with clearly labelled
  deterministic generators (`generator: deterministic-template` / `deterministic-extract`), so the
  app is demonstrable and testable offline.
- **Short reviews are counted but not clustered.** One- to three-word reviews ("good app") carry no
  topic and otherwise form a dominant "generic praise" cluster. They still count toward totals,
  sentiment and theme percentages (denominator = all analysed reviews).
- **Recency is relative to collected data.** If the collection cap means data spans only a few days,
  the recency component is disabled and the pulse says the trend was not assessed.
- **Separate graphs for analysis and writes.** The analysis graph physically has no node that can
  write externally (tested). Writes happen only in the execution graph after approval.
