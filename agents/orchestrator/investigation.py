from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
import json
import logging
from typing import Any

from agents.orchestrator.config import namespace_for
from agents.orchestrator.kubernetes import KubernetesReadError, KubernetesReader
from agents.orchestrator.llm import InvestigationAdvisor, InvestigationProposal, ScriptProposal
from agents.orchestrator.records import RecordClient


LOGGER = logging.getLogger(__name__)
ASSIGNMENT_MARKER = "assign-operations-lead"
PROPOSAL_MARKER = "operations-proposal"
LEGACY_PROPOSAL_MARKER = "investigation-proposal"
ALTERNATIVE_REQUEST_MARKER = "operations-alternative-request"
OPERATIONS_ROLE = "operations_lead"
RUNBOOK_CONTEXT_MARKER = "runbook-context-loaded"
RUNBOOK_CONTEXT_NONE_MARKER = "runbook-context-none"
RUNBOOK_CONTEXT_ERROR_MARKER = "runbook-context-error"


@dataclass(frozen=True)
class InvestigationResult:
    incident_id: str | None
    processed: bool
    message: str


class InvestigationWorkflow:
    def __init__(
        self,
        config: dict[str, Any],
        records: RecordClient,
        kubernetes: KubernetesReader,
        advisor: InvestigationAdvisor,
    ) -> None:
        self.config = config
        self.records = records
        self.kubernetes = kubernetes
        self.advisor = advisor

    def run_once(self, now: datetime | None = None) -> list[InvestigationResult]:
        timestamp = format_timestamp(now or datetime.now(UTC))
        ready_statuses = {"triggered", "triaging"}
        ready_records = [
            self.records.get_incident(summary["id"])
            for summary in self.records.list_active()
            if summary.get("status") in ready_statuses
        ]
        if not ready_records:
            LOGGER.info("investigation.no_triggered_incidents")
            return [
                InvestigationResult(
                    incident_id=None,
                    processed=False,
                    message="No triggered incidents are ready for investigation.",
                )
            ]
        return [self._investigate(record, timestamp) for record in ready_records]

    def _investigate(self, record: dict[str, Any], timestamp: str) -> InvestigationResult:
        incident_id = str(record["id"])
        markdown = str(record.get("markdown", ""))
        metadata = record.get("metadata", {})
        incident_type = incident_type_for(self.config, metadata.get("incident_type_id"))
        proposal_count = markdown.count(PROPOSAL_MARKER) + markdown.count(LEGACY_PROPOSAL_MARKER)
        alternative_request_count = markdown.count(ALTERNATIVE_REQUEST_MARKER)
        if proposal_count > 0 and alternative_request_count < proposal_count:
            LOGGER.info("investigation.duplicate_suppressed incident_id=%s", incident_id)
            return InvestigationResult(
                incident_id=incident_id,
                processed=False,
                message="Operations proposal already exists.",
            )

        self._assign_operations(incident_id, markdown, timestamp)
        runbook_context = self._load_runbook_context(incident_id, markdown, timestamp)
        resources = self._read_resources(incident_id, incident_type, metadata, timestamp)
        proposal = sanitize_proposal_command(
            self.advisor.propose(
                build_prompt_payload(
                    record=record,
                    incident_type=incident_type,
                    resources=resources,
                    runbook_context=runbook_context,
                )
            ),
            incident_id,
        )
        self._record_proposal(incident_id, proposal, timestamp, runbook_context)
        return InvestigationResult(
            incident_id=incident_id,
            processed=True,
            message="Operations lead proposed a structured fix plan to the incident commander.",
        )

    def _assign_operations(
        self,
        incident_id: str,
        markdown: str,
        timestamp: str,
    ) -> None:
        if ASSIGNMENT_MARKER in markdown:
            return
        LOGGER.info("investigation.assignment.create incident_id=%s", incident_id)
        self.records.append_timeline(
            incident_id,
            {
                "timestamp": timestamp,
                "role": "incident_commander",
                "status": "triaging",
                "text": (
                    "Assigned operations_lead to inspect the incident and propose "
                    f"structured remediation steps and scripts. marker={ASSIGNMENT_MARKER}"
                ),
            },
        )
        self.records.append_status_update(
            incident_id,
            {
                "timestamp": timestamp,
                "role": "incident_commander",
                "status": "triaging",
                "message": "Operations lead is checking the environment and preparing a fix proposal.",
            },
        )

    def _read_resources(
        self,
        incident_id: str,
        incident_type: dict[str, Any],
        metadata: dict[str, Any],
        timestamp: str,
    ) -> list[dict[str, Any]]:
        snapshots: list[dict[str, Any]] = []
        resources = incident_type.get("resources") or metadata.get("resources", [])
        for resource in resources:
            kind = resource["kind"]
            namespace = resource.get("namespace") or namespace_for(
                self.config,
                resource["namespace_ref"],
            )
            name = resource["name"]
            try:
                obj = self.kubernetes.get_json(kind, namespace, name)
            except KubernetesReadError as exc:
                LOGGER.warning(
                    "investigation.kubernetes.read_error incident_id=%s kind=%s namespace=%s name=%s error=%s",
                    incident_id,
                    kind,
                    namespace,
                    name,
                    exc,
                )
                summary = str(exc)
                snapshots.append(
                    {
                        "kind": kind,
                        "namespace": namespace,
                        "name": name,
                        "error": summary,
                    }
                )
            else:
                summary = summarize_kubernetes_object(obj)
                snapshots.append(
                    {
                        "kind": kind,
                        "namespace": namespace,
                        "name": name,
                        "summary": summary,
                        "object": obj,
                    }
                )
            self.records.append_evidence(
                incident_id,
                {
                    "time": timestamp,
                    "role": OPERATIONS_ROLE,
                    "type": "kubernetes",
                    "reference": f"kubectl get {kind.lower()} {name} -n {namespace} -o json",
                    "summary": summary,
                },
            )
        return snapshots

    def _load_runbook_context(
        self,
        incident_id: str,
        markdown: str,
        timestamp: str,
    ) -> dict[str, Any]:
        empty_context = runbook_prompt_context([])
        try:
            payload = self.records.get_runbook_context(incident_id)
        except Exception as exc:
            LOGGER.warning(
                "investigation.runbook_context.error incident_id=%s error=%s",
                incident_id,
                exc,
            )
            if RUNBOOK_CONTEXT_ERROR_MARKER not in markdown:
                self._append_runbook_evidence(
                    incident_id,
                    timestamp,
                    "runbook-context",
                    (
                        f"{RUNBOOK_CONTEXT_ERROR_MARKER}: approved runbook context "
                        f"could not be loaded: {exc}"
                    ),
                )
            return empty_context

        items = payload.get("runbooks", [])
        if not isinstance(items, list):
            LOGGER.warning(
                "investigation.runbook_context.invalid_payload incident_id=%s",
                incident_id,
            )
            return empty_context
        if not items:
            if RUNBOOK_CONTEXT_NONE_MARKER not in markdown:
                self._append_runbook_evidence(
                    incident_id,
                    timestamp,
                    "runbook-context",
                    f"{RUNBOOK_CONTEXT_NONE_MARKER}: no approved runbooks matched this incident.",
                )
            return empty_context

        for item in items:
            runbook_path = str(item.get("runbook_path") or "")
            if not runbook_path:
                continue
            marker = f"{RUNBOOK_CONTEXT_MARKER}:{runbook_path}"
            if marker in markdown:
                continue
            self._append_runbook_evidence(
                incident_id,
                timestamp,
                runbook_path,
                (
                    f"{marker}: loaded approved runbook from source incident "
                    f"{item.get('source_incident_id', '')}; "
                    f"reason={item.get('relevance_reason', '')}; "
                    f"metadata={runbook_context_metadata(item)}"
                ),
            )
            markdown += marker
        return runbook_prompt_context(items)

    def _append_runbook_evidence(
        self,
        incident_id: str,
        timestamp: str,
        reference: str,
        summary: str,
    ) -> None:
        self.records.append_evidence(
            incident_id,
            {
                "time": timestamp,
                "role": OPERATIONS_ROLE,
                "type": "runbook",
                "reference": reference,
                "summary": summary,
            },
        )

    def _record_proposal(
        self,
        incident_id: str,
        proposal: InvestigationProposal,
        timestamp: str,
        runbook_context: dict[str, Any],
    ) -> None:
        LOGGER.info(
            "investigation.proposal.record incident_id=%s confidence=%s candidate_command_id=%s",
            incident_id,
            proposal.confidence,
            proposal.candidate_command_id or "<none>",
        )
        runbook_usage = format_runbook_usage(runbook_context)
        self.records.append_decision(
            incident_id,
            {
                "time": timestamp,
                "role": OPERATIONS_ROLE,
                "decision": f"Propose structured fix plan to incident commander [{PROPOSAL_MARKER}]",
                "rationale": proposal.rationale,
                "outcome": (
                    f"Likely cause: {proposal.likely_cause}. "
                    f"Confidence: {proposal.confidence}. "
                    f"Steps: {format_steps(proposal.steps)} "
                    f"Scripts: {format_script_names(proposal.scripts)} "
                    f"Runbook guidance: {runbook_usage}. "
                    "Awaiting commander decision."
                ),
            },
        )
        self.records.append_action(
            incident_id,
            {
                "time": timestamp,
                "role": OPERATIONS_ROLE,
                "action": proposal.proposed_fix or "No fix plan proposed",
                "command": proposal.candidate_command_id or "",
                "result": (
                    "Proposed fix candidate only. "
                    f"runbook_guidance={runbook_usage} "
                    f"steps={format_steps(proposal.steps)} "
                    f"scripts={format_scripts(proposal.scripts)} "
                    "Awaiting incident commander decision. "
                    "Not approved or executed."
                ),
            },
        )
        self.records.append_status_update(
            incident_id,
            {
                "timestamp": timestamp,
                "role": OPERATIONS_ROLE,
                "status": "triaging",
                "message": (
                    "Operations lead proposed structured remediation steps and scripts for commander review: "
                    f"{proposal.likely_cause}"
                ),
            },
        )


