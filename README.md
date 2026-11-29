# ANA SCOPE

期待値（AI勝率 × 単勝オッズ > 1.3）で「穴から入って妙味が取れるレース」だけを厳選する JRA 予想支援ツール。
仕様は [docs/spec.md](docs/spec.md)、数値パラメータは [config/rules.yaml](config/rules.yaml)。

```bash
python -m anascope collect --date 20261129 --venue 東京 --race 11 12   # 取得＋品質チェック
python -m anascope evaluate 202605050812                              # 手順1〜8で1レースを評価してレポート
python -m anascope settle --date 2026-11-29                           # 結果を取り込み、記録と回収率を更新
python -m anascope backtest --report                                  # 終了済みレースの検証結果
python -m pytest -q                                                    # テスト
```

## 進捗
- [x] 段階0 仕様・データ構造
- [x] 段階1 取得（出馬表・馬柱・オッズ時刻つき・全戦歴・結果）と品質ゲート
- [x] 段階2 計算部（勝率正規化・複勝率・期待値・買いライン・穴上限・穴スコア・判定）
- [x] 段階3 予想手順（能力評価・枠・血統・バイアス・展開・印・買い目）
- [x] 段階4 記録と成績（精算・回収率・バックテスト）
- [ ] 段階5 スマホ画面
- [ ] 段階6 自動実行
- [ ] 段階7 ルール追加
- [ ] 段階8 発信
