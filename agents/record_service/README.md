# Incident Record Management Service

Story 10 implements the FastAPI service that owns Markdown incident record
persistence. Agents and the UI should call this service instead of writing
record files directly.

Run locally:

```sh
make record-service-seed
make record-service-run
```

Then open `http://127.0.0.1:8090/`.

Default storage paths:

- `INCIDENT_RECORDS_PATH=.incident-state/incidents`
- `POSTMORTEM_REPORTS_PATH=.incident-state/reports`

Core APIs:

- `POST /incidents`: create an incident record.
- `GET /incidents?status=active|closed|all`: list incidents.
- `GET /incidents/{incident_id}`: read a record.
- `PATCH /incidents/{incident_id}`: update metadata, summary, or current status.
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
- `GET /reports/{report_path}`: fetch a generated post-incident report.

Local UI:

- Lists active, closed, and all incidents.
- Shows incident detail, timeline, assignments, decisions, actions, approvals,
  evidence, communications, and linked reports.
- Highlights pending approvals and can append approve/reject decisions.
- Can create manual incidents.
- Can close or reopen incidents.
- Uses seeded Markdown records from `make record-service-seed` for local demos.

Storage design:

- `MarkdownRecordStore` owns all file IO.
- API handlers do not manipulate Markdown directly.
- Writes use per-record in-process locks and atomic temp-file replacement.
- `UpdateHook.after_write()` is called after durable writes so git sync can be
  added later without changing API handlers.

The locking model is sufficient for the local demo service running as a single
process. A future multi-replica deployment should add a distributed lock or move
record writes behind a single writer.