def build_prompt_payload(
    record: dict[str, Any],
    incident_type: dict[str, Any],
    resources: list[dict[str, Any]],
    runbook_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "workflow_contract": {
            "current_actor": "operations_lead",
            "current_task": "investigate_and_propose_structured_fix_plan_only",
            "next_decision_owner": "incident_commander",
            "human_checkpoint": "incident_commander_may_request_human_approval",
            "execution_owner_after_approval": "operations_lead",
            "must_not_execute": True,
            "must_not_approve": True,
            "allowed_output": "likely_cause_steps_scripts_and_candidate_command",
            "local_chaos_tooling_exposed": False,
        },
        "incident": {
            "id": record["id"],
            "metadata": record.get("metadata", {}),
            "markdown": record.get("markdown", ""),
        },
        "incident_type": incident_type,
        "resources": resources,
        "runbook_context": runbook_context or runbook_prompt_context([]),
        "execution_constraints": {
            "preconfigured_recovery_commands_visible_to_agent": [],
            "scripts_are_proposals_only": True,
        },
    }


def runbook_prompt_context(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "usage_contract": {
            "advisory_only": True,
            "may_be_stale": True,
            "must_validate_against_live_evidence": True,
            "must_not_execute_commands_directly": True,
            "runbook_derived_remediation_requires_existing_approval_gate": True,
        },
        "items": items,
    }


