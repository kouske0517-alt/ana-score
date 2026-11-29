# ANA SCOPE

期待値（AI勝率 × 単勝オッズ > 1.3）で「穴から入って妙味が取れるレース」だけを厳選する JRA 予想支援ツール。
仕様は [docs/spec.md](docs/spec.md)、数値パラメータは [config/rules.yaml](config/rules.yaml)。

```bash
pip install -r requirements.txt                                       # 初回のみ
python -m anascope collect --date 20261129 --venue 東京 --race 11 12   # 取得＋品質チェック
python -m anascope evaluate 202605050812                              # 手順1〜8で1レースを評価してレポート
python -m anascope settle --date 2026-11-29                           # 結果を取り込み、記録と回収率を更新
python -m anascope backtest --report                                  # 終了済みレースの検証結果
python -m anascope site                                               # スマホ画面を site/ に書き出す
python -m anascope auto --dry-run                                     # 自動実行で今評価されるレースを表示
python -m anascope rules                                              # 補正ルールの一覧とチェック（--on/--off ID で切り替え）
python -m anascope post 202605050812                                  # 発信用テキスト（--short で X 向けだけ）
python -m pytest -q                                                    # テスト
```

## 進捗
- [x] 段階0 仕様・データ構造
- [x] 段階1 取得（出馬表・馬柱・オッズ時刻つき・全戦歴・結果）と品質ゲート
- [x] 段階2 計算部（勝率正規化・複勝率・期待値・買いライン・穴上限・穴スコア・判定）
- [x] 段階3 予想手順（能力評価・枠・血統・バイアス・展開・印・買い目）
- [x] 段階4 記録と成績（精算・回収率・バックテスト）
- [x] 段階5 スマホ画面（成績・レース一覧・レース詳細。GitHub Pages で公開）
- [x] 段階6 自動実行（GitHub Actions：発走前に評価 → 夕方に結果取り込み → 画面を更新）
- [x] 段階7 ルール追加（config/custom_rules/ に条件＋補正。オン/オフ・出典つき）
- [x] 段階8 発信（X 向け・note 向けの文章を作成。人気順位・購入金額なし。スマホ画面からコピー）

## スマホ画面

`data/evaluations/` の評価と `data/records/` の成績から、スマホ向けの HTML を `site/` に書き出す。

- トップ：成績（実戦・バックテストの回収率と的中率）、日付ごとのレース一覧（判定・穴スコア・本命・結果）
- レース詳細：結論 → 印 → 根拠 → 不安点 → 買いライン → 買い方。同じレースを何度か評価した場合は評価履歴から過去の版も見られる

`main` に push すると GitHub Actions がテスト → 画面の書き出し → GitHub Pages への公開まで行う。
初回だけ GitHub のリポジトリ設定で **Settings → Pages → Source を「GitHub Actions」** にしておく。
公開先：https://kouske0517-alt.github.io/ana-score/

## 自動実行

`.github/workflows/auto.yml` が GitHub 上で自動的に動く（PCを開いていなくてよい）。

| いつ（日本時間） | 何をする |
|---|---|
| 9:00〜16:59 の10分おき | 発走5〜30分前の対象レース（既定は各場の11R・12R）を評価して保存 |
| 17:43 | その日に評価したレースの結果・払戻を取り込み、回収率を更新 |

データが増えたら自動でコミットし、スマホ画面も作り直す。開催のない日は出馬表一覧を見るだけで終わる。
対象レース・時間帯は `config/rules.yaml` の `auto` で変更できる。
手動で動かすときは GitHub の **Actions → 自動実行 → Run workflow**（`dry-run` なら評価せず対象レースの表示だけ）。

GitHub の定期実行は混雑時に数分〜十数分遅れることがある。そのため評価の時間帯を25分と広めに取っている。

## 補正ルールの追加

動画や振り返りで見つけた「こういう馬は評価を補正する」を、コードを触らずに足せる。

1. `config/custom_rules/_example.yaml` をコピーして、別の名前（例 `first_dirt.yaml`）で保存
2. `title`・`source`（動画URL・振り返りレースID。必須）・`when`（条件）・`effect`（補正）を書き換える
3. `python -m anascope rules` で書き間違いがないか確認（GitHub のブラウザ画面で追加・編集してもよい）

- 止めたいときは `enabled: false`（または `python -m anascope rules --off ID`）。ファイルは残るので戻せる
- 補正が効いた馬は、レポートとスマホ画面の「根拠」に「補正ルール：…」と出る
- 能力評価はオッズを使わない決まりなので、人気・オッズを条件にしたルールはエラーになる

## 発信

評価したレースごとに、発信用の文章を2種類作る。スマホ画面の各レースの一番下「発信用」から、ボタン1つでコピーできる。

- X 向け：判定・本命・期待値馬・危険な人気馬・買い目。全角140字以内に収める（長いときは買い目を「ほか」で省略）
- note・ブログ向け：結論 → 印 → 根拠 → 不安点 → 買いライン → 買い方

仕様どおり、人気順位と購入金額は入れない（入っていたらテストで落ちる）。投稿そのものは自動ではしない。
