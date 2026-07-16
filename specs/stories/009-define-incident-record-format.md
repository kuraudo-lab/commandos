# Story 9: Define incident record format

Goal:

Define the durable incident record format used by agents, the backend service,
the UI, and post-incident reporting.

Scope:

- Define the Markdown incident record structure.
- Define required metadata fields.
- Define timeline entry format.
- Define decision, action, approval, evidence, and status update sections.
- Define post-incident report linkage.
- Define naming and storage conventions.

Acceptance criteria:

- The incident record format is documented. Implemented in
  `agents/records/README.md`.
- A complete example incident record exists. Implemented in
  `agents/records/examples/2026-07-13T12-00-00Z-frontend-service-selector-invalid.md`.
- The example manually walks through the lifecycle from `detected` to `closed`.
  Verified by `make incident-record-format-validate`.
- Every timeline update starts with a timestamp and the role that made the
  update. Verified by `scripts/validate-incident-records.py`.
- Incident titles start with the first signal timestamp and incident type, for
  example `2024-06-01T12:00:00Z-frontend-outage`. Verified by
  `scripts/validate-incident-records.py`.
- The format can represent agent decisions, human approvals, command output,
  recovery evidence, and communications updates. Covered by the documented
  sections and complete example.

Implemented files:

- `agents/records/README.md`: incident record format specification.
- `agents/records/examples/2026-07-13T12-00-00Z-frontend-service-selector-invalid.md`:
  complete example record.
- `scripts/validate-incident-records.py`: offline format validator.
- `Makefile`: `incident-record-format-validate` target.

Validation:

```sh
make incident-record-format-validate
```

Implementation notes:

- Keep records human-readable first.
- Keep machine-readable metadata in a predictable front matter block.
- Avoid direct concurrent file writes from agents; later stories should update
  records through the record management service.
- Keep the format append-friendly so the record service can add timeline,
  decision, action, approval, evidence, and communication rows without
  rewriting unrelated sections.
- Keep filenames storage-safe by replacing `:` in the first signal timestamp
  with `-`; keep the human-readable title in the Markdown heading.

Out of scope:

- Backend API implementation.
- Git sync implementation.
