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

- The incident record format is documented.
- A complete example incident record exists.
- The example manually walks through the lifecycle from `detected` to `closed`.
- Every timeline update starts with a timestamp and the role that made the
  update.
- Incident titles start with the first signal timestamp and incident type, for
  example `2024-06-01T12:00:00-frontend-outage`.
- The format can represent agent decisions, human approvals, command output,
  recovery evidence, and communications updates.

Implementation notes:

- Keep records human-readable first.
- Keep machine-readable metadata in a predictable front matter block.
- Avoid direct concurrent file writes from agents; later stories should update
  records through the record management service.

Out of scope:

- Backend API implementation.
- Git sync implementation.
