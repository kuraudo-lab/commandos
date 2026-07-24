# Systematic Incident Validation - 2026-07-24

## Scope

- Incident status transitions.
- Multiple active incidents handled at the same time.
- Post-mortem generation with content and source links evaluated.
- Runbook generation with content, source links, and recorded executable steps evaluated.

## Results

| Area | Result | Evidence |
| --- | --- | --- |
| Status transitions | Fixed invalid lifecycle jumps and backward moves. | `test_invalid_status_transitions_are_rejected` |
| Multiple active incidents | Passed after validating two active incidents can advance concurrently without cross-record contamination. | `test_multiple_active_incidents_progress_independently_under_concurrent_writes` |
| Post-mortem generation | Fixed missing source incident link; existing content checks cover RCA, evidence, actions, and stored report retrieval. | `test_generate_postmortem_writes_report_and_links_record` |
| Runbook generation | Passed existing eval checks for source links, advisory approval language, approved command filtering, refresh diffs, and downloadable markdown. | `test_generate_runbook_reviews_comments_refresh_diff_and_download` |

## Bugs Filed

- BUG-001: Incident status updates allowed invalid lifecycle jumps.
- BUG-002: Generated post-mortem reports did not link back to the source incident.

