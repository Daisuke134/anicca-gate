# note-pipeline-harness — ワークフロー自動化＋公開前ハーネスの最小実装

note 記事の「リサーチ → 構成 → 執筆 → 校正（T&M）→ 公開前ゲート → 人の承認 → 公開」を自動化するための、依存なし・Python 3.10+ のサンプル実装です。
モデル呼び出し（LLM）と検索（Search）と公開（note API）は **アダプタで分離**してあり、`FakeLLM` を使えばネットワーク無しでハーネス（制御・安全機構）だけを検証できます。

```
topic
  └─ SearchAdapter.search()           一次情報の取得（出所URLを持つ Source のみ）
       └─ LLMAdapter.outline()        構成案
            └─ LLMAdapter.write()     本文 + claims（数字と出所の対応表）
                 └─ guard.run_gate()  ← ここがハーネス本体
                      ├─ 形（タイトル/リード/本文長/重複文）
                      ├─ 出所（数字は claims 経由で実在 Source に紐づくこと）
                      ├─ 表記（スポンサード時は PR 表記必須）
                      └─ 表現（禁止語・スコア）
                 └─ LLMAdapter.revise() 不合格理由を渡して最大2回だけ再生成
                      └─ approve(draft)  ← Human-in-the-loop の境界（公開の直前）
                           └─ NoteApiAdapter.publish(dry_run=True)
```

## 設計の要点

1. **数字は出所とセットでしか通さない** — 本文中の数値を正規表現で拾い、`claims`（主張→出所URL）に無い数値は `unsourced_number` として落とします。出所URLは実際に取得した `Source` に含まれるものだけ有効です。
2. **スポンサード時は PR 表記が無いと公開不可** — `missing_disclosure` は再生成ループで修正対象になります。
3. **禁止語はスコアに落とす** — 「革新的」「業界初」「誰でも簡単に」等を含むと減点し、閾値（既定80）未満は公開しません。
4. **公開は人が押す** — ゲートが通っても `approve` が偽なら公開しません。`dry_run=True` が既定で、実公開には別途 note API のトークン配線が必要です（`NoteApiAdapter` に実装ポイントを明示）。
5. **失敗理由を残す** — `RunRecord.gates` に各回の判定（ok / score / reasons）を残すので、どこで止まったかを後から説明できます。

## 使い方

```bash
python -m note_pipeline.cli --auto-approve            # dry-run で公開ペイロードの sha256 を確認
python -m note_pipeline.cli --sponsored                # PR 表記が無い場合の挙動を確認
python -m pytest -q                                    # ハーネスのテスト
```

## テスト（このリポジトリで実行済み）

```
$ python -m pytest -q
.......                                                                  [100%]
7 passed in 0.13s
```

| テスト | 確かめていること |
| --- | --- |
| clean draft passes | 正常な原稿はゲートを通る |
| unsourced number blocks | 出所のない「120社」が公開を止める |
| claim must point to known source | 未知URLの主張を弾く |
| sponsored requires disclosure | PR表記なしは公開不可 |
| banned phrase lowers score | 禁止語でスコアが閾値未満になる |
| never publishes when gate fails | 直せないモデルでは公開されない |
| human gate is the only way | 承認が無ければ公開されない／承認時のみ dry-run 公開 |

dry-run の出力例:

```json
{"status": "dry_run", "url": null, "bytes": 1203,
 "sha256": "44a8d892c9862a7533ade294fa6c49bfac6ea92982c8619865c5939b80042745"}
```

## 本番へ差し替える箇所

- `LLMAdapter`: Claude / OpenAI のクライアントに差し替え（`outline` / `write` / `revise` の3メソッドのみ）
- `SearchAdapter`: 一次情報の取得（社内ナレッジ、RSS、検索API）に差し替え。**出所URLを必ず保持**
- `NoteApiAdapter.publish`: note の公式API連携。`dry_run=False` の分岐に実装する
- 記事の型（比較記事・体験記事・用語解説など）ごとに `GateConfig` と禁止語リストを分ける

## ライセンス

MIT
