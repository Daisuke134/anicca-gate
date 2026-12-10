from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Protocol

from .models import Claim, Draft, Source


class LLMAdapter(Protocol):
    """The only place a model is called. Swap it for an OpenAI/Claude/Vertex client."""

    def outline(self, topic: str, sources: list[Source]) -> list[str]: ...

    def write(self, topic: str, outline: list[str], sources: list[Source]) -> Draft: ...

    def revise(self, draft: Draft, reasons: list[str]) -> Draft: ...


@dataclass
class SearchAdapter:
    """Research step. Replace with a real search/site reader; the pipeline only sees Sources."""

    corpus: dict[str, list[Source]]

    def search(self, topic: str) -> list[Source]:
        return self.corpus.get(topic, [])


class NoteApiAdapter:
    """Publishing step. dry_run=True is the default: nothing leaves the machine."""

    def __init__(self, token: str | None = None):
        self.token = token

    def publish(self, draft: Draft, dry_run: bool = True) -> dict:
        payload = draft.to_markdown().encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()
        if dry_run:
            return {"status": "dry_run", "url": None, "bytes": len(payload), "sha256": digest}
        if not self.token:
            raise RuntimeError("note API token is required for a real publish")
        raise NotImplementedError(
            "Wire the official note API here; the harness contract is already fixed."
        )


class FakeLLM:
    """Deterministic model double so the harness can be tested without network access."""

    def __init__(self, draft: Draft):
        self._draft = draft

    def outline(self, topic: str, sources: list[Source]) -> list[str]:
        return [s.title for s in sources] or [topic]

    def write(self, topic: str, outline: list[str], sources: list[Source]) -> Draft:
        return self._draft

    def revise(self, draft: Draft, reasons: list[str]) -> Draft:
        fixed = Draft(**{**draft.__dict__})
        if "missing_disclosure" in reasons:
            fixed.disclosure = "本記事は株式会社サンプルから製品提供および制作依頼を受けて作成したものです。"
        return fixed


def dumps(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)
