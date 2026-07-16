# Incident Management Web UI

Story 12 implements an independent React operator UI. It is intentionally
separate from the incident record service: Vite serves the browser app and
proxies `/api/*` requests to the record service during local development.

Run locally:

```sh
make record-service-seed
make record-ui-install
make record-service-run
make record-ui-run
```

Run `record-service-run` and `record-ui-run` in separate terminals because both
targets start long-running services.

Open `http://127.0.0.1:8091/`.

Environment:

- `RECORD_SERVICE_BASE_URL`: upstream record service URL, defaults to
  `http://127.0.0.1:8090`.

Technology:

- React
- Tailwind CSS
- shadcn-style primitives built locally with Tailwind utility classes

Current UI scope:

- Lists active, closed, and all incidents.
- Shows incident detail, timeline, assignments, decisions, actions, approvals,
  evidence, communications, and linked reports.
- Highlights pending approvals and can append approve/reject decisions.
- Can create manual incidents.
- Can close or reopen incidents.
- Uses seeded Markdown records from `make record-service-seed` for local demos.
