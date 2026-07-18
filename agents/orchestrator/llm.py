from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


LOGGER = logging.getLogger(__name__)


class LlmClassificationError(Exception):
    pass


class LlmInvestigationError(Exception):
    pass


class LlmCommunicationError(Exception):
    pass


@dataclass(frozen=True)
class IncidentClassification:
    active: bool
    incident_type_id: str | None
    confidence: str
    summary: str
    current_status: str
    evidence_summary: str


@dataclass(frozen=True)
class ScriptProposal:
    name: str
    description: str
    content: str
    command_id: str | None = None


@dataclass(frozen=True)
class InvestigationProposal:
    confidence: str
    likely_cause: str
    rationale: str
    proposed_fix: str
    candidate_command_id: str | None
    steps: list[str]
    scripts: list[ScriptProposal]
    evidence: list[str]


@dataclass(frozen=True)
class PublicStatusUpdate:
    status: str
    impact: str
    message: str
    components: list[str]
    confidence: str


class IncidentClassifier(Protocol):
    def classify(self, prompt_payload: dict[str, Any]) -> IncidentClassification:
        """Classify whether the observations represent an active incident."""


class InvestigationAdvisor(Protocol):
    def propose(self, prompt_payload: dict[str, Any]) -> InvestigationProposal:
        """Propose an operations fix plan for commander review."""


class CommunicationsAdvisor(Protocol):
    def draft_public_update(self, prompt_payload: dict[str, Any]) -> PublicStatusUpdate:
        """Draft a public-safe incident status update."""


@dataclass(frozen=True)
class OpenAiIncidentClassifier:
    base_url: str | None
    api_key: str
    model: str
    timeout_seconds: float = 60.0

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "OpenAiIncidentClassifier":
        if env_file is not None:
            load_env_file(env_file)
        api_key = os.environ.get("OPENAI_API_KEY")
        model = os.environ.get("OPENAI_MODEL")
        if not api_key:
            raise LlmClassificationError("OPENAI_API_KEY is required")
        if not model:
            raise LlmClassificationError("OPENAI_MODEL is required")
        return cls(
            base_url=os.environ.get("OPENAI_BASE_URL"),
            api_key=api_key,
            model=model,
        )

    def classify(self, prompt_payload: dict[str, Any]) -> IncidentClassification:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise LlmClassificationError(
                "the openai package is required for LLM incident detection"
            ) from exc

        observation_count = len(prompt_payload.get("observations", []))
        incident_type_count = len(prompt_payload.get("incident_types", []))
        LOGGER.info(
            "llm.classification.start model=%s base_url=%s observations=%s incident_types=%s",
            self.model,
            self.base_url or "default",
            observation_count,
            incident_type_count,
        )
        if os.environ.get("ORCHESTRATOR_LOG_LLM_PAYLOAD") == "1":
            LOGGER.debug(
                "llm.classification.prompt payload=%s",
                json.dumps(prompt_payload, sort_keys=True),
            )

        client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout_seconds,
        )
        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": DETECTION_SYSTEM_PROMPT,
                    },
                    {
                        "role": "user",
                        "content": json.dumps(prompt_payload, sort_keys=True),
                    },
                ],
                temperature=0,
                response_format={"type": "json_object"},
            )
        except Exception:
            LOGGER.exception("llm.classification.error model=%s", self.model)
            raise

        choice = response.choices[0]
        LOGGER.info(
            "llm.classification.response model=%s finish_reason=%s usage=%s",
            self.model,
            getattr(choice, "finish_reason", None),
            format_usage(getattr(response, "usage", None)),
        )
        content = response.choices[0].message.content
        if not content:
            raise LlmClassificationError("LLM returned an empty classification")
        if os.environ.get("ORCHESTRATOR_LOG_LLM_RESPONSE") == "1":
            LOGGER.debug("llm.classification.raw_response content=%s", content)

        classification = parse_classification(content)
        LOGGER.info(
            "llm.classification.parsed active=%s incident_type_id=%s confidence=%s",
            classification.active,
            classification.incident_type_id,
            classification.confidence,
        )
        return classification


