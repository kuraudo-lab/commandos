# Story 10: Build incident record management service

Goal:

Build the backend service that owns incident record persistence and exposes APIs
for agents and the web UI.

Scope:

- Implement a Python FastAPI service.
- Store incident records as Markdown files in a dedicated folder mounted to a
  PVC.
- Provide record-level CRUD APIs.
- Provide append-only APIs for timeline updates, decisions, actions,
  approvals, evidence, and status updates.
- Handle concurrent updates safely.
- Provide APIs to list active incidents, retrieve closed incidents, and fetch
  post-incident reports.
- Provide an update hook that can eventually sync changes to an external git
  repository.

Acceptance criteria:

- The service can create, read, update, list, and close incident records.
- Agents can append updates without directly writing files.
- Concurrent append requests do not corrupt the Markdown record.
- The service exposes enough APIs for the agent orchestrator and web UI to
  consume.
- API behavior is covered by focused tests.

Implementation notes:

- Use Python FastAPI.
- Keep the storage adapter isolated so git sync and future storage backends can
  be added without changing API handlers.
- Treat git commit and push as eventual sync, not as the source of truth for
  request completion.

Out of scope:

- Full user authentication.
- Production-grade audit storage.
- External git repository setup.
