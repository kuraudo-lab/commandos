# Story 12: Build incident management web UI

Goal:

Build the human operator UI for inspecting incidents, agent activity, approvals,
and post-incident records.

Scope:

- Build a React UI using Tailwind and shadcn-style components.
- Show active incidents and their current states.
- Show agent assignments, current work, and recent actions.
- Show incident timelines, decisions, evidence, command output, status updates,
  and post-incident reports.
- Allow a human operator to approve or reject proposed actions.
- Allow a human operator to create a manual incident.
- Allow a human operator to request a post-incident report.
- Allow a human operator to close or reopen an incident.

Acceptance criteria:

- The UI lists active and closed incidents. Implemented at `/` in the
  independent web UI service.
- The UI shows a single incident detail view with timeline and agent activity.
  Implemented with timeline, assignment, decision, action, approval, evidence,
  communication, and report panels.
- The UI clearly displays pending approvals. Implemented with a dedicated
  pending approval panel.
- The UI can approve or reject a proposed recovery action. Implemented by
  appending approval and status-update records through the service API.
- The UI can display generated status updates and post-incident reports.
  Implemented through timeline/status panels and `GET /reports/{report_path}`.
- The UI can be used in the end-to-end demo without direct API calls.
  Partially implemented with `make record-service-seed`, `make record-service-run`,
  and `make record-ui-run`.

Implemented files:

- `agents/web_ui`: independent Vite React/Tailwind operator UI.
- `agents/web_ui/README.md`: local UI workflow.
- `scripts/seed-incident-records.py`: local mock incident and report seeding.
- `tests/test_incident_record_service.py`: UI route and seeded data coverage.

Validation:

```sh
make test
make record-service-seed
make record-ui-install
make record-ui-build
make record-service-run
make record-ui-run
make incident-record-format-validate
```

Implementation notes:

- Keep the UI operational and dense rather than marketing-oriented.
- Prefer tables, timelines, status badges, and approval panels.
- Make pending human actions obvious.
- The UI should be complete enough for the demo workflow, without requiring a
  polished production product surface.
- Keep the UI as an independent service. The record service should remain a
  backend API and persistence owner only.
- This story is still in progress until the UI service packaging and Kubernetes
  deployment path are completed.

Out of scope:

- Customer-facing status page publishing.
- Chat or paging integrations.
- Full multi-user permission model.