@dataclass(frozen=True)
class OpenAiInvestigationAdvisor:
    base_url: str | None
    api_key: str
    model: str
    timeout_seconds: float = 60.0

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "OpenAiInvestigationAdvisor":
        if env_file is not None:
            load_env_file(env_file)
        api_key = os.environ.get("OPENAI_API_KEY")
        model = os.environ.get("OPENAI_MODEL")
        if not api_key:
            raise LlmInvestigationError("OPENAI_API_KEY is required")
        if not model:
            raise LlmInvestigationError("OPENAI_MODEL is required")
        return cls(
            base_url=os.environ.get("OPENAI_BASE_URL"),
            api_key=api_key,
            model=model,
        )

    def propose(self, prompt_payload: dict[str, Any]) -> InvestigationProposal:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise LlmInvestigationError(
                "the openai package is required for LLM investigation"
            ) from exc

        resource_count = len(prompt_payload.get("resources", []))
        LOGGER.info(
            "llm.investigation.start model=%s base_url=%s incident_id=%s resources=%s",
            self.model,
            self.base_url or "default",
            prompt_payload.get("incident", {}).get("id", "<unknown>"),
            resource_count,
        )
        if os.environ.get("ORCHESTRATOR_LOG_LLM_PAYLOAD") == "1":
            LOGGER.debug(
                "llm.investigation.prompt payload=%s",
                json.dumps(prompt_payload, sort_keys=True),
            )

        client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout_seconds,
        )
        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": INVESTIGATION_SYSTEM_PROMPT,
                    },
                    {
                        "role": "user",
                        "content": json.dumps(prompt_payload, sort_keys=True),
                    },
                ],
                temperature=0,
                response_format={"type": "json_object"},
            )
        except Exception:
            LOGGER.exception("llm.investigation.error model=%s", self.model)
            raise

        choice = response.choices[0]
        LOGGER.info(
            "llm.investigation.response model=%s finish_reason=%s usage=%s",
            self.model,
            getattr(choice, "finish_reason", None),
            format_usage(getattr(response, "usage", None)),
        )
        content = choice.message.content
        if not content:
            raise LlmInvestigationError("LLM returned an empty investigation proposal")
        if os.environ.get("ORCHESTRATOR_LOG_LLM_RESPONSE") == "1":
            LOGGER.debug("llm.investigation.raw_response content=%s", content)

        proposal = parse_investigation_proposal(content)
        LOGGER.info(
            "llm.investigation.parsed confidence=%s candidate_command_id=%s",
            proposal.confidence,
            proposal.candidate_command_id or "<none>",
        )
        return proposal


