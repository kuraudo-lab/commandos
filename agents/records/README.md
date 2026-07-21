# Incident Record Format

Incident records are durable Markdown files with YAML front matter. They are
the shared record between agents, the backend service, the web UI, and
post-incident reporting.

Records are human-readable first. Machine-readable fields live in front matter
and append-only sections use predictable table formats so Story 10 can update
records through a single record management service.

## Naming

Store records under the configured `storage.incident_records_path`.

Use this file name pattern:

```text
<first-signal-at-file-safe>-<incident-type-id>.md
```

`first-signal-at-file-safe` is the first signal timestamp with `:` replaced by
`-`. The record title keeps the original timestamp:

```markdown
# 2026-07-13T12:00:00Z-frontend-service-selector-invalid
```

## Front Matter

Required fields:

- `schema_version`: incident record schema version, currently `1`.
- `id`: stable incident id, same as the file name without `.md`.
- `title`: display title; must start with
  `<first_signal_at>-<incident_type_id>`.
- `incident_type_id`: configured incident type id.
- `severity`: current severity, such as `sev2`.
- `status`: current status.
- `created_at`: record creation timestamp.
- `first_signal_at`: timestamp of the first signal.
- `closed_at`: timestamp when closed, or `null`.
- `affected_service`: primary affected service.
- `environment`: environment name.
- `ownership`: `team` and `namespace`.
- `roles`: assigned role ids.
- `signals`: signal source, name, timestamp, and optional alert url.
- `resources`: affected resource refs.
- `post_incident_report`: linked report path or `null`.
- `generated_runbook`: linked generated runbook metadata or `null`.

`generated_runbook` uses this shape when a runbook exists:

```yaml
generated_runbook:
  path: 2026-07-13T12-00-00Z-frontend-service-selector-invalid-runbook.md
  generated_at: "2026-07-13T12:21:00Z"
  review_state: candidate
  approved_at: null
  pending_path: null
  pending_generated_at: null
```

Allowed review states are `candidate`, `approved`, and `changes_requested`.
Refreshes of approved runbooks keep `path` stable and store pending content in
`pending_path` until a human approves it.

Timestamps must be UTC ISO-8601 strings ending in `Z`.

## Sections

Each record must contain these top-level sections:

- `Summary`
- `Current Status`
- `Timeline`
- `Decisions`
- `Actions`
- `Approvals`
- `Evidence`
- `Communications`
- `Post-Incident Report`

## Timeline

Every timeline entry must start with timestamp and role:

```markdown
- 2026-07-13T12:00:00Z | incident_commander | detected | Incident record created from FrontendProxyNoEndpoints.
```

Fields:

- timestamp
- role
- status after the update
- update text

Use the canonical lifecycle states in code and examples:

- `detected`
- `triggered`
- `triaging`
- `awaiting_approval`
- `mitigating`
- `monitoring`
- `resolved`
- `closed`

## Decisions

Use one row per decision:

```markdown
| Time | Role | Decision | Rationale | Outcome |
| --- | --- | --- | --- | --- |
| 2026-07-13T12:03:00Z | incident_commander | Request recovery approval | Service has zero endpoints. | Approved |
```

## Actions

Use one row per operational action:

```markdown
| Time | Role | Action | Command | Result |
| --- | --- | --- | --- | --- |
| 2026-07-13T12:05:00Z | operations_lead | Recover service selector |  | Proposed remediation completed |
```

## Approvals

Use one row per approval request:

```markdown
| Requested At | Requested By | Action | Approver | Decision At | Decision | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-07-13T12:03:00Z | incident_commander | frontend-selector-remediation-plan | human_operator | 2026-07-13T12:04:00Z | approved | Demo remediation approval. |
```

## Evidence

Evidence links command output, dashboards, logs, metrics, traces, or Kubernetes
snapshots to the record:

```markdown
| Time | Role | Type | Reference | Summary |
| --- | --- | --- | --- | --- |
| 2026-07-13T12:01:00Z | operations_lead | kubernetes | `kubectl get endpoints frontend-proxy -n otel-demo` | No endpoints were present. |
```

## Communications

Communications are public-safe status page updates:

```markdown
| Time | Role | Audience | Message |
| --- | --- | --- | --- |
| 2026-07-13T12:06:00Z | communications_lead | internal | Frontend traffic is recovering; monitoring continues. |
```

## Post-Incident Report

Keep the section empty until a report or runbook exists. When generated, set
`post_incident_report` or `generated_runbook` in front matter and link it in
this section.

## Write Ownership

Agents should not write records directly. Story 10 owns record updates through
append-only APIs so concurrent agent activity does not corrupt Markdown files.
