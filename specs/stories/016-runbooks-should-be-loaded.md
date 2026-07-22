# Story 16: Runbooks should be loaded

Status: Done

Goal:

When an incident is triggered, the system should load approved runbooks
associated with the incident's impacted services and make them available for
operators to follow and for agents to use as advisory context.

Scope:

- Associate approved runbooks with triggered incidents based on impacted
  services and incident metadata.
- Load matching runbooks into the orchestrator context during triage and
  investigation.
- Make loaded runbooks visible in incident records and the internal operator UI.
- Keep runbook guidance advisory: agents may cite or adapt runbook steps, but
  recovery execution must still use the existing approval and safe recovery
  boundaries.

Acceptance criteria:

- Only `approved` runbooks are eligible for retrieval. `candidate`,
  `changes_requested`, pending refreshes, missing files, and malformed runbook
  metadata are ignored for agent context.
- Runbook association starts from the incident's `affected_service` and
  `incident_type_id`. Exact `incident_type_id` matches rank above service-only
  matches, but service-only matches are still returned when no exact incident
  type match exists.
- The record service exposes an agent-facing retrieval API that returns matching
  approved runbooks for an incident. Prefer
  `GET /incidents/{incident_id}/runbooks/context` so matching logic stays close
  to incident records and generated runbook metadata.
- The retrieval response is structured and deterministic. At minimum, each item
  includes `runbook_path`, `source_incident_id`, `title`, `affected_service`,
  `incident_type_id`, `review_state`, `approved_at`, `generated_at`,
  `relevance_reason`, and Markdown content.
- The response is bounded. Return the best ranked runbooks first and cap the
  default result set to a small number, such as three, to avoid flooding agent
  prompts.
- If no approved runbook matches the incident, the orchestrator continues the
  normal investigation flow and records that no approved runbook context was
  available.
- If the record service is unavailable or runbook retrieval fails, the
  orchestrator logs the failure, records a timeline or evidence note on the
  incident, and continues without runbook context instead of blocking triage.
- The Operations Lead investigation prompt includes a `runbook_context` section
  when approved runbooks are available. The prompt contract states that runbook
  steps are advisory, may be stale, and must not be executed directly.
- The Incident Commander review step can see whether the Operations Lead used
  runbook guidance when proposing a remediation plan.
- Any remediation command or script derived from a runbook is still recorded as
  a proposal and goes through the same commander and human approval path as
  other remediation proposals.
- The incident record gets durable evidence or timeline entries for loaded
  runbooks, including the runbook path, source incident id, relevance reason,
  and whether the runbook was used by the Operations Lead.
- The web UI incident detail view shows a compact `Loaded runbooks` section for
  the active incident, linking to each approved runbook detail page.
- Runbook context is loaded idempotently. Re-running the orchestrator should not
  append duplicate loaded-runbook entries to the same incident record.
- Tests cover approved-only filtering, exact incident type ranking, service-only
  fallback, no-match behavior, record-service failure fallback, prompt payload
  inclusion, duplicate suppression, UI rendering, and the approval gate for
  runbook-derived recovery proposals.
- `make validate` continues to pass after adding any new API models, record
  metadata, or UI behavior.

Decisions:

- Do not add static runbook references to `incident_types` in YAML. Story 8
  intentionally keeps incident definitions free of fixed runbook bindings; this
  story should retrieve approved KB entries from incident record metadata
  instead.
- Matching is advisory retrieval, not a guarantee that the runbook is correct
  for the current incident. Agents must cite the matched runbook and still
  validate symptoms against live evidence.
- Approved generated runbooks are the initial knowledge source. Hand-authored
  runbooks can be added later if they use the same review state and metadata
  contract.
- Keep the record service as the source of truth for runbook metadata and
  Markdown content. The orchestrator should call the service instead of reading
  `storage.generated_runbooks_path` directly.
- Keep retrieval deterministic for tests. Do not require a vector database or
  LLM ranking in this story.

Implementation notes:

- Extend the runbook summary metadata if needed so matching does not require
  ad-hoc Markdown scraping. The stable matching fields should come from source
  incident metadata and the `generated_runbook` front matter.
- Add a small retrieval model in `agents/record_service/models.py` rather than
  reusing review-oriented `RunbookResponse`; agent context needs ranked matches,
  not comment or pending-diff state.
- Implement matching in `MarkdownRecordStore` by scanning records that contain
  `generated_runbook.review_state=approved`, then reading the stable runbook
  Markdown by path.
- Rank matches deterministically:
  - exact `incident_type_id` and `affected_service`
  - exact `affected_service`
  - newest approved or generated timestamp
- Extend `RecordClient` and `HttpRecordServiceClient` with a method such as
  `get_runbook_context(incident_id)`.
