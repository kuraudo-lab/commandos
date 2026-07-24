# BUG-001: Incident status updates allowed invalid lifecycle jumps

Status: Fixed

## Summary

The incident record service accepted arbitrary status values through `PATCH /incidents/{id}` and `/incidents/{id}/status-updates`. This allowed records to skip required lifecycle phases or move backward after investigation had started.

## Impact

- A detected incident could be moved directly to `monitoring` without approval, investigation, or remediation evidence.
- An active incident could be moved backward to `detected`, hiding the actual current response phase.
- Downstream report and runbook generation could evaluate records whose status history did not match the incident timeline.

## Reproduction

1. Create an incident.
2. Patch it with `status=monitoring`.
3. Observe the service returning success and persisting the new status.

## Fix

The storage layer now validates status transitions before mutating metadata. API handlers return HTTP 409 for invalid transitions so callers can surface the lifecycle error without partially writing the record.

## Verification

- `tests/test_incident_record_service.py::test_invalid_status_transitions_are_rejected`
- `tests/test_incident_record_service.py::test_multiple_active_incidents_progress_independently_under_concurrent_writes`

