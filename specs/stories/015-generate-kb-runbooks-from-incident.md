# Story 15: Generate KB Runbooks from Incident

Goal:

After an incident is resolved, the human operator should be able to generate a
knowledge-base runbook from the incident's recorded data so future incidents can
reuse the verified diagnosis and recovery knowledge.

Scope:

- Generate an LLM-assisted Markdown runbook from a resolved or closed incident
  record, with deterministic rendering, stable structure, and reviewable
  commands.
- Store generated runbooks under `storage.generated_runbooks_path`.
- Link the generated runbook from the incident record metadata and
  post-incident sections.
- Link back from the runbook to the source incident record.
- Let the web UI generate, review, comment on, approve, refresh, view, and
  download the runbook from the incident internal detail page and the top-level
  runbook portal.
- Treat generated runbooks as candidate KB entries until a human explicitly
  approves them.
- Generate diffs for refreshes so operators can review, comment on, and approve
  updates before they replace the currently approved runbook content.
- Keep the generated runbook structured enough for a later retrieval story to
  load approved runbooks as advisory context.

Acceptance criteria:

- The record service provides APIs to support runbook generation from an
  incident. Implement with `POST /incidents/{incident_id}/runbook`.
- The record service exposes generated runbooks for UI listing, rendering, and
  download. Use `GET /runbooks` for the top-level portal list and
  `GET /runbooks/{runbook_path}` to keep runbook files separate from
  post-mortem reports.
- Runbook generation is only allowed for `resolved` or `closed` incidents.
  Other incident states return `409` with a useful message.
- Clicking `Generate runbook` in the incident detail page creates a candidate
  runbook when none exists.
- Clicking `Refresh runbook` when a runbook already exists creates a pending
  diff against the current runbook instead of overwriting it immediately.
- The generated runbook path is a stable KB path that does not include the
  source incident timestamp. Use `<incident_type_id>-runbook.md` when an
  incident type is present, falling back to `<affected_service>-runbook.md`.
- A runbook has an explicit review state, at minimum `candidate`, `approved`,
  and `changes_requested`.
- A runbook is not available for future retrieval until it is approved by a
  human operator. Story 16 owns loading approved runbooks into the orchestrator.
- The UI supports inline comments on runbook content during review, opened from
  the specific rendered line being reviewed.
- The UI supports approving a candidate runbook or refreshed diff. Approval
  promotes the reviewed Markdown to the stable runbook path.
- The UI supports requesting changes on a candidate runbook or refreshed diff
  without changing the current approved runbook.
- The generated runbook uses LLM-assisted synthesis to generalize the incident
  record into reusable operator guidance.
- The generated runbook must still render deterministic, structured Markdown
  from the model output: section order, headings, command blocks, source links,
  and metadata are controlled by the service.
- Generated recovery steps include executable command examples when the incident
  record contains approved command evidence or enough structured remediation
  detail to derive them.
- Executable commands are advisory hints for future recovery workflow
  generation. They must be visibly marked as requiring normal approval gates
  before execution.
- Generated Markdown includes these sections:
  - Overview: source incident, affected service, severity, owner, and final
    status.
  - Detection signals: alert names, manual trigger details, metrics, logs,
    traces, and Kubernetes resources that helped identify the incident.
  - Preconditions: environment assumptions and resources that must exist before
    the runbook can be applied.
  - Diagnosis steps: ordered read-only checks derived from incident evidence and
    investigation timeline.
  - Recovery steps: ordered remediation actions that were approved and verified
    during the incident, including executable command examples where available.
  - Verification steps: checks proving service recovery, including metrics,
    endpoint checks, and operator observations.
  - Rollback or escalation: what to do if the recovery steps fail or the
    observed symptoms differ from the source incident.
  - Source incident: stable link back to the incident record and generation
    timestamp.
- The incident record is updated after generation with runbook metadata. At
  minimum, store the generated runbook path, generation timestamp, and review
  state in front matter or another machine-readable location consistent with the
  existing incident record format.
- The incident record's post-incident content links to the generated runbook in
  human-readable Markdown and shows whether the linked runbook is candidate,
  approved, or has pending changes.
- The runbook links back to the source incident record and clearly marks itself
  as generated from incident evidence, not hand-curated production knowledge,
  until it is approved.
- The UI displays a runbook tab or section only after a runbook exists. Resolved
  or closed incidents expose `Generate runbook`; incidents with an existing
  runbook expose `Refresh runbook`, `Review changes`, `Approve`, `Request
  changes`, `View runbook`, and `Download Markdown` as appropriate for the
  runbook review state.
- The web portal provides a top-level `/runbooks` entry that lists generated
  runbooks by source incident time and opens `/runbooks/{runbook_path}` for
  reviewable runbook detail pages.
- Runbook source incident links use stable web UI routes such as
  `/incidents/{incident_id}` instead of dead text-only references.
- Existing Markdown runbooks are rendered in the UI as structured content, not
  as raw Markdown text.
- Tests cover generation success, stable refresh behavior, incident-state
  gating, record linkage, generated Markdown content, review-state transitions,
  inline comment persistence, diff generation, approval promotion, command
  rendering, and runbook download.
- `make validate` continues to pass after adding any new incident record
  metadata fields.

Decisions:

- Generated runbooks are candidate KB entries until a human reviews and approves
  them.
- The runbook review page supports inline comments.
- LLM-assisted runbook synthesis is in scope for this story.
- The service must constrain LLM output into deterministic runbook sections,
  stable metadata, and reviewable command/script blocks.
- Refreshing a runbook creates a diff for review, comments, and approval instead
  of overwriting approved content directly.
- Generated runbooks include executable commands when supported by incident
  evidence, but commands remain advisory and must not bypass orchestrator
  approval gates.

