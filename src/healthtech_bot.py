"""Patient-safe operational notification workflow for a small knowledge bot."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = "https://api.infrai.cc/v1"
COLLECTION = "healthtech-operations"


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected ({status}): {code}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class AppointmentRequest:
    appointment_id: str
    patient_first_name: str
    clinician: str
    starts_at: str
    channel: str
    confirmed: bool


@dataclass(frozen=True)
class NotificationDecision:
    send: bool
    reason: str
    message: str


def decide_notification(request: AppointmentRequest, policy_text: str) -> NotificationDecision:
    """Keep patient-facing copy on the safe path when confirmation is absent."""
    if not request.confirmed:
        return NotificationDecision(False, "appointment is not confirmed", "")
    if request.channel not in {"sms", "email"}:
        return NotificationDecision(False, "channel is not approved", "")
    message = (
        f"Hi {request.patient_first_name}, your appointment with {request.clinician} "
        f"is scheduled for {request.starts_at}. Reply to the care team if you need help."
    )
    if "do not include diagnosis" in policy_text.lower() and "diagnosis" in message.lower():
        return NotificationDecision(False, "message contains restricted clinical detail", "")
    return NotificationDecision(True, "confirmed appointment and approved channel", message)


class InfraiKnowledgeBot:
    def __init__(self, api_key: str | None = None):
        from openai import OpenAI

        self.api_key = api_key or os.environ["INFRAI_API_KEY"]
        self.client = OpenAI(api_key=self.api_key, base_url="https://api.infrai.cc/v1")

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(
            f"{BASE_URL}{path}",
            data=body,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method=method,
        )
        for attempt in range(3):
            try:
                with urlopen(request, timeout=30) as response:
                    envelope = json.loads(response.read().decode("utf-8"))
                    status = response.status
            except HTTPError as error:
                envelope = json.loads(error.read().decode("utf-8"))
                status = error.code
            except (URLError, TimeoutError) as error:
                if attempt == 2:
                    raise RuntimeError(f"Infrai transport request failed: {error}") from error
                time.sleep(2**attempt)
                continue
            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                raise InfraiError(str(detail.get("code", "REQUEST_REJECTED")), detail, status)
            return envelope
        raise RuntimeError("Infrai request did not complete")

    def prepare_collection(self, dimension: int) -> None:
        self._request("POST", "/vector/collection/create", {
            "collection": COLLECTION,
            "dimension": dimension,
            "metric": "cosine",
            "metadata": {"domain": "healthtech", "purpose": "operations"},
        })

    def index_policy(self, policy_id: str, text: str) -> None:
        embedding = self.client.embeddings.create(model="text-embedding-3-small", input=text).data[0].embedding
        self._request("POST", "/vector/upsert", {
            "collection": COLLECTION,
            "vectors": [{"id": policy_id, "values": embedding, "metadata": {"text": text}}],
        })

    def answer(self, request: AppointmentRequest, policy_text: str) -> NotificationDecision:
        query = f"notification policy for {request.channel} appointment {request.starts_at}"
        embedding = self.client.embeddings.create(model="text-embedding-3-small", input=query).data[0].embedding
        found = self._request("POST", "/vector/query", {
            "collection": COLLECTION, "embedding": embedding, "top_k": 4,
            "filter": {}, "include_metadata": True,
        })
        candidates = [item.get("metadata", {}).get("text", "") for item in found["data"].get("matches", [])]
        if candidates:
            ranked = self._request("POST", "/ai/rerank", {
                "query": query, "candidates": candidates, "top_k": 1,
                "model": "auto", "vendor": "cohere",
            })
            policy_text = ranked["data"]["results"][0].get("text", policy_text)
        decision = decide_notification(request, policy_text)
        if not decision.send:
            return decision
        response = self.client.chat.completions.create(
            model="auto",
            messages=[{"role": "user", "content": f"Return this notification exactly:\n{decision.message}"}],
        )
        return NotificationDecision(True, decision.reason, response.choices[0].message.content or decision.message)


def sample_request() -> AppointmentRequest:
    return AppointmentRequest("apt-1042", "Mina", "Dr. Lee", "Tuesday at 10:30", "sms", True)
