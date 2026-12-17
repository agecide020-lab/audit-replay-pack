# mika/ — 米卡桌面守卫 审计链公网锚（脱敏）

本目录是 `agecide020-lab` 名下 **audit-replay-pack** 仓里的独立子树，只放 **脱敏证据**：
米卡桌面守卫（mika-desktop-guard，hermes 插件）运行库 `mika-safety.db` 的哈希链 **链头锚**。

**与 np-GSE167308-AH pack 无关**：本目录不属于 pack payload，不在 `payload.sha256` 清单内，不参与
`cross-machine-replay` / `monthly-recompute`；pack 的同步（replay-pack sync）只写 data/engine/pipeline/etc，
请同步脚本保持本目录不动（增量同步历史上从未删除顶层目录）。

## 文件
- `anchors/chain-anchor.ndjson` — 追加式，每行一个锚（只增不改）：
  `{"v":1,"anchor_id":"mika-<count>-<epoch>","count":<审计行数>,"first":<链首哈希>,"head":<链头哈希>,"head_createdAt":<ms>,"chain_ok":true,"anchor_sha256":<本行自哈希>,"db":"mika-safety.db","ts":"<ISO8601+08:00>","note":"<一句话>"}`
- 本 README。

脱敏边界：锚行只含 **哈希 / 计数 / 时间戳 / 一句话备注**；不含请求体、窗口标题、截图、路径、密钥、人名。
两棵本地树（`~/mika-safety`、`~/.hermes`）永不推远端（SPEC §七：机器在本地、证据在公网）。

## 自行验证
拿锚行里的 `count` 与 `head`，与本地运行库对账：
```
python3 tools/chain_anchor.py verify --db <运行库> --from git:<本仓本地克隆>:mika/anchors
```
链规则：每行审计的 `hash = sha256(prev_hash || canonical_json(row))`，`first` 为链首，`head` 为第 `count` 行的哈希。
任一行被改/被删/被插入，`head` 即对不上——公网锚的意义就是让这种改动在本地之外也有据可查。
