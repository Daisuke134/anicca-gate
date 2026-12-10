from __future__ import annotations

from note_pipeline.adapters import FakeLLM, NoteApiAdapter, SearchAdapter
from note_pipeline.guard import run_gate
from note_pipeline.models import Claim, Draft, Source
from note_pipeline.pipeline import Pipeline

SRC = Source(title="一次情報", url="https://example.com/a", fetched_at="2026-12-10")
BODY = "".join(
    [
        "公開前ゲートは原稿の品質を人の目だけに委ねないための仕組みです。",
        "数字には必ず出所を紐づけ、出所のない数字は本文から落とします。",
        "禁止表現の一覧は設定ファイルではなくコードとして管理しています。",
        "PR表記が必要な案件では、表記が無い限り公開処理に進みません。",
        "校正はモデルに任せますが、最終判断は人が行います。",
        "公開ボタンを押す権限は、運用担当の一人だけに絞っています。",
        "失敗したときにどこで止まったかが分かるよう、判定理由を記録します。",
        "同じ指摘が繰り返される場合は、プロンプトではなくルールを直します。",
        "記事の型は種類ごとに分け、型ごとに必要な確認項目を変えています。",
        "運用が安定してから、公開までの時間を短縮する改善に入ります。",
        "読者にとって価値のある情報だけを残すため、冗長な段落は削ります。",
        "この設計はブログにもメール配信にもそのまま流用できます。",
    ]
)


def draft(**kw) -> Draft:
    base = dict(
        title="テスト記事のタイトル",
        lead="検証用のリード文です。公開前ゲートの挙動を確かめるために十分な長さを持たせています。",
        body=BODY,
        claims=[Claim(text="検証用の事実", source_url=SRC.url)],
        tags=["test"],
        disclosure=None,
    )
    base.update(kw)
    return Draft(**base)


def test_clean_draft_passes():
    result = run_gate(draft(), [SRC])
    assert result.ok, result.reasons


def test_unsourced_number_blocks_publication():
    body = BODY + "導入企業は120社を超えました。"
    result = run_gate(draft(body=body), [SRC])
    assert not result.ok
    assert any(r.startswith("unsourced_number: 120") for r in result.reasons)


def test_claim_must_point_to_a_known_source():
    d = draft(claims=[Claim(text="外部の主張", source_url="https://unknown.example/x")])
    result = run_gate(d, [SRC])
    assert not result.ok
    assert any(r.startswith("unsourced_claim") for r in result.reasons)


def test_sponsored_draft_requires_disclosure():
    result = run_gate(draft(), [SRC], sponsored=True)
    assert not result.ok
    assert "missing_disclosure" in result.reasons


def test_banned_phrase_lowers_score_and_is_reported():
    body = BODY + "この方法は業界初の革新的な手法で、誰でも簡単に再現できます。"
    result = run_gate(draft(body=body), [SRC])
    assert result.score < 80
    assert any(r.startswith("banned_phrase") for r in result.reasons)
    assert not result.ok


def test_pipeline_never_publishes_when_gate_fails():
    bad = draft(claims=[], body=BODY + "導入企業は120社です。")
    llm = FakeLLM(bad)
    llm.revise = lambda d, reasons: d  # a model that cannot fix its own draft
    pipe = Pipeline(SearchAdapter({"t": [SRC]}), llm, NoteApiAdapter())
    record = pipe.run("t", approve=lambda _d: True, dry_run=True)
    assert record.published is None
    assert not record.gates[-1].ok


def test_human_gate_is_the_only_way_to_publish():
    llm = FakeLLM(draft())
    pipe = Pipeline(SearchAdapter({"t": [SRC]}), llm, NoteApiAdapter())
    rejected = pipe.run("t", approve=lambda _d: False, dry_run=True)
    assert rejected.published is None and rejected.approved_by is None

    approved = pipe.run("t", approve=lambda _d: True, dry_run=True)
    assert approved.published["status"] == "dry_run"
    assert approved.published["bytes"] > 0
    assert approved.approved_by == "human"
