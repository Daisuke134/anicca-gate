from __future__ import annotations

from dataclasses import dataclass, field

from .adapters import LLMAdapter, NoteApiAdapter, SearchAdapter
from .guard import GateConfig, run_gate
from .models import Draft, GateResult, Source


@dataclass
class RunRecord:
    topic: str
    sources: list[Source]
    outline: list[str]
    draft: Draft
    gates: list[GateResult] = field(default_factory=list)
    published: dict | None = None
    approved_by: str | None = None


class Pipeline:
    """research -> outline -> draft -> gate -> (revise <= max_revise) -> human gate -> publish."""

    def __init__(
        self,
        search: SearchAdapter,
        llm: LLMAdapter,
        publisher: NoteApiAdapter,
        cfg: GateConfig | None = None,
        max_revise: int = 2,
    ):
        self.search = search
        self.llm = llm
        self.publisher = publisher
        self.cfg = cfg or GateConfig()
        self.max_revise = max_revise

    def run(
        self,
        topic: str,
        sponsored: bool = False,
        approve=None,
        dry_run: bool = True,
    ) -> RunRecord:
        sources = self.search.search(topic)
        outline = self.llm.outline(topic, sources)
        draft = self.llm.write(topic, outline, sources)
        record = RunRecord(topic=topic, sources=sources, outline=outline, draft=draft)

        result = run_gate(draft, sources, sponsored=sponsored, cfg=self.cfg)
        record.gates.append(result)
        for _ in range(self.max_revise):
            if result.ok:
                break
            draft = self.llm.revise(draft, result.reasons)
            result = run_gate(draft, sources, sponsored=sponsored, cfg=self.cfg)
            record.gates.append(result)
        record.draft = draft

        if not result.ok:
            # A failing gate is a hard stop, never a warning that publishing ignores.
            return record

        # Human-in-the-loop boundary: the last step that spends the client's name.
        if approve is not None:
            if not approve(draft):
                return record
            record.approved_by = "human"
        else:
            record.approved_by = "skipped(dry_run)"

        if dry_run:
            record.published = self.publisher.publish(draft, dry_run=True)
        elif record.approved_by == "human":
            record.published = self.publisher.publish(draft, dry_run=False)
        return record
