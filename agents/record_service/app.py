from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from agents.record_service.models import (
    ActionAppendRequest,
    ApprovalAppendRequest,
    AppendResponse,
    CloseIncidentRequest,
    CommunicationAppendRequest,
    CreateIncidentRequest,
    DecisionAppendRequest,
    EvidenceAppendRequest,
    IncidentListResponse,
    IncidentListStatus,
    IncidentRecord,
    StatusUpdateAppendRequest,
    TimelineAppendRequest,
    UpdateIncidentRequest,
)
from agents.record_service.storage import (
    InvalidRecordIdError,
    MarkdownRecordStore,
    RecordAlreadyExistsError,
    RecordNotFoundError,
)


def default_store() -> MarkdownRecordStore:
    records_dir = Path(os.environ.get("INCIDENT_RECORDS_PATH", ".incident-state/incidents"))
    reports_dir = Path(os.environ.get("POSTMORTEM_REPORTS_PATH", ".incident-state/reports"))
    return MarkdownRecordStore(records_dir=records_dir, reports_dir=reports_dir)


def create_app(store: MarkdownRecordStore | None = None) -> FastAPI:
    app = FastAPI(title="Kuraudo Incident Record Service")
    record_store = store or default_store()
    static_dir = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    def ui() -> FileResponse:
        return FileResponse(static_dir / "index.html")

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

    @app.post("/incidents/{incident_id}/close", response_model=IncidentRecord)
    def close_incident(incident_id: str, request: CloseIncidentRequest) -> IncidentRecord:
        try:
            return record_store.close(incident_id, request)
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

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

    @app.get("/reports/{report_path:path}")
    def get_report(report_path: str) -> Response:
        try:
            return Response(
                content=record_store.get_report(report_path),
                media_type="text/markdown",
            )
        except (InvalidRecordIdError, RecordNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app


def _append_or_404(append_method, incident_id: str, request) -> IncidentRecord:
    try:
        return append_method(incident_id, request)
    except (InvalidRecordIdError, RecordNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


app = create_app()