@dataclass(frozen=True)
class OpenAiCommunicationsAdvisor:
    base_url: str | None
    api_key: str
    model: str
    timeout_seconds: float = 60.0

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "OpenAiCommunicationsAdvisor":
        if env_file is not None:
            load_env_file(env_file)
        api_key = os.environ.get("OPENAI_API_KEY")
        model = os.environ.get("OPENAI_MODEL")
        if not api_key:
            raise LlmCommunicationError("OPENAI_API_KEY is required")
        if not model:
            raise LlmCommunicationError("OPENAI_MODEL is required")
        return cls(
            base_url=os.environ.get("OPENAI_BASE_URL"),
            api_key=api_key,
            model=model,
        )

    def draft_public_update(self, prompt_payload: dict[str, Any]) -> PublicStatusUpdate:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise LlmCommunicationError(
                "the openai package is required for LLM communications"
            ) from exc

        LOGGER.info(
            "llm.communication.start model=%s base_url=%s incident_id=%s stage=%s",
            self.model,
            self.base_url or "default",
            prompt_payload.get("incident", {}).get("id", "<unknown>"),
            prompt_payload.get("public_update_stage", "<unknown>"),
        )
        if os.environ.get("ORCHESTRATOR_LOG_LLM_PAYLOAD") == "1":
            LOGGER.debug(
                "llm.communication.prompt payload=%s",
                json.dumps(prompt_payload, sort_keys=True),
            )

        client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout_seconds,
        )
        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": COMMUNICATIONS_SYSTEM_PROMPT,
                    },
                    {
                        "role": "user",
                        "content": json.dumps(prompt_payload, sort_keys=True),
                    },
                ],
                temperature=0,
                response_format={"type": "json_object"},
            )
        except Exception:
            LOGGER.exception("llm.communication.error model=%s", self.model)
            raise

        choice = response.choices[0]
        LOGGER.info(
            "llm.communication.response model=%s finish_reason=%s usage=%s",
            self.model,
            getattr(choice, "finish_reason", None),
            format_usage(getattr(response, "usage", None)),
        )
        content = choice.message.content
        if not content:
            raise LlmCommunicationError("LLM returned an empty communication update")
        if os.environ.get("ORCHESTRATOR_LOG_LLM_RESPONSE") == "1":
            LOGGER.debug("llm.communication.raw_response content=%s", content)

        update = parse_public_status_update(content)
        LOGGER.info(
            "llm.communication.parsed status=%s confidence=%s components=%s",
            update.status,
            update.confidence,
            ",".join(update.components) or "<none>",
        )
        return update


DETECTION_SYSTEM_PROMPT = """You classify Kubernetes incident observations.
Return only a JSON object with keys:
active: boolean
incident_type_id: string or null
confidence: one of low, medium, high
summary: short incident summary
current_status: short operator-facing status
evidence_summary: short evidence statement

Only mark active=true when the observations match one configured incident type.
Do not invent incident types. Do not propose or execute recovery actions.
"""


INVESTIGATION_SYSTEM_PROMPT = """You are the Operations Lead for a Kubernetes incident.
Inspect the incident record and read-only environment snapshots. Your job is to investigate operational evidence and propose a concrete fix plan to the Incident Commander, not to decide or execute it.

The Incident Commander, possibly with a human operator, will decide whether to accept, reject, or change your proposal. Operations Lead execution happens only after that later decision.

Return only a JSON object with keys:
confidence: one of low, medium, high
likely_cause: short cause statement
rationale: short reasoning grounded in supplied evidence
proposed_fix: short fix plan proposal for commander review
candidate_command_id: null unless the prompt explicitly provides a platform command id
steps: array of concrete ordered remediation steps, each as a short string
scripts: array of script objects with keys name, description, content, and command_id
evidence: array of short evidence statements

The prompt does not expose local incident injection or test fixture tooling. Do not mention or rely on local test fixtures. If you include scripts, make them remediation drafts for commander review, not executed results. Do not approve or claim you executed anything.
"""


COMMUNICATIONS_SYSTEM_PROMPT = """You are the Communications Lead for an incident response system.
Draft public-safe status page updates for general users, not SREs.

Return only a JSON object with keys:
status: one of investigating, identified, monitoring, resolved
impact: short public impact summary
message: concise customer-facing update
components: array of public component names
confidence: one of low, medium, high

Use only supplied incident facts. Do not expose Kubernetes object names, internal commands, scripts, alert names, approval details, LLM reasoning, or unverified root cause. Do not claim full recovery unless the incident facts say the alert cleared or the incident resolved.
"""


