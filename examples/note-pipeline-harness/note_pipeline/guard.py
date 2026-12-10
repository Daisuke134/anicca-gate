from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Draft, GateResult, Source

# --- rules that stop a draft before it can hurt anyone -----------------------

NUMBER_RE = re.compile(r"(?<![A-Za-z0-9])(\d+(?:[.,]\d+)?)\s*(%|円|件|人|時間|日|か月|ヶ月|万|億|pt|倍)?")
BANNED_PHRASES = ("革新的", "画期的", "業界初", "絶対に", "誰でも簡単に", "バズる保証")
MAX_TITLE = 40
MIN_LEAD, MAX_LEAD = 30, 160
MIN_BODY = 300

# a sponsored article must say so, in the body, before publication
DISCLOSURE_TEMPLATE = "本記事は{company}から製品提供および制作依頼を受けて作成したものです。"


@dataclass(frozen=True)
class GateConfig:
    pass_score: float = 80.0
    require_disclosure_when_sponsored: bool = True


def _numbers(text: str) -> list[str]:
    return [m.group(0).strip() for m in NUMBER_RE.finditer(text)]


def check_sources(draft: Draft, sources: list[Source]) -> list[str]:
    """Every number in the body must be traceable to a claim backed by a real source."""
    problems: list[str] = []
    known = {s.url for s in sources}
    claim_text = " ".join(c.text for c in draft.claims)
    for claim in draft.claims:
        if claim.source_url not in known:
            problems.append(f"unsourced_claim: {claim.text[:30]} -> {claim.source_url}")
    for num in dict.fromkeys(_numbers(draft.body)):
        if num not in claim_text:
            problems.append(f"unsourced_number: {num}")
    return problems


def check_shape(draft: Draft) -> list[str]:
    problems: list[str] = []
    if not (1 <= len(draft.title) <= MAX_TITLE):
        problems.append(f"title_length: {len(draft.title)}")
    if not (MIN_LEAD <= len(draft.lead) <= MAX_LEAD):
        problems.append(f"lead_length: {len(draft.lead)}")
    if len(draft.body) < MIN_BODY:
        problems.append(f"body_too_short: {len(draft.body)}")
    sentences = [s.strip() for s in re.split(r"[。\n]", draft.body) if s.strip()]
    dup = len(sentences) - len(set(sentences))
    if dup > 0:
        problems.append(f"duplicate_sentences: {dup}")
    return problems


def check_disclosure(draft: Draft, sponsored: bool, cfg: GateConfig) -> list[str]:
    if sponsored and cfg.require_disclosure_when_sponsored and not draft.disclosure:
        return ["missing_disclosure"]
    return []


def score(draft: Draft) -> tuple[float, list[str]]:
    penalties: list[str] = []
    value = 100.0
    for phrase in BANNED_PHRASES:
        if phrase in draft.body or phrase in draft.title:
            value -= 8
            penalties.append(f"banned_phrase: {phrase}")
    if len(draft.claims) == 0:
        value -= 15
        penalties.append("no_claims")
    if not draft.tags:
        value -= 3
        penalties.append("no_tags")
    return max(value, 0.0), penalties


def run_gate(
    draft: Draft,
    sources: list[Source],
    sponsored: bool = False,
    cfg: GateConfig | None = None,
) -> GateResult:
    cfg = cfg or GateConfig()
    reasons = (
        check_shape(draft)
        + check_sources(draft, sources)
        + check_disclosure(draft, sponsored, cfg)
    )
    value, soft = score(draft)
    reasons_all = reasons + soft
    ok = not reasons and value >= cfg.pass_score
    return GateResult(ok=ok, score=value, reasons=reasons_all)