def runbook_context_metadata(item: dict[str, Any]) -> str:
    return json.dumps(
        {
            "path": item.get("runbook_path", ""),
            "source_incident_id": item.get("source_incident_id", ""),
            "reason": item.get("relevance_reason", ""),
            "used_by_operations_lead": True,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def format_runbook_usage(runbook_context: dict[str, Any]) -> str:
    items = runbook_context.get("items", [])
    if not isinstance(items, list) or not items:
        return "none loaded"
    paths = [
        str(item.get("runbook_path"))
        for item in items
        if isinstance(item, dict) and item.get("runbook_path")
    ]
    if not paths:
        return "none loaded"
    return "used advisory context from " + ", ".join(paths)


def incident_type_for(config: dict[str, Any], incident_type_id: Any) -> dict[str, Any]:
    for incident_type in config.get("incident_types", []):
        if incident_type.get("id") == incident_type_id:
            return incident_type
    raise ValueError(f"unknown incident type: {incident_type_id}")


def sanitize_proposal_command(
    proposal: InvestigationProposal,
    incident_id: str,
) -> InvestigationProposal:
    candidate_command_id = proposal.candidate_command_id
    proposed_fix = proposal.proposed_fix
    if candidate_command_id is not None:
        LOGGER.warning(
            "investigation.proposal.invalid_command incident_id=%s command_id=%s",
            incident_id,
            candidate_command_id,
        )
        proposed_fix = (
            f"{proposal.proposed_fix} "
            f"(LLM suggested unconfigured command id: {candidate_command_id})"
        )
        candidate_command_id = None
    scripts = tuple(sanitize_script_proposal(script, incident_id) for script in proposal.scripts)
    if candidate_command_id == proposal.candidate_command_id and list(scripts) == proposal.scripts:
        return proposal
    return replace(
        proposal,
        candidate_command_id=candidate_command_id,
        proposed_fix=proposed_fix,
        scripts=list(scripts),
    )


def sanitize_script_proposal(
    script: ScriptProposal,
    incident_id: str,
) -> ScriptProposal:
    if script.command_id is None:
        return script
    LOGGER.warning(
        "investigation.proposal.invalid_script_command incident_id=%s script=%s command_id=%s",
        incident_id,
        script.name,
        script.command_id,
    )
    return replace(
        script,
        command_id=None,
        description=(
            f"{script.description} "
            f"(LLM suggested unconfigured command id: {script.command_id})"
        ),
    )


def format_steps(steps: list[str]) -> str:
    if not steps:
        return "[]"
    return "[" + "; ".join(f"{index + 1}. {step}" for index, step in enumerate(steps)) + "]"


def format_script_names(scripts: list[ScriptProposal]) -> str:
    if not scripts:
        return "[]"
    return "[" + ", ".join(script.name for script in scripts) + "]"


def format_scripts(scripts: list[ScriptProposal]) -> str:
    if not scripts:
        return "[]"
    parts = []
    for script in scripts:
        command_text = f", command_id={script.command_id}" if script.command_id else ""
        parts.append(
            f"{script.name}({script.description}{command_text}): {script.content}"
        )
    return "[" + " | ".join(parts) + "]"


def summarize_kubernetes_object(obj: dict[str, Any]) -> str:
    kind = str(obj.get("kind", "Object"))
    metadata = obj.get("metadata", {}) or {}
    name = metadata.get("name", "<unknown>")
    namespace = metadata.get("namespace", "<unknown>")
    if kind.lower() == "service":
        selector = obj.get("spec", {}).get("selector", {})
        selector_text = ",".join(f"{key}={value}" for key, value in sorted(selector.items()))
        return f"Service {namespace}/{name} selector: {selector_text or '<none>'}."
    if kind.lower() == "endpoints":
        addresses = endpoint_addresses(obj)
        return f"Endpoints {namespace}/{name} address_count={len(addresses)}."
    return f"{kind} {namespace}/{name} read successfully."


def endpoint_addresses(endpoint_object: dict[str, Any]) -> list[str]:
    addresses: list[str] = []
    for subset in endpoint_object.get("subsets", []) or []:
        for address in subset.get("addresses", []) or []:
            ip = address.get("ip")
            if ip:
                addresses.append(ip)
    return addresses


def format_timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
