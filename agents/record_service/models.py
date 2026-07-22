from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field


TIMESTAMP_PATTERN = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"
Timestamp = Annotated[str, Field(pattern=TIMESTAMP_PATTERN)]


class Ownership(BaseModel):
    team: str = Field(min_length=1)
    namespace: str = Field(min_length=1)


class Signal(BaseModel):
    source: str = Field(min_length=1)
    name: str = Field(min_length=1)
    observed_at: Timestamp
    url: str | None = None


class ResourceRef(BaseModel):
    api_version: str = Field(default="v1", min_length=1)
    kind: str = Field(min_length=1)
    namespace: str = Field(min_length=1)
    name: str = Field(min_length=1)


class CreateIncidentRequest(BaseModel):
    incident_type_id: str = Field(min_length=1)
    severity: str = Field(min_length=1)
    affected_service: str = Field(min_length=1)
    environment: str = Field(min_length=1)
    ownership: Ownership
    roles: dict[str, str]
    signals: list[Signal] = Field(min_length=1)
    resources: list[ResourceRef] = Field(min_length=1)
    summary: str = ""
    current_status: str = "Detected."


class UpdateIncidentRequest(BaseModel):
    severity: str | None = Field(default=None, min_length=1)
    status: str | None = Field(default=None, min_length=1)
    summary: str | None = None
    current_status: str | None = None


class CloseIncidentRequest(BaseModel):
    closed_at: Timestamp
    role: str = Field(default="incident_commander", min_length=1)
    message: str = "Closed the incident."
    post_incident_report: str | None = None


class ApproveIncidentRequest(BaseModel):
    approved_at: Timestamp
    approver: str = Field(default="human_operator", min_length=1)
    notes: str = "Approved incident response."


class TimelineAppendRequest(BaseModel):
    timestamp: Timestamp
    role: str = Field(min_length=1)
    status: str = Field(min_length=1)
    text: str = Field(min_length=1)


class StatusUpdateAppendRequest(BaseModel):
    timestamp: Timestamp
    role: str = Field(min_length=1)
    status: str = Field(min_length=1)
    message: str = Field(min_length=1)


class DecisionAppendRequest(BaseModel):
    time: Timestamp
    role: str = Field(min_length=1)
    decision: str = Field(min_length=1)
    rationale: str = ""
    outcome: str = ""


class ActionAppendRequest(BaseModel):
    time: Timestamp
    role: str = Field(min_length=1)
    action: str = Field(min_length=1)
    command: str = ""
    result: str = ""


class ApprovalAppendRequest(BaseModel):
    requested_at: Timestamp
    requested_by: str = Field(min_length=1)
    action: str = Field(min_length=1)
    approver: str = ""
    decision_at: Timestamp | None = None
    decision: str = ""
    notes: str = ""


class EvidenceAppendRequest(BaseModel):
    time: Timestamp
    role: str = Field(min_length=1)
    type: str = Field(min_length=1)
    reference: str = Field(min_length=1)
    summary: str = ""


class CommunicationAppendRequest(BaseModel):
    time: Timestamp
    role: str = Field(min_length=1)
    audience: str = Field(min_length=1)
    message: str = Field(min_length=1)


class IncidentRecord(BaseModel):
    id: str
    path: str
    metadata: dict[str, Any]
    markdown: str


class IncidentSummary(BaseModel):
    id: str
    title: str
    status: str
    severity: str
    affected_service: str
    created_at: Timestamp
    closed_at: Timestamp | None


class IncidentListResponse(BaseModel):
    incidents: list[IncidentSummary]


class PostmortemReportSummary(BaseModel):
    incident_id: str
    title: str
    report_path: str
    created_at: Timestamp
    closed_at: Timestamp | None


class PostmortemReportListResponse(BaseModel):
    reports: list[PostmortemReportSummary]


class AppendResponse(BaseModel):
    incident_id: str
    section: str
    markdown: str


class PostmortemReportResponse(BaseModel):
    incident_id: str
    report_path: str
    markdown: str
    record: IncidentRecord


RunbookReviewState = Literal["candidate", "approved", "changes_requested"]


class RunbookCommentRequest(BaseModel):
    anchor: str = Field(min_length=1)
    text: str = Field(min_length=1)
    author: str = Field(default="human_operator", min_length=1)
    created_at: Timestamp


class RunbookReviewRequest(BaseModel):
    reviewed_at: Timestamp
    reviewer: str = Field(default="human_operator", min_length=1)
    notes: str = ""


class RunbookComment(BaseModel):
    id: str
    anchor: str
    text: str
    author: str
    created_at: Timestamp


class RunbookResponse(BaseModel):
    incident_id: str
    runbook_path: str
    markdown: str
    review_state: RunbookReviewState
    comments: list[RunbookComment] = []
    pending_path: str | None = None
    pending_markdown: str | None = None
    diff_markdown: str | None = None
    record: IncidentRecord


class RunbookSummary(BaseModel):
    incident_id: str
    title: str
    runbook_path: str
    review_state: RunbookReviewState
    pending_path: str | None = None
    created_at: Timestamp
    generated_at: Timestamp


class RunbookListResponse(BaseModel):
    runbooks: list[RunbookSummary]


class RunbookContextItem(BaseModel):
    runbook_path: str
    source_incident_id: str
    title: str
    affected_service: str
    incident_type_id: str
    review_state: RunbookReviewState
    approved_at: Timestamp | None = None
    generated_at: Timestamp
    relevance_reason: str
    markdown: str


class RunbookContextResponse(BaseModel):
    incident_id: str
    runbooks: list[RunbookContextItem]


IncidentListStatus = Literal["active", "closed", "all"]