def parse_classification(content: str) -> IncidentClassification:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise LlmClassificationError("LLM returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise LlmClassificationError("LLM classification must be a JSON object")

    active = payload.get("active")
    if not isinstance(active, bool):
        raise LlmClassificationError("LLM classification missing boolean active")
    incident_type_id = payload.get("incident_type_id")
    if incident_type_id is not None and not isinstance(incident_type_id, str):
        raise LlmClassificationError("LLM classification incident_type_id must be string or null")

    return IncidentClassification(
        active=active,
        incident_type_id=incident_type_id,
        confidence=str(payload.get("confidence", "low")),
        summary=str(payload.get("summary", "")),
        current_status=str(payload.get("current_status", "")),
        evidence_summary=str(payload.get("evidence_summary", "")),
    )


def parse_investigation_proposal(content: str) -> InvestigationProposal:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise LlmInvestigationError("LLM returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise LlmInvestigationError("LLM investigation proposal must be a JSON object")

    raw_evidence = payload.get("evidence", [])
    if not isinstance(raw_evidence, list):
        raise LlmInvestigationError("LLM investigation evidence must be an array")
    raw_steps = payload.get("steps", [])
    if not isinstance(raw_steps, list):
        raise LlmInvestigationError("LLM investigation steps must be an array")
    raw_scripts = payload.get("scripts", [])
    if not isinstance(raw_scripts, list):
        raise LlmInvestigationError("LLM investigation scripts must be an array")
    candidate_command_id = payload.get("candidate_command_id")
    if candidate_command_id is None:
        candidate_command_id = payload.get("recommended_command_id")
    if candidate_command_id is not None and not isinstance(candidate_command_id, str):
        raise LlmInvestigationError(
            "LLM investigation candidate_command_id must be string or null"
        )
    proposed_fix = payload.get("proposed_fix")
    if proposed_fix is None:
        proposed_fix = payload.get("recommended_action", "")

    return InvestigationProposal(
        confidence=str(payload.get("confidence", "low")),
        likely_cause=str(payload.get("likely_cause", "")),
        rationale=str(payload.get("rationale", "")),
        proposed_fix=str(proposed_fix),
        candidate_command_id=candidate_command_id,
        steps=[str(item) for item in raw_steps],
        scripts=[parse_script_proposal(item) for item in raw_scripts],
        evidence=[str(item) for item in raw_evidence],
    )


def parse_public_status_update(content: str) -> PublicStatusUpdate:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise LlmCommunicationError("LLM returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise LlmCommunicationError("LLM communication update must be a JSON object")

    raw_components = payload.get("components", [])
    if not isinstance(raw_components, list):
        raise LlmCommunicationError("LLM communication components must be an array")
    status = str(payload.get("status", "investigating")).strip().lower()
    if status not in {"investigating", "identified", "monitoring", "resolved"}:
        status = "investigating"
    return PublicStatusUpdate(
        status=status,
        impact=str(payload.get("impact", "")),
        message=str(payload.get("message", "")),
        components=[str(item) for item in raw_components],
        confidence=str(payload.get("confidence", "low")),
    )


def parse_script_proposal(value: Any) -> ScriptProposal:
    if isinstance(value, str):
        return ScriptProposal(
            name="proposed-script",
            description="Script proposed by the operations lead.",
            content=value,
        )
    if not isinstance(value, dict):
        raise LlmInvestigationError("LLM investigation scripts must contain objects")
    command_id = value.get("command_id")
    if command_id is not None and not isinstance(command_id, str):
        raise LlmInvestigationError("LLM investigation script command_id must be string or null")
    return ScriptProposal(
        name=str(value.get("name", "proposed-script")),
        description=str(value.get("description", "")),
        content=str(value.get("content", "")),
        command_id=command_id,
    )


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        os.environ[key] = unquote_env_value(value.strip())


def unquote_env_value(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def format_usage(usage: Any) -> str:
    if usage is None:
        return "unavailable"
    prompt_tokens = getattr(usage, "prompt_tokens", None)
    completion_tokens = getattr(usage, "completion_tokens", None)
    total_tokens = getattr(usage, "total_tokens", None)
    return (
        f"prompt_tokens={prompt_tokens} "
        f"completion_tokens={completion_tokens} total_tokens={total_tokens}"
    )
