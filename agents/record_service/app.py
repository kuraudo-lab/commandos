from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Response, status

from agents.record_service.models import (
    ActionAppendRequest,
    ApprovalAppendRequest,
    ApproveIncidentRequest,
    AppendResponse,
    CloseIncidentRequest,
    CommunicationAppendRequest,
    CreateIncidentRequest,
    DecisionAppendRequest,
    EvidenceAppendRequest,
    IncidentListResponse,
    IncidentListStatus,
    IncidentRecord,
    PostmortemReportListResponse,
    PostmortemReportResponse,
    RunbookListResponse,
    RunbookCommentRequest,
    RunbookContextResponse,
    RunbookResponse,
    RunbookReviewRequest,
    StatusUpdateAppendRequest,
    TimelineAppendRequest,
    UpdateIncidentRequest,
)
from agents.record_service.storage import (
    DeterministicRunbookGenerator,
    InvalidIncidentTransitionError,
    InvalidRecordIdError,
    MarkdownRecordStore,
    RecordAlreadyExistsError,
    RecordNotFoundError,
)
from agents.record_service.runbook_generation import OpenAiRunbookGenerator
from agents.orchestrator.config import (
    DEFAULT_LOCAL_CONFIG,
    configured_storage_paths,
    load_orchestrator_config,
)


def default_store() -> MarkdownRecordStore:
    config_path = Path(os.environ.get("AGENT_CONFIG_PATH", str(DEFAULT_LOCAL_CONFIG)))
    config = load_orchestrator_config(config_path)
    storage_paths = configured_storage_paths(config)
    records_dir = storage_paths["incident_records_path"]
    reports_dir = storage_paths["postmortem_reports_path"]
    runbooks_dir = storage_paths["generated_runbooks_path"]
    runbook_generator = OpenAiRunbookGenerator.from_config(config) or DeterministicRunbookGenerator()
    return MarkdownRecordStore(
        records_dir=records_dir,
        reports_dir=reports_dir,
        runbooks_dir=runbooks_dir,
        runbook_generator=runbook_generator,
    )


