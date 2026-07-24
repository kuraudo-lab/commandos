# BUG-002: Generated post-mortem reports did not link back to the source incident

Status: Fixed

## Summary

Generated post-mortem reports included the source incident ID as inline text, but did not include a navigable link to the incident record.

## Impact

- Reviewers opening a report from the report index could not navigate directly back to the incident evidence and timeline.
- The report-to-record relationship was only present in the incident record metadata, not in the generated report content itself.

## Reproduction

1. Resolve or close an incident.
2. Generate a post-mortem report.
3. Inspect the report markdown and observe that it lacks a source incident link.

## Fix

The post-mortem incident summary now includes a Markdown link to `/incidents/{incident_id}`.

## Verification

- `tests/test_incident_record_service.py::test_generate_postmortem_writes_report_and_links_record`

