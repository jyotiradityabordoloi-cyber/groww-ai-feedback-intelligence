# MCP approval flow

## Rules implemented

| # | Rule | Where it is enforced | Test |
|---|---|---|---|
| 1 | No Notion write before approval | `ApprovalManager.assert_approved` in `ActionExecutor.execute`; again inside the MCP tool | `test_no_approval_means_no_external_writes`, `test_mcp_tool_refuses_unapproved_run_even_if_called_directly`, `test_mcp_stdio_server_lists_tools_and_refuses_unapproved` |
| 2 | No Gmail draft before approval | same as above | same |
| 3 | Approval applies to exact content | approval stores `(version, sha256(content))`; tools compare hash **and** deep-equal payload | `test_mcp_tool_refuses_content_that_differs_from_approved` |
| 4 | Editing invalidates approval | `ApprovalManager.edit` creates version n+1 and marks earlier versions `superseded` | `test_editing_after_approval_invalidates_it`, `test_stale_approval_of_old_version_rejected` |
| 5 | Rejected report executes nothing | rejected status fails `assert_approved` | `test_rejected_report_executes_nothing` |
| 6 | Retries never duplicate | `integration_actions` unique `(run_id, action_type)`; succeeded actions skipped; Notion queried by Run ID before create; Gmail drafts carry `X-Pulse-Run-Id` and are looked up after an interrupted attempt | `test_duplicate_run_retry_does_not_create_second_entry`, `test_existing_notion_page_with_same_run_id_is_not_duplicated`, `test_retry_after_interrupted_call_finds_existing_draft` |
| 7 | Successful Notion write not repeated because Gmail failed | per-action status; executor skips succeeded actions | `test_notion_succeeds_gmail_fails_only_gmail_retried` |
| 8 | Gmail never sends | scope `gmail.compose`; only `drafts.create` is called; no send function in the module | `test_approved_run_creates_unsent_draft`, `test_module_has_no_send_function` |
| 9 | No email-sending MCP tool | server registers exactly two tools | `test_mcp_server_exposes_only_two_tools_and_no_send` |
| 10 | Separate success/failure per integration | `integration_actions` rows + audit events | `test_notion_failure_recorded_separately` |

Additional guards:
- Approval is refused if the content fails validation (pulse > 250 words, > 6 bullets, a bullet
  containing a number not present in the official source excerpts, promotional wording).
- The UI disables approval when analysis checks that an edit cannot fix have failed.

## Sequence

```text
Reviewer opens Approval Center
  └─ sees: full Notion payload preview, full Gmail draft (to/subject/body), source links, content hash
Edit?  → ApprovalManager.edit()  → version n+1 (pending), older versions superseded  [audit: content_edited]
Reject → status rejected                                                               [audit: rejected]
Approve and execute
  ├─ ApprovalManager.approve(run, version, hash)  (refused if stale or invalid)        [audit: approved]
  └─ ActionExecutor.execute(run)
       ├─ assert_approved(run)
       ├─ notion not yet succeeded? → MCP call append_weekly_pulse_to_notion(run_id, report, content_hash)
       │      server: assert approved · hash match · report == approved payload · not already succeeded
       │      → NotionWriter: query Run ID → pages.create(properties + 8 report sections)  [audit: notion_succeeded|notion_failed]
       └─ gmail not yet succeeded? → MCP call create_gmail_draft(run_id, subject, body, to, content_hash)
              server: same checks → drafts.create (never send)                         [audit: gmail_draft_created|gmail_failed]
Retry (only failed actions are offered)
```

## Running the MCP server on its own

```bash
python -m src.mcp_server.server        # stdio transport
```

It reads the same `.env` and SQLite database as the app, so an MCP client (for example Claude
Desktop) can call the tools, and they still refuse anything that is not an approved run.
