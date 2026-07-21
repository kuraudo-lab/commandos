from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Any


LOGGER = logging.getLogger(__name__)


class RunbookGenerationError(Exception):
    pass


@dataclass(frozen=True)
class OpenAiRunbookGenerator:
    base_url: str | None
    api_key: str
    model: str
    timeout_seconds: float = 60.0

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> "OpenAiRunbookGenerator | None":
        provider = config.get("models", {}).get("default", "")
        provider_config = config.get("models", {}).get("providers", {}).get(provider, {})
        api_key = os.environ.get(provider_config.get("api_key_env", "OPENAI_API_KEY"))
        model = os.environ.get(provider_config.get("model_env", "OPENAI_MODEL"))
        if not api_key or not model:
            return None
        base_url = os.environ.get(provider_config.get("base_url_env", "OPENAI_BASE_URL"))
        timeout = float(provider_config.get("timeout_seconds", 60))
        return cls(base_url=base_url, api_key=api_key, model=model, timeout_seconds=timeout)

    def synthesize(self, metadata: dict, body: str) -> dict[str, Any]:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RunbookGenerationError("the openai package is required for LLM runbooks") from exc

        payload = {
            "metadata": metadata,
            "incident_record_markdown": body,
            "required_schema": {
                "summary": "short reusable operator guidance paragraph",
                "diagnosis_steps": ["ordered read-only checks"],
                "recovery_steps": ["ordered approved recovery actions"],
                "verification_steps": ["ordered recovery verification checks"],
                "commands": ["executable command examples, if supported by evidence"],
            },
        }
        client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout_seconds,
        )
        LOGGER.info(
            "runbook_generation.start model=%s incident_id=%s",
            self.model,
            metadata.get("id", "<unknown>"),
        )
        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": RUNBOOK_SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": json.dumps(payload, sort_keys=True),
                },
            ],
            temperature=0,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content
        if not content:
            raise RunbookGenerationError("LLM returned an empty runbook response")
        return normalize_runbook_payload(json.loads(content))


def normalize_runbook_payload(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "summary": str(raw.get("summary", "")).strip(),
        "diagnosis_steps": normalize_string_list(raw.get("diagnosis_steps")),
        "recovery_steps": normalize_string_list(raw.get("recovery_steps")),
        "verification_steps": normalize_string_list(raw.get("verification_steps")),
        "commands": normalize_string_list(raw.get("commands")),
    }


def normalize_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


RUNBOOK_SYSTEM_PROMPT = """
You generate candidate incident-response runbooks from resolved incident records.
Return only JSON matching the requested schema.

Rules:
- Generalize only from evidence in the incident record.
- Include executable command examples only when commands are present in the
  incident record or directly derivable from recorded remediation details.
- Keep commands deterministic and concrete.
- Do not say any command is safe to run without approval.
- Prefer reusable operator wording over incident-specific narration.
""".strip()
