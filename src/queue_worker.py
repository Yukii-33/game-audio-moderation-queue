"""Small game-audio moderation service with an Infrai-backed queue."""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


base_url="https://api.infrai.cc/v1"
BASE_URL = base_url


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected: {code}")
        self.code = code
        self.detail = detail
        self.status = status


def _request(path: str, body: dict[str, Any], key: str) -> dict[str, Any]:
    payload = json.dumps(body).encode("utf-8")
    for attempt in range(4):
        request = urllib.request.Request(
            BASE_URL + path,
            data=payload,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                status = response.status
                envelope = json.loads(response.read().decode("utf-8"))
                retry_after = response.headers.get("Retry-After")
        except urllib.error.HTTPError as error:
            status = error.code
            envelope = json.loads(error.read().decode("utf-8"))
            retry_after = error.headers.get("Retry-After")
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt == 3:
                raise RuntimeError("Infrai transport failed") from error
            time.sleep(2**attempt)
            continue

        if path == "/chat/completions" and "choices" in envelope:
            return envelope

        if not envelope.get("ok"):
            error = envelope.get("error") or {}
            if status == 429 and attempt < 3:
                delay = float(retry_after) if retry_after else 2**attempt
                time.sleep(delay)
                continue
            raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
        return envelope
    raise RuntimeError("Infrai request did not complete")


@dataclass(frozen=True)
class ModerationDecision:
    queue: str
    reason: str


def decide_queue(transcript: str) -> ModerationDecision:
    """Keep player safety work visible while allowing ordinary game chat through."""
    suspicious_terms = ("cheat", "exploit", "dox", "threat")
    lowered = transcript.casefold()
    if any(term in lowered for term in suspicious_terms):
        return ModerationDecision("moderation", "safety term found in transcript")
    return ModerationDecision("game-events", "no safety term found")


def provision_audio_bucket(key: str, bucket: str) -> dict[str, Any]:
    return _request("/storage/bucket/create", {"name": bucket}, key)


def presign_audio(key: str, bucket: str, object_key: str) -> str:
    result = _request(
        f"/storage/object/presign/{bucket}/{object_key}",
        {
            "op": "put",
            "content_type": "audio/mpeg",
            "expires_seconds": 900,
            "idempotency_key": f"audio:{bucket}:{object_key}",
        },
        key,
    )
    return result["data"]["url"]


def classify_transcript(key: str, transcript: str) -> str:
    result = _request(
        "/chat/completions",
        {
            "model": "auto",
            "messages": [
                {"role": "system", "content": "Return one label: safe or review."},
                {"role": "user", "content": transcript},
            ],
        },
        key,
    )
    return result["choices"][0]["message"]["content"].strip()


def handle_player_audio(player_id: str, transcript: str, audio_bytes: bytes) -> dict[str, str]:
    key = os.environ["INFRAI_API_KEY"]
    bucket = os.environ.get("GAME_AUDIO_BUCKET", "game-audio")
    object_key = f"players/{player_id}/latest.mp3"
    provision_audio_bucket(key, bucket)
    upload_url = presign_audio(key, bucket, object_key)
    decision = decide_queue(transcript)
    return {
        "player_id": player_id,
        "audio_key": object_key,
        "upload_url": upload_url,
        "queue": decision.queue,
        "reason": decision.reason,
        "model_label": classify_transcript(key, transcript),
        "audio_size": str(len(audio_bytes)),
    }


if __name__ == "__main__":
    sample = os.environ.get("PLAYER_TRANSCRIPT", "I found an exploit in the arena")
    print(json.dumps(handle_player_audio("demo-player", sample, base64.b64decode("SUQz")), indent=2))
