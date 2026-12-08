"""Configurable LLM RCA provider with strict JSON validation and deterministic fallback."""

import json
import logging
from typing import Any

import httpx
from pydantic import ValidationError

from app.config import Settings
from app.models.ai import (
    AIRCAOutput,
    AnomalyDetectResponse,
    CorrelatedContext,
    TelemetryObservation,
)

logger = logging.getLogger("ai-engine.llm")


class LLMProviderClient:
    """Calls a configurable LLM API for structured RCA JSON, with automatic local fallback."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def is_enabled(self) -> bool:
        return (
            self._settings.llm_provider.lower() in ("gemini", "openai_compatible")
            and bool(self._settings.llm_api_key.strip())
        )

    def _build_prompt(
        self,
        service_name: str,
        observation: TelemetryObservation,
        anomaly: AnomalyDetectResponse,
        correlation: CorrelatedContext,
        runbook_actions: list[str],
    ) -> str:
        context = {
            "service_name": service_name,
            "telemetry_observation": observation.model_dump(),
            "anomaly_detection": {
                "anomaly_detected": anomaly.anomaly_detected,
                "anomaly_score": anomaly.anomaly_score,
                "max_z_score": anomaly.max_z_score,
                "severity": anomaly.severity,
                "breached_metrics": anomaly.breached_metrics,
            },
            "correlated_context": correlation.model_dump(),
            "relevant_runbook_actions": runbook_actions,
        }
        return (
            "You are an expert Fintech SRE AI analyst. Analyze the structured telemetry, "
            "detected anomalies, correlated logs/dependencies, and runbooks below. "
            "Respond ONLY with valid JSON matching these exact keys:\n"
            '{"incident_summary":"","probable_root_cause":"","supporting_evidence":[],'
            '"alternative_causes":[],"confidence":0,"severity":"LOW|MEDIUM|HIGH|CRITICAL",'
            '"affected_services":[],"recommended_actions":[],"business_impact":""}\n'
            "Rules: Ground every claim strictly in the provided evidence. Never invent certainty "
            "or propose executing destructive infrastructure commands.\n\n"
            f"INPUT_CONTEXT:\n{json.dumps(context)}"
        )

    async def generate_validated_rca(
        self,
        service_name: str,
        observation: TelemetryObservation,
        anomaly: AnomalyDetectResponse,
        correlation: CorrelatedContext,
        runbook_actions: list[str],
        http_client: httpx.AsyncClient | None = None,
    ) -> AIRCAOutput | None:
        """Attempt LLM RCA generation and validate output strictly against AIRCAOutput."""
        if not self.is_enabled:
            return None

        prompt = self._build_prompt(
            service_name=service_name,
            observation=observation,
            anomaly=anomaly,
            correlation=correlation,
            runbook_actions=runbook_actions,
        )

        try:
            raw_text = await self._call_provider(prompt, http_client=http_client)
            if not raw_text:
                return None
            parsed = self._extract_json(raw_text)
            return AIRCAOutput.model_validate(parsed)
        except (ValidationError, ValueError, KeyError, json.JSONDecodeError) as exc:
            logger.warning("LLM output failed strict JSON schema validation (%s); falling back.", exc)
            return None
        except Exception as exc:
            logger.warning("LLM provider call failed (%s); using local fallback.", exc)
            return None

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if len(lines) >= 3:
                cleaned = "\n".join(lines[1:-1]).strip()
        return json.loads(cleaned)

    async def _call_provider(
        self,
        prompt: str,
        http_client: httpx.AsyncClient | None = None,
    ) -> str | None:
        provider = self._settings.llm_provider.lower()
        timeout = httpx.Timeout(self._settings.llm_timeout_seconds)

        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=timeout)
        try:
            if provider == "gemini":
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{self._settings.llm_model}:generateContent?key={self._settings.llm_api_key}"
                )
                resp = await client.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
                    },
                    timeout=timeout,
                )
                resp.raise_for_status()
                data = resp.json()
                return data["candidates"][0]["content"]["parts"][0]["text"]

            if provider == "openai_compatible":
                base = self._settings.llm_base_url.rstrip("/") or "https://api.openai.com/v1"
                resp = await client.post(
                    f"{base}/chat/completions",
                    headers={"Authorization": f"Bearer {self._settings.llm_api_key}"},
                    json={
                        "model": self._settings.llm_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.1,
                        "response_format": {"type": "json_object"},
                    },
                    timeout=timeout,
                )
                resp.raise_for_status()
                data = resp.json()
                return data["choices"][0]["message"]["content"]
        finally:
            if owns_client:
                await client.aclose()
        return None