- Load runbook context in the investigation workflow before building the
  Operations Lead prompt. Keep the existing resource snapshots and incident
  record content in the prompt.
- Add an idempotency marker such as `runbook-context-loaded` to evidence or
  timeline entries so repeated orchestrator passes do not duplicate record
  writes.
- Keep runbook Markdown as quoted/contextual knowledge in the prompt. Do not
  parse and submit runbook command blocks as executable commands.
- If context size becomes a problem, truncate by ranked runbook count first,
  then by section length, while preserving title, source incident, preconditions,
  diagnosis, recovery, verification, and warnings.

Expected implementation files:

- `agents/record_service/app.py`: incident-scoped approved runbook context API.
- `agents/record_service/models.py`: runbook context item and response models.
- `agents/record_service/storage.py`: approved-runbook matching, ranking,
  bounded response construction, and malformed metadata handling.
- `agents/record_service/README.md`: retrieval API contract.
- `agents/orchestrator/records.py`: record client protocol and HTTP method for
  runbook context retrieval.
- `agents/orchestrator/investigation.py`: load context, record matched runbooks,
  include context in the Operations Lead prompt, and preserve approval gates.
- `agents/web_ui/src/main.tsx`: active incident loaded-runbook section.
- `tests/test_incident_record_service.py`: retrieval API coverage.
- `tests/test_orchestrator_investigation.py`: prompt payload and fallback
  coverage.
- `agents/web_ui/test/*.test.mjs`: UI state or rendering coverage if the new
  section requires shared helpers.

Implemented files:

- `agents/record_service/app.py`: incident-scoped approved runbook context API
  at `GET /incidents/{incident_id}/runbooks/context`.
- `agents/record_service/models.py`: runbook context item and response models.
- `agents/record_service/storage.py`: approved-runbook filtering, exact
  incident-type ranking, service fallback matching, bounded results, and
  malformed metadata skipping.
- `agents/record_service/README.md`: runbook context API and storage contract
  documentation.
- `agents/orchestrator/records.py`: record client protocol and HTTP method for
  runbook context retrieval.
- `agents/orchestrator/investigation.py`: approved runbook context loading,
  advisory prompt contract, no-match/error evidence notes, idempotent loaded
  runbook markers, and preserved approval-gated remediation proposal flow.
- `agents/web_ui/src/main.tsx`: compact `Loaded runbooks` section in the
  internal incident activity view.
- `agents/web_ui/src/runbookEvidence.ts`: stable loaded-runbook evidence
  metadata parser used by the activity view.
- `tests/test_incident_record_service.py`: runbook context API coverage for
  approved-only filtering, pending refresh exclusion, exact matching, and
  service fallback.
- `tests/test_orchestrator_investigation.py`: prompt payload, duplicate
  suppression, approval-gate preservation, no-match behavior, and
  record-service failure fallback coverage.
- `agents/web_ui/test/runbookEvidence.test.mjs`: loaded-runbook UI evidence
  parsing coverage.

Validation:

```sh
uv run pytest
uv run python scripts/validate-agent-config.py
uv run python scripts/validate-incident-records.py
cd agents/web_ui && node node_modules/vite/bin/vite.js build
```

Verified locally:

```sh
uv run pytest
uv run python scripts/validate-agent-config.py
uv run python scripts/validate-incident-records.py
cd agents/web_ui && node --test test/*.test.mjs
cd agents/web_ui && node node_modules/vite/bin/vite.js build
```

Completion notes:

- Runbook context retrieval is deterministic and does not require embeddings,
  vector storage, or LLM ranking.
- The orchestrator records no-match and failure states as runbook evidence while
  continuing the investigation workflow.
- Loaded runbook evidence uses `runbook-context-loaded:{runbook_path}` markers
  so repeated orchestrator passes do not append duplicate loaded-runbook rows.
- Loaded runbook evidence includes stable JSON metadata for the UI instead of
  relying only on free-form sentence parsing.
- Approved runbooks with pending refreshes are excluded from retrieval until the
  pending update is reviewed.
- Service-only matches are returned only when there are no exact incident type
  matches.
- Runbook context enters the Operations Lead prompt under `runbook_context`
  with an explicit advisory-only usage contract.
- Operations proposals record whether advisory runbook context was used while
  preserving the existing commander and human approval gate.
- The UI surfaces loaded runbooks from incident evidence and links to the
  approved runbook detail route.

Out of scope:

- Generating, reviewing, approving, refreshing, or commenting on runbooks. Story
  15 owns that workflow.
- Automatic execution of runbook commands.
- LLM-based semantic retrieval, embeddings, or vector storage.
- Static YAML mappings from incident types to runbook files.
- Hand-authored runbook authoring UI.