def create_app(store: MarkdownRecordStore | None = None) -> FastAPI:
    app = FastAPI(title="Kuraudo Incident Record Service")
    record_store = store or default_store()

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post(
        "/incidents",
        response_model=IncidentRecord,
        status_code=status.HTTP_201_CREATED,
    )
    def create_incident(request: CreateIncidentRequest) -> IncidentRecord:
        try:
            return record_store.create(request)
        except RecordAlreadyExistsError as exc:
            raise HTTPException(status_code=409, detail=f"incident exists: {exc}") from exc

    @app.get("/incidents", response_model=IncidentListResponse)
    def list_incidents(
        status_filter: IncidentListStatus = Query(default="active", alias="status"),
    ) -> IncidentListResponse:
        return IncidentListResponse(incidents=record_store.list(status_filter))

    @app.get("/incidents/{incident_id}", response_model=IncidentRecord)
    def get_incident(incident_id: str) -> IncidentRecord:
        try:
            return record_store.get(incident_id)
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.patch("/incidents/{incident_id}", response_model=IncidentRecord)
    def update_incident(
        incident_id: str, request: UpdateIncidentRequest
    ) -> IncidentRecord:
        try:
            return record_store.update(incident_id, request)
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InvalidIncidentTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/incidents/{incident_id}/close", response_model=IncidentRecord)
    def close_incident(incident_id: str, request: CloseIncidentRequest) -> IncidentRecord:
        try:
            return record_store.close(incident_id, request)
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/incidents/{incident_id}/approve", response_model=IncidentRecord)
    def approve_incident(
        incident_id: str, request: ApproveIncidentRequest
    ) -> IncidentRecord:
        try:
            return record_store.approve(incident_id, request)
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InvalidIncidentTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/incidents/{incident_id}/timeline", response_model=AppendResponse)
    def append_timeline(incident_id: str, request: TimelineAppendRequest) -> AppendResponse:
        record = _append_or_404(record_store.append_timeline, incident_id, request)
        return AppendResponse(
            incident_id=incident_id,
            section="Timeline",
            markdown=record.markdown,
        )

    @app.post("/incidents/{incident_id}/status-updates", response_model=AppendResponse)
    def append_status_update(
        incident_id: str, request: StatusUpdateAppendRequest
    ) -> AppendResponse:
        record = _append_or_404(record_store.append_status_update, incident_id, request)
        return AppendResponse(
            incident_id=incident_id,
            section="Timeline",
            markdown=record.markdown,
        )

    @app.post("/incidents/{incident_id}/decisions", response_model=AppendResponse)
    def append_decision(incident_id: str, request: DecisionAppendRequest) -> AppendResponse:
        record = _append_or_404(record_store.append_decision, incident_id, request)
        return AppendResponse(
            incident_id=incident_id,
            section="Decisions",
            markdown=record.markdown,
        )

    @app.post("/incidents/{incident_id}/actions", response_model=AppendResponse)
    def append_action(incident_id: str, request: ActionAppendRequest) -> AppendResponse:
        record = _append_or_404(record_store.append_action, incident_id, request)
        return AppendResponse(incident_id=incident_id, section="Actions", markdown=record.markdown)

    @app.post("/incidents/{incident_id}/approvals", response_model=AppendResponse)
    def append_approval(incident_id: str, request: ApprovalAppendRequest) -> AppendResponse:
        record = _append_or_404(record_store.append_approval, incident_id, request)
        return AppendResponse(
            incident_id=incident_id,
            section="Approvals",
            markdown=record.markdown,
        )

    @app.post("/incidents/{incident_id}/evidence", response_model=AppendResponse)
    def append_evidence(incident_id: str, request: EvidenceAppendRequest) -> AppendResponse:
        record = _append_or_404(record_store.append_evidence, incident_id, request)
        return AppendResponse(
            incident_id=incident_id,
            section="Evidence",
            markdown=record.markdown,
        )

    @app.post("/incidents/{incident_id}/communications", response_model=AppendResponse)
    def append_communication(
        incident_id: str, request: CommunicationAppendRequest
    ) -> AppendResponse:
        record = _append_or_404(record_store.append_communication, incident_id, request)
        return AppendResponse(
            incident_id=incident_id,
            section="Communications",
            markdown=record.markdown,
        )

    @app.post(
        "/incidents/{incident_id}/postmortem",
        response_model=PostmortemReportResponse,
    )
    def generate_postmortem(incident_id: str) -> PostmortemReportResponse:
        try:
            report_path, markdown, record = record_store.generate_postmortem(incident_id)
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InvalidIncidentTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return PostmortemReportResponse(
            incident_id=incident_id,
            report_path=report_path,
            markdown=markdown,
            record=record,
        )

    @app.get("/reports/{report_path:path}")
    def get_report(report_path: str) -> Response:
        try:
            return Response(
                content=record_store.get_report(report_path),
                media_type="text/markdown",
            )
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/reports", response_model=PostmortemReportListResponse)
    def list_reports() -> PostmortemReportListResponse:
        return PostmortemReportListResponse(reports=record_store.list_reports())

    @app.post(
        "/incidents/{incident_id}/runbook",
        response_model=RunbookResponse,
    )
    def generate_runbook(incident_id: str) -> RunbookResponse:
        try:
            return _runbook_response(incident_id, record_store.generate_runbook(incident_id))
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InvalidIncidentTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get(
        "/incidents/{incident_id}/runbook",
        response_model=RunbookResponse,
    )
    def get_runbook_payload(incident_id: str) -> RunbookResponse:
        try:
            return _runbook_response(incident_id, record_store.get_runbook_payload(incident_id))
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post(
        "/incidents/{incident_id}/runbook/comments",
        response_model=RunbookResponse,
    )
    def add_runbook_comment(
        incident_id: str, request: RunbookCommentRequest
    ) -> RunbookResponse:
        try:
            return _runbook_response(
                incident_id,
                record_store.add_runbook_comment(
                    incident_id=incident_id,
                    anchor=request.anchor,
                    text=request.text,
                    author=request.author,
                    created_at=request.created_at,
                ),
            )
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post(
        "/incidents/{incident_id}/runbook/approve",
        response_model=RunbookResponse,
    )
    def approve_runbook(
        incident_id: str, request: RunbookReviewRequest
    ) -> RunbookResponse:
        try:
            return _runbook_response(
                incident_id,
                record_store.approve_runbook(
                    incident_id,
                    request.reviewed_at,
                    request.reviewer,
                    request.notes,
                ),
            )
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post(
        "/incidents/{incident_id}/runbook/request-changes",
        response_model=RunbookResponse,
    )
    def request_runbook_changes(
        incident_id: str, request: RunbookReviewRequest
    ) -> RunbookResponse:
        try:
            return _runbook_response(
                incident_id,
                record_store.request_runbook_changes(
                    incident_id,
                    request.reviewed_at,
                    request.reviewer,
                    request.notes,
                ),
            )
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/runbooks/{runbook_path:path}")
    def get_runbook(runbook_path: str) -> Response:
        try:
            return Response(
                content=record_store.get_runbook(runbook_path),
                media_type="text/markdown",
            )
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/runbooks", response_model=RunbookListResponse)
    def list_runbooks() -> RunbookListResponse:
        return RunbookListResponse(runbooks=record_store.list_runbooks())

    @app.get(
        "/incidents/{incident_id}/runbooks/context",
        response_model=RunbookContextResponse,
    )
    def get_incident_runbook_context(incident_id: str) -> RunbookContextResponse:
        try:
            return RunbookContextResponse(
                incident_id=incident_id,
                runbooks=record_store.runbook_context_for_incident(incident_id),
            )
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app


def _append_or_404(append_method, incident_id: str, request) -> IncidentRecord:
    try:
        return append_method(incident_id, request)
    except (InvalidRecordIdError, RecordNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidIncidentTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def _runbook_response(incident_id: str, payload) -> RunbookResponse:
    return RunbookResponse(
        incident_id=incident_id,
        runbook_path=payload.runbook_path,
        markdown=payload.markdown,
        review_state=payload.review_state,
        comments=payload.comments,
        pending_path=payload.pending_path,
        pending_markdown=payload.pending_markdown,
        diff_markdown=payload.diff_markdown,
        record=payload.record,
    )


app = create_app()
