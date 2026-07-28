# Story 12: Build incident management web UI

Status: Done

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
  Implemented with `make up local`, `make serve local`, and the local operator
  workflow.

Implemented files:

- `agents/web_ui`: independent Vite React/Tailwind operator UI.
- `agents/web_ui/README.md`: local UI workflow.
- `scripts/seed-incident-records.py`: local mock incident and report seeding.
- `tests/test_incident_record_service.py`: UI route and seeded data coverage.

Validation:

```sh
make test
make validate
make serve local
```

Implementation notes:

- Keep the UI operational and dense rather than marketing-oriented.
- Prefer tables, timelines, status badges, and approval panels.
- Make pending human actions obvious.
- The UI should be complete enough for the demo workflow, without requiring a
  polished production product surface.
- Keep the UI as an independent service. The record service should remain a
  backend API and persistence owner only.
- Kubernetes packaging is phase 2 work and no longer blocks this phase 1 UI
  story.

Out of scope:

- Customer-facing status page publishing.
- Chat or paging integrations.
- Full multi-user permission model.
- Kubernetes deployment packaging.

Completion notes:

- The operator UI supports incident lists, incident detail activity, agent
  assignments, timelines, decisions, evidence, actions, approvals,
  communications, post-mortem reports, runbook generation/review/approval, and
  loaded runbook context.
- The local UI is built during `make up local` and served with `make serve
  local` against the local record service.
- Phase 2 can package the same service for cluster-hosted deployment without
  changing this story's phase 1 demo surface.
