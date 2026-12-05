# audit-replay-pack (np-GSE167308-AH)

framework: audit-framework-v1.1 (引擎/管线/sync 语义冻结点, git tag 于本仓)

跨机重放证据仓 (§7 底座多样性, 施工图 B)。由 `replay_pack_sync.sh` 从审计树自动生成, **勿手改**。
内容: 数据 (GEO 公开) + typed 钉 + 双槽裁决 + 引擎 (stdlib, sha256 钉) + 生产管线 (scrub 版) + toolchain.lock。
CI: 周频 + 手动跨机重放; 月度全量重算 (QC→DEG→对钉); 签名均落 `machine-log` 分支。
**自行验证**: fork 本仓 → Actions → `cross-machine-replay` / `monthly-recompute` → Run workflow。