Implementation notes:

- Follow the Story 14 post-mortem generation pattern: keep file IO inside
  `MarkdownRecordStore`, keep API handlers thin, and use configured storage
  paths from `agents/config/common.yaml` and environment overlays.
- Use the configured model provider for runbook synthesis, but keep tests
  deterministic with a fake or fixture-backed model adapter.
- Keep service-authored Markdown structure deterministic even when section
  content is synthesized by an LLM.
- Treat generated runbooks as advisory knowledge. They must not be executed
  automatically by the orchestrator.
- Prefer stable approved file paths and explicit pending-review artifacts so
  links from incident records remain valid while refreshes are reviewed.
- If the incident does not contain enough evidence for a section, render the
  section with an explicit limitation instead of omitting it.
- Keep generated runbooks environment-aware but not environment-locked: include
  namespaces, services, and resource names from evidence, while noting that
  operators must verify them before applying the runbook elsewhere.

Expected implementation files:

- `agents/record_service/app.py`: runbook generation API and runbook fetch
  endpoint, plus review, comment, diff, and approval APIs.
- `agents/record_service/models.py`: runbook response, review-state, inline
  comment, and diff response models.
- `agents/record_service/storage.py`: deterministic Markdown runbook renderer,
  runbook storage, pending diff storage, review metadata, inline comments, and
  incident record linkage.
- `agents/record_service/runbook_generation.py`: model adapter and synthesis
  prompt boundary, if keeping model-specific logic out of storage is cleaner.
- `agents/record_service/README.md`: API and storage contract documentation.
- `agents/web_ui/src/main.tsx`: incident detail runbook controls, rendered
  Markdown review view, inline comments, diff review, approval controls, and
  download action.
- `tests/test_incident_record_service.py`: runbook API and storage coverage.
- `agents/records/README.md`: incident record metadata/linkage documentation if
  new record fields are added.
- `scripts/validate-incident-records.py`: validation updates if the new metadata
  fields need schema checks.

Implemented files:

- `agents/record_service/app.py`: runbook generation, fetch, comment, approve,
  request-changes, and list APIs.
- `agents/record_service/models.py`: runbook response, review request, comment,
  summary, list response, and review-state models.
- `agents/record_service/storage.py`: runbook Markdown rendering, stable
  runbook storage, pending refresh diffs, review metadata, sidecar comments,
  approval promotion, incident record linkage, and runbook summaries sorted by
  source incident time.
- `agents/record_service/README.md`: API and storage contract documentation.
- `agents/web_ui/src/main.tsx`: runbook tab, top-level runbook portal,
  generate/refresh controls, line-level comment popovers, diff review, approval
  controls, structured Markdown rendering, and download action.
- `agents/web_ui/src/markdown.ts`: deterministic Markdown block parsing for
  headings, paragraphs, tables, unordered lists, and ordered lists.
- `agents/web_ui/src/reportState.ts`: loaded report state retention helper used
  by the shared Markdown rendering flow.
- `agents/web_ui/src/routes.ts`: REST-style web portal routes for incidents,
  reports, and runbooks.
- `agents/web_ui/test/markdown.test.mjs`: Markdown rendering behavior coverage.
- `agents/web_ui/test/reportState.test.mjs`: post-mortem refresh state coverage
  that protects shared report/runbook rendering behavior.
- `agents/web_ui/test/routes.test.mjs`: REST-style portal route coverage.
- `tests/test_incident_record_service.py`: runbook API, storage, review state,
  comment, diff, approval, command rendering, listing, and download coverage.
- `agents/records/README.md`: `generated_runbook` front matter documentation.
- `agents/records/examples/2026-07-13T12-00-00Z-frontend-service-selector-invalid.md`:
  example record updated with `generated_runbook`.
- `scripts/validate-incident-records.py`: required front matter validation for
  `generated_runbook`.

Validation:

```sh
uv run pytest
uv run python scripts/validate-agent-config.py
uv run python scripts/validate-incident-records.py
cd agents/web_ui && node node_modules/vite/bin/vite.js build
```

Verified locally with the repository `.venv` and bundled Node:

```sh
.venv/bin/python -m pytest tests/test_incident_record_service.py
.venv/bin/python -m pytest
.venv/bin/python scripts/validate-agent-config.py
.venv/bin/python scripts/validate-incident-records.py
/Users/akimotoakira/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --test test/*.test.mjs
/Users/akimotoakira/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node node_modules/vite/bin/vite.js build
```

Completion notes:

- The generator boundary is explicit through `RunbookGenerator`; current local
  behavior is deterministic and fixture-friendly, so tests and demos do not
  require live model credentials.
- Generated runbooks are written as candidate KB entries until approved.
- Refreshing an approved runbook writes pending Markdown and returns a unified
  diff instead of overwriting approved content.
- Runbook comments are stored as sidecar YAML files under
  `storage.generated_runbooks_path`.
- Approval promotes candidate or pending Markdown to the stable KB path such as
  `<incident_type_id>-runbook.md`.
- Future incidents with the same affected service and incident type refresh the
  existing approved KB runbook by creating a pending diff instead of generating
  a new timestamp-prefixed runbook.
- The web portal exposes runbooks as a top-level resource at `/runbooks` and
  `/runbooks/{runbook_path}` while preserving incident-scoped generation actions.
- Inline comments are created from per-line popovers in the rendered Markdown
  view and remain stored as sidecar review comments.
- Source incident references in generated runbooks link to REST-style web UI
  incident routes.

Out of scope:

- Loading generated runbooks into the orchestrator retrieval context. That is
  covered by Story 16.
- PDF rendering.
- Automatic execution of generated recovery steps.
