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
  Implemented by `agents.record_service.app`.
- Agents can append updates without directly writing files. Implemented through
  append-only endpoints for timeline, decisions, actions, approvals, evidence,
  status updates, and communications.
- Concurrent append requests do not corrupt the Markdown record. Covered by
  `tests/test_incident_record_service.py`.
- The service exposes enough APIs for the agent orchestrator and web UI to
  consume. Documented in `agents/record_service/README.md`.
- API behavior is covered by focused tests. Run with `make test`.

Implemented files:

- `agents/record_service/app.py`: FastAPI application and HTTP endpoints.
- `agents/record_service/models.py`: request and response models.
- `agents/record_service/storage.py`: Markdown storage adapter, atomic writes,
  per-record locks, and update hook.
- `agents/record_service/README.md`: API and storage design notes.
- `tests/test_incident_record_service.py`: focused service tests.
- `Makefile`: `test` and `record-service-run` targets.

Validation:

```sh
make test
make incident-record-format-validate
make agent-config-validate
```

Implementation notes:

- Use Python FastAPI.
- Keep the storage adapter isolated so git sync and future storage backends can
  be added without changing API handlers.
- Treat git commit and push as eventual sync, not as the source of truth for
  request completion.
- Keep records compatible with Story 9's Markdown format validator.
- Keep the current locking model scoped to a single service process; add a
  distributed lock or single-writer deployment pattern before running multiple
  replicas.

Out of scope:

- Full user authentication.
- Production-grade audit storage.
- External git repository setup.
