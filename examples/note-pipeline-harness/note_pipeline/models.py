from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Source:
    """A piece of primary information the draft is allowed to rely on."""

    title: str
    url: str
    fetched_at: str
    excerpt: str = ""


@dataclass
class Claim:
    """A sentence in the body that carries a verifiable fact or number."""

    text: str
    source_url: str


@dataclass
class Draft:
    title: str
    lead: str
    body: str
    claims: list[Claim] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    disclosure: str | None = None

    def to_markdown(self) -> str:
        parts = [f"# {self.title}", "", self.lead, "", self.body.strip(), ""]
        if self.disclosure:
            parts += ["---", self.disclosure, ""]
        if self.tags:
            parts += [" ".join(f"#{t}" for t in self.tags), ""]
        return "\n".join(parts)


@dataclass
class GateResult:
    ok: bool
    score: float
    reasons: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"ok": self.ok, "score": self.score, "reasons": self.reasons}
