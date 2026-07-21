# Incident Management Web UI

Story 12 implements an independent React operator UI. It is intentionally
separate from the incident record service: Vite serves the browser app and
proxies `/api/*` requests to the record service during local development.

Run locally:

```sh
make up local
make serve local
```

Run `make serve local` in its own terminal because it starts long-running
services.

Open `http://127.0.0.1:8091/`.

Environment:

- `RECORD_SERVICE_BASE_URL`: upstream record service URL, defaults to
  `http://127.0.0.1:8090`.

Technology:

- React
- Tailwind CSS
- shadcn-style primitives built locally with Tailwind utility classes

Current UI scope:

- Provides top-level portal routes for incidents, post-mortem reports, and
  runbooks.
- Lists incidents, generated reports, and generated runbooks by source incident
  time.
- Shows incident detail, timeline, assignments, decisions, actions, approvals,
  evidence, communications, and linked reports.
- Highlights pending approvals and can append approve/reject decisions.
- Can create manual incidents.
- Can close or reopen incidents.
- Uses existing Markdown incident records. Run `make seed local` only when you
  explicitly want to add demo records.
