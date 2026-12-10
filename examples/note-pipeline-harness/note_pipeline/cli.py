from __future__ import annotations

import argparse
import json
import pathlib
import sys

from .adapters import FakeLLM, NoteApiAdapter, SearchAdapter
from .models import Claim, Draft, Source
from .pipeline import Pipeline


def _demo_draft(sources: list[Source]) -> Draft:
    src = sources[0].url
    body = (
        "生成AIのAPIを業務に組み込むとき、最初に決めるのは「どこまで自動で流すか」です。"
        "私のチームでは、調査・構成・執筆・校正までは自動化し、公開だけは人が押す形にしています。\n\n"
        "理由は単純で、誤りが混じった文章が公開された時点で、直すコストより謝るコストのほうが高いからです。"
        "そこで公開前の判定をコードに持たせ、数字の出所・禁止表現・PR表記の3点を機械で確認しています。"
        "この判定を通らない原稿は公開ボタンに到達しません。\n\n"
        "運用を回して分かったのは、原稿の質より先に「止め方」を設計したほうが、結果的に速いという点でした。"
        "止まる場所が決まっていると、どこを自動化しても安全だと説明できるからです。"
        "次は、この判定基準を記事の種類ごとに分ける予定です。"
    )
    return Draft(
        title="note自動化で最初に決めるのは「止め方」",
        lead="調査から公開までを自動化するとき、品質より先に設計すべきは停止条件です。公開前ゲートの作り方を整理します。",
        body=body,
        claims=[Claim(text="公開前ゲートで数字の出所・禁止表現・PR表記の3点を確認", source_url=src)],
        tags=["生成AI", "業務自動化", "note"],
        disclosure=None,
    )


def build_demo() -> Pipeline:
    sources = [
        Source(
            title="サンプル一次情報",
            url="https://example.com/primary-source",
            fetched_at="2026-12-10",
            excerpt="公開前チェックの運用例",
        )
    ]
    search = SearchAdapter(corpus={"note自動化": sources})
    return Pipeline(search=search, llm=FakeLLM(_demo_draft(sources)), publisher=NoteApiAdapter())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="note automation harness (dry-run demo)")
    parser.add_argument("--topic", default="note自動化")
    parser.add_argument("--sponsored", action="store_true")
    parser.add_argument("--auto-approve", action="store_true", help="dry-run only")
    parser.add_argument("--out", default="out/draft.md")
    args = parser.parse_args(argv)

    pipeline = build_demo()
    approve = (lambda _d: True) if args.auto_approve else (lambda _d: False)
    record = pipeline.run(args.topic, sponsored=args.sponsored, approve=approve, dry_run=True)

    out = {
        "topic": record.topic,
        "sources": [s.url for s in record.sources],
        "gates": [g.as_dict() for g in record.gates],
        "approved_by": record.approved_by,
        "published": record.published,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))

    if record.published:
        path = pathlib.Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(record.draft.to_markdown(), encoding="utf-8")
        print(f"wrote {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
