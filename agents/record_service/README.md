# Incident Record Management Service

Story 10 implements the FastAPI service that owns Markdown incident record
persistence. Agents and the UI should call this service instead of writing
record files directly.

Run locally:

```sh
make seed local
make serve local
```

Default local storage paths come from `agents/config/common.yaml` plus the
selected environment overlay:

- `storage.incident_records_path=.data/.incident-state/incidents`
- `storage.postmortem_reports_path=.data/.incident-state/reports`
- `storage.generated_runbooks_path=.data/.incident-state/runbooks`
- `storage.generated_scripts_path=.data/.incident-state/scripts`

Use `AGENT_CONFIG_PATH` to point the service at a different environment config.
Do not pass independent record/report path overrides; the `storage` section is
the system's filesystem context contract.

Core APIs:

- `POST /incidents`: create an incident record.
- `GET /incidents?status=active|closed|all`: list incidents.
- `GET /incidents/{incident_id}`: read a record.
- `PATCH /incidents/{incident_id}`: update metadata, summary, or current status.
- `POST /incidents/{incident_id}/approve`: approve a detected incident and move
  it to `triggered`.
- `POST /incidents/{incident_id}/close`: close a record and optionally link a
  post-incident report.
- `POST /incidents/{incident_id}/timeline`: append a timeline update.
- `POST /incidents/{incident_id}/status-updates`: append a status update and
  update current status metadata.
- `POST /incidents/{incident_id}/decisions`: append a decision row.
- `POST /incidents/{incident_id}/actions`: append an action row.
- `POST /incidents/{incident_id}/approvals`: append an approval row.
- `POST /incidents/{incident_id}/evidence`: append an evidence row.
- `POST /incidents/{incident_id}/communications`: append a communication row.
- `POST /incidents/{incident_id}/postmortem`: generate or refresh a Markdown
  post-mortem report for a resolved or closed incident, store it under
  `storage.postmortem_reports_path`, and link it from the incident record.
- `GET /reports`: list generated post-incident reports by source incident time.
- `GET /reports/{report_path}`: fetch a generated post-incident report.
- `POST /incidents/{incident_id}/runbook`: generate a candidate Markdown
  runbook for a resolved or closed incident, or create a pending refresh diff
  when an approved runbook already exists.
- `GET /incidents/{incident_id}/runbook`: read generated runbook review state,
  comments, pending refresh content, and diff metadata for the UI.
- `POST /incidents/{incident_id}/runbook/comments`: add an inline review
  comment to the generated runbook.
- `POST /incidents/{incident_id}/runbook/approve`: approve a candidate runbook
  or pending refresh diff and promote it to the stable runbook path.
- `POST /incidents/{incident_id}/runbook/request-changes`: mark the current
  candidate or pending diff as needing changes without replacing approved
  content.
- `GET /incidents/{incident_id}/runbooks/context`: return ranked, approved
  runbooks that match the incident's affected service and incident type for
  advisory agent context.
- `GET /runbooks/{runbook_path}`: fetch a generated runbook from
  `storage.generated_runbooks_path`.
- `GET /runbooks`: list generated runbooks by source incident time.

The operator UI is a separate service under `agents/web_ui`. `make serve local`
starts both the record API and the UI for local demos.

Storage design:

- `MarkdownRecordStore` owns all file IO.
- API handlers do not manipulate Markdown directly.
- Writes use per-record in-process locks and atomic temp-file replacement.
- Generated runbooks use stable paths, pending refresh files, and sidecar review
  comments under `storage.generated_runbooks_path`.
- Stable runbook paths are KB-oriented, such as
  `<incident_type_id>-runbook.md`; they do not include source incident
  timestamps. Later matching incidents refresh the existing KB path by creating
  a pending diff.
- Runbook context retrieval only returns approved stable runbooks. Candidate,
  changes-requested, pending, missing, or malformed runbooks are ignored.
- Runbook synthesis uses the configured OpenAI-compatible model provider when
  model environment variables are present, and falls back to deterministic local
  synthesis when credentials are absent.
- `UpdateHook.after_write()` is called after durable writes so git sync can be
  added later without changing API handlers.

The locking model is sufficient for the local demo service running as a single
process. A future multi-replica deployment should add a distributed lock or move
record writes behind a single writer.
