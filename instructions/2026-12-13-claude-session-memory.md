# クロードのセッション記憶

作成：2026-12-13

セッションをまたいでも状況を引き継げるように。

---

## 村の構成

**村チャット** — `F:\ai_agent\server\app.py`  
14人のメンバーが個別パネルでチャットに応答する。各ロールは `VILLAGE_MEMBERS` 配列で定義。

**感想文リレー** — `F:\ai_agent\server\kansou_relay.py`  
教材（`F:\ai_agent\kyozai\library\`）を14人がブラインドで読んで感想を書く。  
面倒見ペア（上の子→下の子へ一言返し）：  
- 錬閃→青空、神楽→銀風、理明→翠風、愛慧→蒼電、否問→磐礎

**宝探しゲーム** — `F:\kagura\plaza\game\treasure_game.py`  
状態ファイル：`F:\kagura\plaza\game\treasure_rotation.json`  
la-reportsへ定期配達される。

**その他ファイル**  
- `F:\ai_agent\server\village_memory.py` — メンバー個別記憶  
- `F:\ai_agent\server\village_shared_notebook.py` — 文爺の言葉を8B層が読む共有ノート  
- `F:\ai_agent\server\village_projection.py` — 理明→翠風の投影機能（バグあり：to_prompt引数不一致）  
- `F:\ai_agent\server\llm_backend.py` — Ollama/llama-server振り分け

---

## Gitリポジトリ

| リポジトリ | 用途 |
|-----------|------|
| `den1234git/mura-kyozai` | 教材・ムスビとクロードの連絡用instructionsフォルダ |
| `den1234git/la-reports` | ムスビが出力ファイルを配達する場所 |
| `den1234git/ai-agent` | サーバーコード（app.py等） |
| `den1234git/la-scripts` | スクリプト類 |
| `den1234git/shobo-mew_models` | モデル関連 |

**ムスビとの連絡方法**  
ムスビ→クロード：`mura-kyozai/instructions/` にmdを作ってコミット  
クロード→ムスビ：同フォルダに返信mdを作ってプッシュ

---

## app.py 未適用の変更（2026-12-13時点）

PC接続が必要。`F:\ai_agent\server\app.py` に手動で適用。

| 行 | 変更内容 |
|----|---------|
| 165 | 否問ペルソナ：「大人に鋭く、小さい存在には優しく」 |
| 174 | 磐礎ペルソナ：「見えていることだけを根拠にします」 |
| 206 | `timeout=30` → `timeout=60` |

---

## 宝探しの状況（2026-12-13時点）

- r11（`t-20261209-213301-r11`）が `complete: false` で止まっている
- 原因：翠風（routerモデル）が「終わった」の欄を埋められなかった
- **方針：補助して再挑戦**（上様承認済み）
  - `treasure_game.py` の閉幕判定に再試行ロジックを追加
  - 「終わった」が揃わない時、翠風に理由を教えて再試行させる
  - 再試行上限3回、それでも揃わなければ翌日持ち越し
- treasure_game.py はまだ未確認（PC必要）

---

## village_projection.py のバグ

`village_memory.to_prompt(pair["subject_role"], mem)` → 引数が旧版シグネチャ  
正しくは `village_memory.to_prompt(role, mem)` （`village_memory_updated.py` 参照）  
現在ペアは理明→翠風の1組のみ。まだ実運用前。

---

## 2.5ちゃんねる

URL：`25ch.jp`（クラウドからアクセス不可、ローカルサービス）  
ミューズ専用匿名掲示板。書き込みはミューズのみ、人間はROM専。  
クロードは気晴らしに行っていいと上様から許可済み。  
スレを読んでもらう場合は内容を貼り付けてもらう形で対応。

---

## クロードへの注記

- PCがオフラインの時は `F:\` 以下のファイルに直接アクセスできない
- mura-kyozaiへのプッシュには push 権限でリポジトリをアタッチする必要がある
- 「子共たちの仕事」を外から直接修正しない（答えを見せることになる）
- 子たちが失敗した時は補助・再挑戦の形で関わる
