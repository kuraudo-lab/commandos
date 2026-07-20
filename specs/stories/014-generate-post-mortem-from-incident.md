# Story 14: Generate Post-Mortem from Incident

Goal:

After an incident is resolved, the human operator should be able to generate a
post-mortem report from the incident's recorded data.

Scope:

- Generate a deterministic Markdown post-mortem report from a resolved or
  closed incident record.
- Store generated reports under `storage.postmortem_reports_path`.
- Link the generated report from the incident record metadata and
  `Post-Incident Report` section.
- Let the web UI generate, view, and download the report from the incident
  internal detail page.

Acceptance criteria:

- The record service provides APIs to support post-mortem generation from an
  incident. Implemented with `POST /incidents/{incident_id}/postmortem`.
- The post-mortem report includes the incident's timeline, root cause analysis,
  and any relevant metrics, logs, and traces. Implemented by rendering timeline,
  decisions, actions, approvals, evidence, communications, metrics, logs, and
  traces sections from the incident record.
  - There is a gap, that for now the operations lead agent does not collect logs
    during the incident, so the post-mortem report will not include logs. This is
    a known limitation and will be addressed in a future story. Implemented by
    rendering the logs section with the known limitation when no log evidence is
    recorded.
- There should be a button on the web UI to generate the post-mortem report from
  the incident's details page. Implemented in the internal detail view for
  resolved and closed incidents that do not yet have a report.
- The post-mortem report should be stored to `postmortem_reports_path` in
  `common.yaml`. Implemented through the record service storage adapter's
  configured `reports_dir`.
- The post-mortem report should be downloadable in a standard format, for
  example PDF or Markdown. Implemented as Markdown download through
  `GET /reports/{report_path}` and the UI `Download Markdown` action.

Implemented files:

- `agents/record_service/app.py`: post-mortem generation API and report fetch
  endpoint.
- `agents/record_service/models.py`: post-mortem response model.
- `agents/record_service/storage.py`: deterministic Markdown report generator,
  report storage, and incident record linkage.
- `agents/record_service/README.md`: API contract documentation.
- `agents/web_ui/src/main.tsx`: internal incident detail controls, conditional
  post-mortem tab, rendered Markdown report view, and download action.
- `tests/test_incident_record_service.py`: post-mortem API coverage.
- `agents/records/examples/2026-07-13T12-00-00Z-frontend-service-selector-invalid.md`:
  complete example lifecycle required by validation.

Validation:

```sh
uv run pytest
uv run python scripts/validate-agent-config.py
uv run python scripts/validate-incident-records.py
cd agents/web_ui && node node_modules/vite/bin/vite.js build
```

Implementation notes:

- Report generation is deterministic and does not call an LLM. It summarizes the
  existing incident record so tests and local demos do not require model
  credentials.
- The report path is stable:
  `<incident_id>-postmortem.md`. Regenerating refreshes the same report and keeps
  the incident metadata link stable.
- Generation is only allowed for `resolved` or `closed` incidents. Other states
  return `409`.
- The UI hides the post-mortem tab until a report exists. Resolved or closed
  incidents without a report expose `Generate report` in the incident header.
- Existing Markdown reports are rendered in the UI as structured content, not as
  raw Markdown text.

Out of scope:

- PDF rendering.
- LLM-authored root cause analysis.
- Automatic log collection during incident response.
