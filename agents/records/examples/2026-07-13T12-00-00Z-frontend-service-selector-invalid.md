---
schema_version: 1
id: 2026-07-13T12-00-00Z-frontend-service-selector-invalid
title: 2026-07-13T12:00:00Z-frontend-service-selector-invalid
incident_type_id: frontend-service-selector-invalid
severity: sev2
status: closed
created_at: "2026-07-13T12:00:05Z"
first_signal_at: "2026-07-13T12:00:00Z"
closed_at: "2026-07-13T12:18:00Z"
affected_service: frontend-proxy
environment: local
ownership:
  team: demo-platform
  namespace: otel-demo
roles:
  commander: incident_commander
  investigation: operations_lead
  operations: operations_lead
  communications: communications_lead
signals:
  - source: prometheus
    name: FrontendProxyNoEndpoints
    observed_at: "2026-07-13T12:00:00Z"
    url: http://localhost:3000/alerting/list
resources:
  - api_version: v1
    kind: Service
    namespace: otel-demo
    name: frontend-proxy
  - api_version: v1
    kind: Endpoints
    namespace: otel-demo
    name: frontend-proxy
post_incident_report: reports/2026-07-13T12-00-00Z-frontend-service-selector-invalid.md
generated_runbook: null
---

# 2026-07-13T12:00:00Z-frontend-service-selector-invalid

## Summary

The `frontend-proxy` Service had no endpoints after its selector was changed to
an invalid value. The incident was detected by the `FrontendProxyNoEndpoints`
signal, investigated with Kubernetes endpoint data, recovered after human
approval, monitored until endpoints and user traffic were healthy, and then
closed.

## Current Status

Closed. The `frontend-proxy` Service has endpoints again and demo frontend
traffic is healthy.

## Timeline

- 2026-07-13T12:00:05Z | incident_commander | detected | Incident record created from `FrontendProxyNoEndpoints`.
- 2026-07-13T12:00:30Z | human_operator | triggered | Approved the alert as a real incident and triggered the response workflow.
- 2026-07-13T12:01:00Z | operations_lead | triaging | Confirmed `frontend-proxy` had zero endpoints in namespace `otel-demo`.
- 2026-07-13T12:02:30Z | operations_lead | triaging | Compared Service selector with frontend deployment labels and identified selector drift.
- 2026-07-13T12:03:00Z | incident_commander | awaiting_approval | Requested human approval for `frontend-selector-remediation-plan`.
- 2026-07-13T12:04:00Z | human_operator | mitigating | Approved the recovery action for the demo environment.
- 2026-07-13T12:05:00Z | operations_lead | mitigating | Applied the approved remediation and restored the Service selector.
- 2026-07-13T12:07:00Z | operations_lead | monitoring | Verified endpoints were present and Grafana showed frontend request recovery.
- 2026-07-13T12:12:00Z | communications_lead | monitoring | Posted public status update that frontend access had recovered and monitoring continued.
- 2026-07-13T12:17:00Z | incident_commander | resolved | Marked the incident resolved after the post-clear monitoring window stayed healthy.
- 2026-07-13T12:18:00Z | incident_commander | closed | Closed the incident after sustained healthy checks and linked the post-incident report.

## Decisions

| Time | Role | Decision | Rationale | Outcome |
| --- | --- | --- | --- | --- |
| 2026-07-13T12:03:00Z | incident_commander | Request approval for `frontend-selector-remediation-plan` | Investigation showed selector drift and the proposed remediation requires approval. | Approval requested |
| 2026-07-13T12:17:00Z | incident_commander | Resolve the incident | Endpoints, frontend traffic, and status updates stayed healthy during monitoring. | Resolved |
| 2026-07-13T12:18:00Z | incident_commander | Close the incident | Endpoints and frontend checks stayed healthy during monitoring. | Closed |

## Actions

| Time | Role | Action | Command | Result |
| --- | --- | --- | --- | --- |
| 2026-07-13T12:01:00Z | operations_lead | Check endpoints | `kubectl get endpoints frontend-proxy -n otel-demo` | No endpoint addresses |
| 2026-07-13T12:02:00Z | operations_lead | Inspect Service selector | `kubectl get service frontend-proxy -n otel-demo -o yaml` | Selector did not match frontend pods |
| 2026-07-13T12:05:00Z | operations_lead | Recover Service selector |  | Proposed remediation completed |
| 2026-07-13T12:07:00Z | operations_lead | Verify endpoints | `kubectl get endpoints frontend-proxy -n otel-demo` | Endpoint addresses present |

## Approvals

| Requested At | Requested By | Action | Approver | Decision At | Decision | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-07-13T12:03:00Z | incident_commander | frontend-selector-remediation-plan | human_operator | 2026-07-13T12:04:00Z | approved | Approved for local demo remediation. |

## Evidence

| Time | Role | Type | Reference | Summary |
| --- | --- | --- | --- | --- |
| 2026-07-13T12:01:00Z | operations_lead | kubernetes | `kubectl get endpoints frontend-proxy -n otel-demo` | `subsets` was empty. |
| 2026-07-13T12:02:30Z | operations_lead | kubernetes | `kubectl get service frontend-proxy -n otel-demo -o yaml` | Selector did not match frontend deployment labels. |
| 2026-07-13T12:07:00Z | operations_lead | kubernetes | `kubectl get endpoints frontend-proxy -n otel-demo` | Endpoint addresses were restored. |
| 2026-07-13T12:08:00Z | operations_lead | grafana | http://localhost:3000/d/opentelemetry-demo | Frontend request traffic returned to expected levels. |

## Communications

| Time | Role | Audience | Message |
| --- | --- | --- | --- |
| 2026-07-13T12:04:30Z | communications_lead | internal | Recovery has been approved and the operations lead is restoring the frontend Service selector. |
| 2026-07-13T12:12:00Z | communications_lead | internal | Frontend traffic has recovered. The team is monitoring before closure. |
| 2026-07-13T12:18:00Z | communications_lead | internal | Incident closed after sustained healthy checks. |

## Post-Incident Report

- Report: `reports/2026-07-13T12-00-00Z-frontend-service-selector-invalid.md`
