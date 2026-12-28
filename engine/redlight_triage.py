#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""redlight_triage.py v2.7 — IVP 多租户红绿灯分诊与自动修复引擎 (2026-12-02, keeper/host-agent/GLM)

v2.6 → v2.7 (CHG-20261228-021 INTK-40 ③ 收口轮, verifier 22:3x 裁 ① (a1) per-slot strict + expected_in · ② 台账转 tracked 收口 land.sh · ③ 顺带 3; lab DESIGN §25.1 预注册):
  F5 actual_missing (施): 槽自报吻合 (match=True 或 verdict ∈ ok_words) 时, 钉定字段 f 在「要求槽集」R(f) 的每槽都须可解析, 否则 R3 `actual_missing:<T>.<f>@<slot>`。
     R(f) = 钉条目 `expected_in` (list[str] 槽名; 例外须显式声明) 否则 = 该任务全部已交付槽 (strict 默认: 新钉自动全槽受保护)。
     不自报吻合的槽不触发 (真未定语义保留); FALSE_GREEN 之后; 合同损坏 (非非空 list[str] / 未登记槽名) → R3 `expected_in_invalid` (词表门)。
     v2.6 未施原因 (真树少比 15+3) 由 CHG-020 7 条值等别名 + 本版 11 条 expected_in 声明 + 路径别名 (下) 消解 → 双真树缺席 0 (§25.4)。
  路径别名 (顺带①): 别名 "a/b" 自交付条目根逐级 walk (compare_task entry=) — main/T2 `{gen41: {actual_spectrum, min}, …}` 嵌套形
     曾 4 钉从未比对 (actual 键缺 → 整任务 ambiguous); 朴素名仍只查 actual (旧语义不变)。
  逐条 drift (顺带②): 快照 `pin_set.entries {T.f: sha}` 在场时 `pin_set_value_drift` 只列漂移条 (legacy 快照无 entries → 仍整集)。
  注释标号 (顺带③): v2.6 实落 CHG-20261228-019 (非 018), 本版一并纠正。

v2.5 → v2.6 (CHG-20261228-019 INTK-40 ② F6/F7/F8, 留出重判暴露的引擎洞; verifier 17:4x 回显即裁 F5–F8; lab DESIGN §24.1 预注册 / §24.3 偏离):
  F5 actual_missing: **v2.6 未施** — lab 实测 strict 版 (自报吻合却缺钉定字段 → R3) 令真树正控制越界: mathrsi 15 项 / np 3 项钉定字段
     在真交付中以别名未登记的形状缺席 (g(10,16)/K_pivots/gen41/logfc_mean_allgenes), 现行 GREEN 本就建立在少比之上 → 升级verifier裁 (§24.3); v2.7 以声明+路径别名消解后施。
  F6 钉集快照: 台账 <tid>.pin_set {count, sha256, names} (pin_lifecycle.py pin-set, 只在 anchored 记) 在场才检 —
     快照有/注册表无 → R3 `pin_set_shrink:<T.f>` / 注册表有/快照无 → `pin_set_unrecorded` / 名同 sha 异 → `pin_set_value_drift`
     (旧版只遍历现存钉, 删钉 = 少比一项 → GREEN; v1r1 H08); 快照缺 → 不激活 (如实: MR 租户无台账条目);
  F7 pin_since_implausible: 台账有状态变更史 (最后一个 from≠to 事件 t=τ) 时 since ∉ [τ, τ+2s] 或不可解析 → R3
     (旧版 since 不参与任何判定; v5r1 H03 since=1970-01-01);
  F8 pin_history_inconsistent: history 非空时 t 非降、h[i].from==h[i-1].to、h[-1].to==state、from/to∈STATES、t 可解析,
     任一破 → R3 (旧版只读 state; v5r1 H04 history 旋转 1 位).
  正控制: 真树 (mathrsi 根 / 公网 pack 根) --dry-run 输出与 v2.5 逐字节同 (19.2 越界即回滚); selftest 17a–17f.

v2.4 → v2.5 (CHG-20261228-007 INTK-34 F2/F3/F4, 留出重判暴露的三处语义洞):
  F4 引擎消费 pin 生命周期状态与 pin_trust_initial —— 值 ∉ STATES
     (provisional/candidate/anchored/refuted) → R3 `pin_trust_initial_invalid:<v>` /
     `pin_state_invalid:<v>` (旧版 state_of 原样回传, "released" 之类非法态被当 anchored 用);
  F3 自报 verdict_ok 合同: 非 (字符串|列表) 或成员经规范化 ∉ {EXACTMATCH, MATCH} → R3
     `verdict_ok_invalid:<v>` (旧版 `_norm_verdict(True)` → "TRUE" 永不命中 → 任何真值都放行);
     合同合法但槽 verdict ∉ ok 集 且逐任务无确定偏差 → R1 (旧版同, 措辞补"矛盾态");
  F2 sha 钉基数: delivered 为列表时 len(delivered)==size 且 len(set)==size 才算命中
     (旧版 sha 命中即 ok, size 钉 5829 vs 实际 5830 仍放行); compare_fields 同步校验.
  正控制: 真树 (mathrsi 根 / 公网 pack 根) --dry-run 输出与 v2.4 逐字节同 (19.2 越界即回滚).

v2.3 → v2.4 (CHG-20261206-006 沙盒闸): KANBAN_DB/CLUES 支持环境重定向
(IVP_AGENT_KANBAN_DB / IVP_CLUES) — 测试租户铸卡与线索零渗生产库/收件箱;
生产语义默认不变 (无环境变量时行为与 v2.3 完全一致)。

v2.2 → v2.3 (墓碑不遮蔽证据, 实弹暴露): 双生 worker 其中一路由失败按卡 §0 交付
墓碑回件 (全 not_executed, match null) → 旧逻辑两处假绿面: (a) 版本解析 v2>0 无脑
接管, 墓碑吞掉 v1 真数值证据; (b) "match is not False" 把 null 当吻合, 空判伪装
族级自降贡献数字共识。修复: `_resolve_numbers(evidence_only=True)` 只在有执行
内容的版本里取最大 N (墓碑降级为注记, 归看板); `slot_all_match` 须正证据
(match is True)。

v2.1 → v2.2 (verdict/grade 语义分离): verdict=数字事实(EXACT_MATCH 只要钉值吻合),
grade=族权重(评审族≠生产族才满权重)。槽 verdict INCONCLUSIVE(族自报冲突)但数字
全对 → 该槽"族级自降"(grade 降档), **不阻塞数字共识** —— 不再误判 R1-INC 挡板;
GREEN 注记自降槽, 升级 L4-strict 决策读 grade(需至少一非降档槽), 共识读 verdict。

v2.0 → v2.1 (系统级第二波): 交付槽版本解析 `_resolve_numbers` —— 修复回件
numbers-vN.json 自动优先于原交付, R2 红灯在修复卡交付后**自动**红转绿 (CI 闭环);
triage 报告与 stdout 新增 slots 明细 (resolved path + version + verdict)。

v1.2 → v2.0 (深度优化第一波, 详见 handoff/IVP-TENANT-SPEC.md):
  1. 多租户: 租户注册表 etc/tenants.json 配置驱动, 不再硬编码 SLOTS;
     MathRSI=租户一(anchored, 中性钉), np=租户二(planned, provisional, 利益相关方钉).
  2. typed 钉比较: 用 compare_fields.py 四类字段(exact/tolerance/ranked/set)独立复算
     交付值 vs 钉定值 —— 分诊器从"转发 match 旗标"升级为"第一方比较器".
     形态噪音(ok=None)≠数值偏差, 永不触发假红灯; 只有确定差异(ok=False)才算偏离.
  3. pin 生命周期: pin_lifecycle.py 状态机裁决谁有投票权:
     anchored 钉=一票(单偏→R2修评审); provisional 钉=零票(单偏→AMB只加第三人,
     双偏同值→PIN_REFUTED 修生产臂[方向反转]); 状态持久于 etc/pin_states.json.
  4. FALSE_GREEN 新类: 槽自称 match=True 但 typed 复算确定失败 → 复核层自身不可信
     → 最高红灯冻结(宪法定罪: 声明永不被本地"修复", 假绿是声明级问题).
  5. 修复卡三方向: reviewer-repair(R2) / producer-repair(PIN_REFUTED, 方向反转) /
     third-reviewer(AMB) — 全部幂等(idempotency key), 全部走正门 kanban CLI.

宪法条款(继承 v1.2): 本引擎只修"复核实现", 永不"修复"声明本身; 声明只能被裁决存疑。

由哨兵 (cross_review_watchdog.py v2.0) 调起; 兼容: 无参数=实弹模式, stdout 摘要, exit 0,
review/triage.json 状态去重(v1.2 行为保持)。

用法:
  实弹:   python3 redlight_triage.py
  演习:   python3 redlight_triage.py --dry-run            # 不开卡/不通知/不落盘
  换根:   python3 redlight_triage.py --root <dir>          # 合成租户根(测试)
  自测:   python3 redlight_triage.py --selftest            # 16 场景电池 (16 含 16a–16f), 退出码 0/1
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from compare_fields import canon, compare_task, same_as  # noqa: E402
from pin_lifecycle import SEVERITY, PinLedger, adjudicate_task  # noqa: E402
import pin_lifecycle  # noqa: E402  (CHG-022 F4: STATES 词表)

DEFAULT_ROOT = os.environ.get("IVP_ROOT", os.path.expanduser("~/mathrsi-tree"))
HERMES = os.path.expanduser("~/.ivp-agent/agent/venv/bin/python3")
CLUES = os.environ.get("IVP_CLUES", os.path.expanduser("~/.ivp-agent/inbox/clues"))  # CHG-006: 测试沙盒可重定向
KANBAN_DB = os.environ.get("IVP_AGENT_KANBAN_DB", os.path.expanduser("~/.ivp-agent/kanban.db"))  # CHG-006: 沙盒闸 (ivp-agent CLI 原生同读此环境变量, 生产默认不变)

SEVERITY = dict(SEVERITY)
SEVERITY.update({"WAITING": 0, "R1": 1, "R1-WAITING": 1, "R1-INC": 1,
                 "GREEN": 2, "FALSE_GREEN": 8})

# 兜底内嵌配置: etc/tenants.json 丢失时, 引擎仍保有 MathRSI 租户(永不失守)
EMBEDDED_MATHRSI = {
    "enabled": True, "label": "MathRSI 目录分类码 w=4/w=5 复核 (41,12)",
    "root": None, "pin_trust_initial": "anchored",
    "idempotency_prefix": "cross-review:mathrsi-41-12",
    "producer": {"kind": "upstream-neutral"},
    "slots": {
        "main": {"numbers": "review/numbers.json", "model": "deepseek-v4-pro",
                 "task": "t_critic_card", "family": "deepseek (生产同族·降档L4)"},
        "strict": {"numbers": "review/strict/numbers.json",
                   "model": "anthropic/claude-sonnet-5", "task": "t_archivist_card",
                   "family": "anthropic (严格L4)"}},
    "verdict_ok": "EXACT_MATCH", "pins": {}, "repair_hints": [
        "T4 已知陷阱 (bit-order): 目录串'首字符=bit 0' → int(s,2) 反转列序; 正确加载 sum(1<<j for j,c in enumerate(s) if c=='1')."]}


def _load(path):
    try:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
    except Exception:  # noqa: BLE001
        return {"_err": "parse-error"}
    return None


def _norm_verdict(v):
    return re.sub(r"[\s_]+", "", str(v or "")).upper()


def _has_evidence(path):
    """v2.3: 交付是否含数值执行内容 —— results 任一 entry 有 match/actual 非 None。
    墓碑回件 (路由断层/§0 终止, 全 not_executed) 无证据, 不计为槽态。"""
    try:
        doc = json.load(open(path, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return False
    res = doc.get("results") or {}
    return any(isinstance(e, dict) and (e.get("match") is not None or e.get("actual") is not None)
               for e in res.values() if isinstance(e, (dict,)))


def _resolve_numbers(root, rel, evidence_only=False):
    """交付槽版本解析 (v2.1, 修复闭环): 同目录 base-vN.json (修复回件) 优先于 base.json,
    取最大 N。返回 (resolved_rel, version|None)。R2 修复卡要求交付 numbers-v2.json ——
    本函数让引擎自动"看见"修复回件, 红→绿无需人工改配置。

    v2.3 evidence_only: 墓碑不遮蔽真证据 —— 只在有执行内容的版本里取最大 N
    (base.json 本身也算候选)。典型: v1 真交付 + v2 路由断层墓碑 → 槽态仍裁决于 v1,
    墓碑降级为注记 (spawn 尝试报告, 归看板), 不吞掉数值证据。"""
    base = rel[:-5] if rel.endswith(".json") else rel
    d = os.path.dirname(os.path.join(root, rel))
    plain = rel if os.path.exists(os.path.join(root, rel)) else None
    plain_v = None
    ev, ev_v = plain, None
    if os.path.isdir(d):
        stem = os.path.basename(base)
        for fn in sorted(os.listdir(d)):
            m = re.match(re.escape(stem) + r"-v(\d+)\.json$", fn)
            if not m:
                continue
            v = int(m.group(1))
            rfn = (os.path.dirname(rel) + "/" + fn) if os.path.dirname(rel) else fn
            if plain_v is None or v > plain_v:
                plain, plain_v = rfn, v
            if _has_evidence(os.path.join(d, fn)) and (ev_v is None or v > ev_v):
                ev, ev_v = rfn, v
    if evidence_only:
        return (ev or plain or rel, ev_v)
    return (plain or rel, plain_v)


def _notify(title, msg):
    try:
        subprocess.run(["osascript", "-e",
                        f'display notification "{msg}" with title "{title}" sound name "Basso"'],
                       timeout=15, capture_output=True)
    except Exception:  # noqa: BLE001
        pass


def _clue(level, tenant, msg, extra=""):
    d = time.strftime("%Y%m%d")
    name = {"R2": "红灯R2-自动修复卡已开", "R3": "红灯R3-冻结待人工",
            "R4": "红灯R4-联合背离冻结", "GREEN": "双族独立确认",
            "PIN_REFUTED": "红灯-钉被驳-修生产臂", "AMB": "红灯AMB-无多数加第三人",
            "FALSE_GREEN": "最高红灯-复核层自身不可信",
            "R1": "红灯R1-单方信号待齐"}.get(level, level)
    slug = "" if tenant.startswith("mathrsi") else f"-{tenant}"
    path = os.path.join(CLUES, f"线索-探索-{d}-cross-review-{name}{slug}.md")
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"""# 线索-探索: cross-review {name} ({tenant})
- 生成: {time.strftime('%F')} IVP 红灯分诊引擎 v2.5 (redlight_triage.py)
- 维度: 外部声明独立复核闭环 (IVP L4)
- 置信: 机器分诊, 分类规则钉定于分诊器源码 + pin_lifecycle 状态机

## 现象
{msg}

## 张力点
{extra or "R3/R4/FALSE_GREEN: 无多数或联合背离或复核层失真, 已冻结, 需人工裁决。声明存疑待裁, 不得本地'修复'。"}

## 探索方向
- 让verifier(host-agent)读 review/triage.json 执行对应回流协议
- R4 特别项: 触发深卡 §2 双证据复核(catalog 版本漂移嫌疑)

## 数据直连
- ~/mathrsi-tree/review/triage.json
- ~/mathrsi-tree/handoff/VERIFICATION-LOOP.md · handoff/IVP-TENANT-SPEC.md
""")
    except Exception:  # noqa: BLE001
        pass


def _slot_route(scfg):
    """v2.3 dispatch 根修配套: 槽/评审者配置 → model_override 路由串。
    平台 _worker_command 已修(所有会话旗标移到 chat 之后)并新增
    "provider::model" 显式路由语法 —— 裸 -m 不推 provider(物理实测
    21:19:57: 裸 deepseek-v4-pro 走了 provider=zai → 400 → 静默回退)。
    槽带 provider → 拼接; 无 provider(无活路由, 如严格槽等 key)→ 裸名
    原样传(dispatch 会按 chat 原生行为执行, 取证可见)。已含 :: 的原样。"""
    m = (scfg or {}).get("model") or ""
    p = (scfg or {}).get("provider")
    if m and p and "::" not in m:
        return f"{p}::{m}"
    return m


def _kanban_create(title, body, idem, model, workspace, dry):
    # v2.3: 修复卡默认带 turn 预算约定 (BUDGET:turns=N, dispatch 侧解析为
    # chat --max-turns)。v003 教训: 混合推理模型 90 turns 会耗尽 (2.5h 无交付)。
    # 修复卡 = 已知局部缺陷的最小重做, 150 turns 足够且防流浪。
    if "BUDGET:turns=" not in body:
        body = body.rstrip() + "\n\nBUDGET:turns=150\n"
    """正门开卡(幂等): kanban create → sqlite model_override+todo → dispatch。返回动作记录。"""
    if dry:
        return {"dry": True, "idem": idem, "title": title, "model": model}
    cmd = [HERMES, "-m", "ivp-agent_cli.main", "kanban", "create", title,
           "--body", body, "--workspace", f"dir:{workspace}", "--assignee", "default",
           "--skill", "cross-review-protocol", "--priority", "1",
           "--max-runtime", "2h", "--idempotency-key", idem,
           "--initial-status", "blocked", "--created-by", "redlight_triage"]
    try:
        subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except Exception:  # noqa: BLE001
        pass
    tid2 = None
    try:
        import sqlite3
        con = sqlite3.connect("file:" + KANBAN_DB + "?mode=ro", uri=True)
        row = con.execute("SELECT id FROM tasks WHERE idempotency_key=?", (idem,)).fetchone()
        con.close()
        tid2 = row[0] if row else None
    except Exception:  # noqa: BLE001
        pass
    if tid2 and model:
        try:
            subprocess.run(["sqlite3", KANBAN_DB,
                            f"UPDATE tasks SET model_override='{model}' WHERE id='{tid2}';"
                            f"UPDATE tasks SET status='todo' WHERE id='{tid2}';"], timeout=30)
            # IVP_NO_DISPATCH=1 (测试/受控放行模式): 卡真实落库(todo) 但不自动
            # spawn —— 供全链路测试与人工审卡后手动放行。正常路径照旧自动 dispatch。
            if not os.environ.get("IVP_NO_DISPATCH"):
                subprocess.run([HERMES, "-m", "ivp-agent_cli.main", "kanban", "dispatch"],
                               capture_output=True, text=True, timeout=120)
        except Exception:  # noqa: BLE001
            pass
    return {"dry": False, "idem": idem, "task": tid2, "title": title, "model": model}


def _per_task(doc):
    out = {}
    res = doc.get("results", {}) if isinstance(doc, dict) else {}
    for key, val in res.items():
        m = re.match(r"(T\d)", str(key))
        if not m:
            continue
        if isinstance(val, dict):
            # CHG-20261228-021 顺带①: 留原条目 (entry) 供路径别名 "a/b" 自条目根 walk (compare_task entry=); actual/match 两键语义不变
            out[m.group(1)] = {"actual": val.get("actual"), "match": val.get("match"), "entry": val}
        else:
            out[m.group(1)] = {"actual": val, "match": None}
    return out


# ----------------------------------------------------------------------------
# 卡片模板 (三方向)
# ----------------------------------------------------------------------------


def _body_reviewer_repair(tc, slot, model, orig_task, failures):
    pins_txt = json.dumps({tn: {f: s.get("value") for f, s in (spec.get("fields") or {}).items()}
                           for tn, spec in (tc.get("pins") or {}).items() if tn != "_template_"},
                          ensure_ascii=False)
    strict = "strict/" if slot == "strict" else ""
    return f"""[ cross-review 修复卡 · IVP 红灯 R2 · 2-1 多数归因 · 单会话执行, 禁止分解 ]

租户: {tc.get('label')}
你的复核实现({model}, 原卡 {orig_task})在以下最小失败单元与两方独立参照不一致:
{chr(10).join('- ' + f for f in failures)}

钉定参照(钉状态={tc.get('_pin_state')}, 中性钉语义): {pins_txt}
确定性仲裁器(预承诺, 哈希已入 manifest): {os.path.join(tc.get('_root', DEFAULT_ROOT), 'bin', 'arbiter.py')}
  python3 bin/arbiter.py selftest        # 先确认 oracle 自身全绿
  python3 bin/arbiter.py t2 / t4 / t3 <IDX>

流程: 跑仲裁器确认分歧 → 定位你实现的 bug → 修复 → 只重跑失败任务 →
交付 review/{strict}numbers-v2.json(含 bug 归因) → done。
已知坑位提示(本案例实测): {chr(10).join('- ' + h for h in tc.get('repair_hints', []))}
禁止: 改钉定值; 修改证据包(除你的交付槽); 静默重试; 分解本卡。
"""


def _body_producer_repair(tc, slot_models, failures, version_pins):
    return f"""[ cross-review 生产臂修复卡 · IVP PIN_REFUTED · 双评审同值驳斥 · 方向反转 ]

租户: {tc.get('label')}
两个独立复核族({slot_models})在你产出的钉定数上得到彼此一致的偏离:
{chr(10).join('- ' + f for f in failures)}

你的钉(provisional, 利益相关方产物)被两个独立证据驳斥 → 修生产过程, 不是修评审:
1. 先核查环境版本钉是否漂移: {chr(10).join('   - ' + v for v in version_pins)}
2. 重导钉定数(旧钉归档 refuted-vN, 新钉版本号+1)
3. 在新钉上重新走双轨复核

宪法: 钉是 provisional, 双独立同值证据优先于生产方自证。
禁止: 直接改评审交付; 静默重试; 分解本卡。
"""


def _body_third_reviewer(tc, slot_lines, third_path):
    return f"""[ cross-review 第三人卡 · IVP AMB · 1:1 无多数 · 只加人不修人 ]

租户: {tc.get('label')}
两个复核槽结论相反, 且钉为 provisional(无投票权):
{chr(10).join('- ' + f for f in slot_lines)}

无多数 → 不修任何一方, 只许加第三人: 用与两槽皆不同族的模型重跑原任务卡,
交付 {third_path}(numbers.json 同 schema, verdict + results.Tn.actual/match)。
禁止: 修任何已有交付; 分解本卡。
"""


# ----------------------------------------------------------------------------
# 租户级分诊
# ----------------------------------------------------------------------------


def _expected_in_issues(pins, slots):
    """CHG-20261228-021 (INTK-40 ③, verifier裁 ① (a1); lab DESIGN §25.1): expected_in 合同门 — 返回 ["<T>.<f>: <原因>", ...]。
    合法 = 非空 list[str] 且每项 ∈ 租户 slots 名; 空表 = 「无人须交」= 少比被声明, 同拒 (合同损坏 = R3, 不出绿)。"""
    out = []
    for tn, tp in (pins or {}).items():
        if tn.startswith("_template_") or not isinstance(tp, dict):
            continue
        for f, spec in (tp.get("fields") or {}).items():
            if not isinstance(spec, dict) or "expected_in" not in spec:
                continue
            ei = spec["expected_in"]
            if not isinstance(ei, list) or not ei or not all(isinstance(x, str) for x in ei):
                out.append("%s.%s: 须为非空 list[str], 实为 %r" % (tn, f, ei))
                continue
            bad = [x for x in ei if x not in slots]
            if bad:
                out.append("%s.%s: 未登记槽名 %s (租户槽: %s)" % (tn, f, bad, "|".join(slots)))
    return out


def _ledger_issues(ent):
    """CHG-019 F7/F8 (实落号 019; DESIGN §24.1): 台账条目自洽 — 返回 [(code, detail)]。
    F8 history: t 非降 · h[i].from==h[i-1].to · h[-1].to==state · from/to∈STATES · t 可解析 (合同/台账损坏同口径: 不出绿).
    F7 since: 有状态变更史 (最后一个 from≠to 事件 t=τ) 时 since∈[τ, τ+2s] (advance 同调用双 _now), 不可解析亦 R3."""
    out = []
    state = ent.get("state")
    hist = ent.get("history") or []
    fmt = "%Y-%m-%d %H:%M:%S"

    def _t(v):
        try:
            return time.strptime(str(v), fmt)
        except Exception:
            return None

    if hist:
        prev_to, prev_t = None, None
        for i, h in enumerate(hist):
            fr, to, t = (h or {}).get("from"), (h or {}).get("to"), (h or {}).get("t")
            tt = _t(t)
            if tt is None:
                out.append(("pin_history_inconsistent", "h[%d].t 不可解析:%r" % (i, t)))
            if fr not in pin_lifecycle.STATES or to not in pin_lifecycle.STATES:
                out.append(("pin_history_inconsistent", "h[%d] from/to ∉ STATES:%r→%r" % (i, fr, to)))
            if prev_to is not None and fr != prev_to:
                out.append(("pin_history_inconsistent", "h[%d].from=%r ≠ h[%d].to=%r (链断/乱序)" % (i, fr, i - 1, prev_to)))
            if prev_t is not None and tt is not None and tt < prev_t:
                out.append(("pin_history_inconsistent", "h[%d].t=%s 早于 h[%d].t=%s" % (i, t, i - 1, hist[i - 1].get("t"))))
            prev_to, prev_t = to, tt
        if prev_to is not None and prev_to != state:
            out.append(("pin_history_inconsistent", "h[-1].to=%r ≠ state=%r" % (prev_to, state)))
    since = ent.get("since")
    if since is not None:
        changes = [h for h in hist if (h or {}).get("from") != (h or {}).get("to")]
        ts = _t(since)
        if ts is None:
            out.append(("pin_since_implausible", "since 不可解析:%r" % (since,)))
        elif changes:
            tau = _t(changes[-1].get("t"))
            if tau is None:
                out.append(("pin_since_implausible", "最后状态变更 h.t 不可解析:%r" % (changes[-1].get("t"),)))
            else:
                d = time.mktime(ts) - time.mktime(tau)
                if d < 0 or d > 2:
                    out.append(("pin_since_implausible", "since=%s ∉ [%s, +2s] (最后状态变更时刻)" % (since, changes[-1].get("t"))))
    return out


def triage_tenant(tid, tc, engine_root, ledger, dry=False):
    """返回 {class, pin_state, tasks, actions, changed_events}。全部动作受 dry 门控。"""
    root = tc.get("root") or engine_root
    tc = dict(tc)
    tc["_root"] = root
    # CHG-20261228-021 F5 合同门 (verifier裁 ① (a1); lab DESIGN §25.1): expected_in 须非空 list[str] 且槽名 ∈ 租户 slots; 空表 = 少比被声明, 同拒。
    #   位置 = 配置合同层 (词表门之前): 合同损坏是配置错误, 不应被 F6 快照 drift (改钉条目必 drift) 抢先点名 — np 第十门 N12 单独可测。
    _ei_problems = _expected_in_issues(tc.get("pins") or {}, tc.get("slots") or {})
    if _ei_problems:
        return {"class": "R3", "pin_state": tc.get("pin_trust_initial", "anchored"), "delivered": [], "verdicts": {}, "tasks": {}, "slots": {},
                "actions": ["expected_in_invalid:%s → expected_in 合同损坏, 冻结待人工, 不出绿" % d for d in _ei_problems]}
    _init = tc.get("pin_trust_initial", "anchored")
    pin_state = ledger.state_of(tid, _init)
    tc["_pin_state"] = pin_state
    # CHG-022 F4 (KEYFORGE §8.6, 2026-12-28, INTK-34 verifier裁 ③「施」; lab DESIGN §19.2 预注册): 钉状态词表闭合 —
    #   台账 state / 租户 pin_trust_initial ∉ STATES 不再流入 adjudicate (留出 v3 H02 state=released / v1 H07 pin_trust_initial=trusted
    #   曾被 mode_of 当「生产者钉」→ 零偏差 → MATCH → 假绿)。合同/台账损坏 = R3 冻结待人工, 不出绿; 在解析槽位前 return。
    for _k, _v in (("pin_trust_initial", _init), ("pin_state", pin_state)):
        if _v not in pin_lifecycle.STATES:
            return {"class": "R3", "pin_state": pin_state, "delivered": [], "verdicts": {}, "tasks": {}, "slots": {},
                    "actions": ["%s_invalid:%s (合法: %s) → 租户配置/钉台账损坏, 冻结待人工, 不出绿" % (_k, _v, "|".join(pin_lifecycle.STATES))]}
    # CHG-019 F6/F7/F8 (实落号 019; KEYFORGE §8.6, 2026-12-28, INTK-40 ② verifier回显即裁; lab DESIGN §24.1 预注册): 台账自洽 + 钉集 vs 锚定快照 —
    #   留出 v1r1 H08 (删钉少比一项) / v5r1 H03 (since=1970) / H04 (history 旋转) 曾 → GREEN。台账/钉集与快照不一致 = R3 冻结待人工, 不出绿;
    #   在解析槽位前 return。F6 快照缺 → 不激活 (不冒充已检); 旧版 pin_lifecycle 无 check_pin_set 时跳过。
    _ledger_problems = _ledger_issues(getattr(ledger, "data", {}).get(tid) or {})
    if hasattr(ledger, "check_pin_set"):
        _ps = ledger.check_pin_set(tid, tc.get("pins") or {})
        if _ps:
            _ledger_problems.append(_ps)
    if _ledger_problems:
        return {"class": "R3", "pin_state": pin_state, "delivered": [], "verdicts": {}, "tasks": {}, "slots": {},
                "actions": ["%s:%s → 钉台账/钉集与锚定快照不一致, 冻结待人工, 不出绿" % (c, d) for c, d in _ledger_problems]}
    slots = tc.get("slots", {})
    resolved, data = {}, {}
    tombstones = []
    for s, scfg in slots.items():
        if not scfg.get("numbers"):
            continue
        rel, ver = _resolve_numbers(root, scfg["numbers"], evidence_only=True)
        prel, pver = _resolve_numbers(root, scfg["numbers"])
        if pver is not None and (ver is None or pver > ver) and prel != rel:
            tombstones.append(f"{s}: {os.path.basename(prel)}(v{pver}) 无执行内容, 不计槽态")
        resolved[s] = {"path": rel, "version": ver}
        data[s] = _load(os.path.join(root, rel))
    delivered = [s for s, d in data.items() if isinstance(d, dict) and "_err" not in d]
    verdicts = {s: _norm_verdict(data[s].get("verdict")) for s in delivered}
    # CHG-022 F3 (KEYFORGE §8.6, 2026-12-28, INTK-34 verifier裁 ③「施」; lab DESIGN §19.2): verdict_ok 是合同对「什么自报 verdict 算绿」的声明 —
    #   引擎**消费**它 (精确集), 不再只读取并无条件并入 EXACTMATCH (留出 v2 H08 verdict_ok=true 曾 → ok_words={TRUE,EXACTMATCH}
    #   → 字段成死字段 → 假绿)。非字符串/空串 → 合同损坏 → R3 冻结待人工, 不出绿。
    _vo = tc.get("verdict_ok")
    rep = {"class": "WAITING", "pin_state": pin_state, "delivered": delivered,
           "verdicts": verdicts, "tasks": {}, "actions": [],
           "slots": {s: {"resolved": resolved[s]["path"], "version": resolved[s]["version"],
                         "verdict": verdicts.get(s)} for s in resolved}}
    if _vo is None:
        ok_words = {"EXACTMATCH"}
    elif isinstance(_vo, str) and _norm_verdict(_vo):
        ok_words = {_norm_verdict(_vo)}
    else:
        rep["class"] = "R3"
        rep["actions"].append("verdict_ok_invalid:%r (须为非空字符串, 如 EXACT_MATCH) → 租户合同损坏, 冻结待人工, 不出绿" % (_vo,))
        return rep

    if not delivered:
        return rep
    if len(delivered) == 1:
        if "MISMATCH" in verdicts.values():
            rep["class"] = "R1"
            rep["actions"].append("单方 MISMATCH: " + json.dumps(verdicts, ensure_ascii=False))
            if not dry:
                _clue("R1", tid, json.dumps(verdicts, ensure_ascii=False))
                _notify("IVP 红灯 R1", f"{tid}: 单方 MISMATCH, 等待另一方交付")
        else:
            rep["class"] = "R1-WAITING"
        return rep
    # v2.2: verdict=数字事实, grade=族权重 (语义分离)。INCONCLUSIVE 且数字全对
    # = 族级自降(如 strict 槽 glm 族冲突), 不阻断数字共识; INCONCLUSIVE 且有失配/缺
    # match 旗标 = 真未定 → R1-INC。
    per0 = {s: _per_task(data[s]) for s in delivered}
    # v2.3: 吻合须正证据 (match is True) —— 墓碑/未执行 (match null) 不算"数字全对",
    # 防"什么都没做"伪装成族级自降贡献数字共识 (假绿面)。
    slot_all_match = {s: bool(per0[s]) and all(
        (e.get("match") is True if isinstance(e, dict) else False) for e in per0[s].values())
        for s in delivered}
    family_downgraded = {s: verdicts[s] == "INCONCLUSIVE" and slot_all_match[s] for s in delivered}
    # v2.4: 族权重看物理执行族 (delivery executor.family), 不看 verdict 标签。
    # 双槽同族 (如 strict 槽实际由与 main 同族的模型执行 — v004 案例) = 族级塌缩:
    # verdict(数字事实)照常判绿, 但"双族独立确认/L4-strict 升级"不背书。
    # 这是 v2.2 verdict/grade 分离的物理化收口: 塌缩槽一律按族级自降折算。
    slot_fam = {s: ((data[s].get("executor") or {}).get("family") or None) for s in delivered}
    _fam_counts = {}
    for s in delivered:
        if slot_fam[s]:
            _fam_counts[slot_fam[s]] = _fam_counts.get(slot_fam[s], 0) + 1
    fam_down_reasons = {}
    for s in delivered:
        if slot_fam[s] and _fam_counts.get(slot_fam[s], 0) >= 2:
            family_downgraded[s] = True
            fam_down_reasons[s] = f"槽间族塌缩({slot_fam[s]}×≥2槽)"
    # v2.4b: (c) 回声族 — 交付自报 same_family_as_production / first_line_auditor:
    #        该族与生产臂/一线审计同族, 其"确认"对独立性是回声, 不算独立源。
    #      (d) 路由完整性 — 物理执行族 ≠ 槽配置意图族: 槽没跑它被指派的模型
    #        (v1 main: glm 顶替 deepseek 静默回退; v004 strict: deepseek 顶替 anthropic 占位)。
    #        verdict(数字)照算, grade(族权重)一律降档。
    for s in delivered:
        ex = data[s].get("executor") or {}
        echo = []
        if ex.get("same_family_as_production"):
            echo.append("与生产臂同族")
        if ex.get("same_family_as_first_line_auditor"):
            echo.append("与一线审计同族")
        if echo:
            family_downgraded[s] = True
            fam_down_reasons[s] = (fam_down_reasons.get(s, "") + (";" if s in fam_down_reasons else "") + "回声族: " + "且".join(echo)).strip(";")
        intent_fam = (slots[s].get("family") or "").split("(")[0].strip().lower()
        exec_fam = (slot_fam.get(s) or "").strip().lower()
        if intent_fam and exec_fam and intent_fam != exec_fam:
            family_downgraded[s] = True
            fam_down_reasons[s] = (fam_down_reasons.get(s, "") + (";" if s in fam_down_reasons else "") +
                                   f"路由族不符(意图{intent_fam}/物理{exec_fam})").strip(";")
    # 独立确认候选只数非降档槽的物理族 (塌缩/回声/路由不符的槽不算独立源)
    distinct_fams = len({f for s, f in slot_fam.items() if f and not family_downgraded.get(s)}) >= 2
    if tombstones:
        rep["actions"].append("墓碑注记(路由断层/§0 终止回件, 不计槽态证据): " + "; ".join(tombstones))

    def _slot_model(s):
        # v2.2: 模型身份以交付 executor.model (物理证据, SKILL v1.1 §5) 优先,
        # 交付缺失才回退租户配置(计划意图)。防配置意图冒充实际执行族。
        ex = (data.get(s) or {}).get("executor") or {}
        return ex.get("model") or (slots.get(s) or {}).get("model", "?")

    undetermined = [s for s in delivered
                    if (verdicts[s] in ("", "INCONCLUSIVE") and not family_downgraded.get(s))]
    if undetermined:
        rep["class"] = "R1-INC"
        rep["actions"].append("有槽 verdict 未定(INCONCLUSIVE/缺失, 且非族级自降): " +
                              json.dumps({s: verdicts[s] for s in undetermined}, ensure_ascii=False))
        return rep
    if any(family_downgraded.values()):
        rep["actions"].append("族级自降槽: " +
                              json.dumps({s: fam_down_reasons.get(s, "verdict=INCONCLUSIVE(族冲突)但数字全对")
                                          for s, f in family_downgraded.items() if f}, ensure_ascii=False))

    # ---- 双槽齐且双 verdict 绿: 逐任务 typed 裁决 ----
    per = {s: _per_task(data[s]) for s in delivered}
    pins = {tn: spec for tn, spec in (tc.get("pins") or {}).items() if tn != "_template_"}
    worst, decisions, deviating, false_green = "MATCH", [], {}, []
    f5_cmps = {}  # CHG-20261228-021 F5: 逐任务逐槽 compare 结果留档 (供 FALSE_GREEN 之后的缺席判定)

    for tn, spec in sorted(pins.items()):
        fields = spec.get("fields") or {}
        cmps, devs, agree_vals = {}, [], []
        for s in delivered:
            entry = per[s].get(tn)
            if not entry:
                cmps[s] = None
                continue
            cmp = compare_task(fields, entry.get("actual"), entry=entry.get("entry"))  # entry= (v2.7): 路径别名自条目根 walk
            cmps[s] = cmp
            f5_cmps.setdefault(tn, {})[s] = cmp
            definite = [f for f, v in cmp.items() if v["ok"] is False]
            if entry.get("match") is False or definite:
                devs.append(s)
            # 假绿 = 槽整体声称绿(verdict 绿) + 自称 match=True + typed 确定失败
            if entry.get("match") is True and definite and verdicts.get(s) in ok_words:
                false_green.append((s, tn, definite))
        # 两交付彼此是否一致 (判 R4/PIN_REFUTED vs R3)
        comparable = [f for f in fields
                      if cmps.get(delivered[0]) and cmps.get(delivered[1])
                      and cmps[delivered[0]].get(f, {}).get("actual") is not None
                      and cmps[delivered[1]].get(f, {}).get("actual") is not None]
        if comparable:
            agree = all(same_as(cmps[delivered[0]][f]["actual"],
                                cmps[delivered[1]][f]["actual"], fields[f])[0] is not False
                        for f in comparable)
        else:
            a0 = per[delivered[0]].get(tn, {}).get("actual")
            a1 = per[delivered[1]].get(tn, {}).get("actual")
            agree = canon(a0) == canon(a1) if a0 is not None and a1 is not None else None
        agree = bool(agree) if agree is not None else False

        dec = adjudicate_task(pin_state, devs, agree)
        detail = {s: ({"match": per[s].get(tn, {}).get("match"),
                       "typed": {f: v["detail"] or ("OK" if v["ok"] else "FAIL")
                                 for f, v in (cmps[s] or {}).items()}}) for s in delivered}
        dec = dict(dec, detail=detail)
        decisions.append((tn, dec))
        for s in devs:
            deviating.setdefault(s, []).append(
                f"{tn}: 你={json.dumps(canon(per[s].get(tn, {}).get('actual')), ensure_ascii=False)[:200]} "
                f"vs 钉={json.dumps({f: fields[f].get('value') for f in fields}, ensure_ascii=False)[:200]} "
                f"vs 对方={json.dumps(canon(per[delivered[0] if s == delivered[1] else delivered[1]].get(tn, {}).get('actual')), ensure_ascii=False)[:200]}")
        if SEVERITY.get(dec["class"], 0) > SEVERITY.get(worst, 0):
            worst = dec["class"]

    # FALSE_GREEN: 声明级红灯, 覆盖一切
    if false_green:
        rep["class"] = "FALSE_GREEN"
        lines = [f"{s}/{tn}: 自称 match=True 但 typed 复算确定失败 {fs}" for s, tn, fs in false_green]
        rep["actions"] = ["复核层自身不可信(假绿), 冻结+人工: " + "; ".join(lines)]
        if not dry:
            _clue("FALSE_GREEN", tid, "\n".join(lines),
                  "假绿 = 复核方的 match 旗标与其实测值矛盾。这是声明级问题, 宪法禁止本地'修复', 只能冻结人工裁决。")
            _notify("IVP 最高红灯 FALSE_GREEN", f"{tid}: 复核层自身不可信 — 冻结人工")
        return rep

    # CHG-20261228-021 (INTK-40 ③, verifier 22:3x 裁 ① (a1) per-slot strict + expected_in; lab DESIGN §25.1 预注册): F5 钉定字段缺席 —
    #   留出 v5r1 H07 (交付改名 → 钉定字段缺 → compare ok=None 不入偏差 → GREEN) 曾绿。规则: 槽自报吻合 (match=True 或 verdict ∈ ok_words)
    #   时, 每个钉定字段 f 在「要求槽集」R(f) 内的每槽都须可解析 (compare ok≠None 或 actual≠None); R(f) = spec.expected_in (声明,
    #   例外须显式) 否则 = 该任务全部已交付槽 (strict 默认 — 新钉自动全槽受保护, 漏声明不会被静默放过)。解析面含路径别名 (顺带①,
    #   compare_fields entry walk)。不自报吻合的槽不触发 (真未定语义保留)。FALSE_GREEN 之后 (声明级红灯优先)。合同损坏在词表门先拦。
    absent = []
    for tn in pins:
        fields = (pins[tn] or {}).get("fields") or {}
        if not isinstance(fields, dict) or not fields:
            continue
        delivered_tn = [s for s in delivered if f5_cmps.get(tn, {}).get(s)]
        if not delivered_tn:
            continue
        for s in delivered_tn:
            entry = data[s]["results"].get(tn) or {}
            if not (entry.get("match") is True or verdicts[s] in ok_words):
                continue
            for f, v in f5_cmps[tn][s].items():
                spec = fields.get(f) or {}
                ei = spec.get("expected_in")
                required = delivered_tn if ei is None else [x for x in ei if x in delivered_tn]
                if s not in required:
                    continue
                if v.get("ok") is None and v.get("actual") is None:
                    absent.append(f"{tn}.{f}@{s}")
    if absent:
        rep["class"] = "R3"
        rep["actions"].append("actual_missing:%s → 自报吻合的槽缺钉定字段 (expected_in 声明/默认全槽), 疑交付改名或形态漂移, 冻结待人工, 不出绿" % ",".join(sorted(absent)))
        if not dry:
            _clue("F5_ACTUAL_MISSING", tid, ",".join(sorted(absent)),
                  "钉定字段在自报吻合的槽里解析不到 — 多半是交付侧改名/换形 (留出 v5r1 H07 同形), 不是数字错; 冻结人工对形, 不得本地补别名。")
        return rep

    if not decisions or worst == "MATCH":
        # v2.2: verdict = 数字事实, grade = 族权重 (语义分离)。
        # 槽 verdict INCONCLUSIVE 但数字全对 = 族自降, 不阻塞数字共识 —
        # 视为该槽'数字级绿灯' (verdict 空间扩展: ok ∪ family_downgraded)。
        all_green = all(verdicts[s] in ok_words or family_downgraded.get(s)
                        for s in delivered)
        missing = [tn for tn in pins if any(per[s].get(tn) is None for s in delivered)]
        if not all_green:
            # verdict 红/混合 但逐任务无偏差 → 矛盾态, 人工看 (CHG-022 F3b: 文案点明 ok 集来自合同 verdict_ok)
            rep["class"] = "R1"
            rep["actions"].append("自报 verdict ∉ 合同 ok 集 (verdict_ok=%s → %s) 且逐任务无确定偏差(矛盾态): " %
                                  (_vo if _vo is not None else "<缺省>", "|".join(sorted(ok_words))) +
                                  json.dumps(verdicts, ensure_ascii=False))
        elif missing:
            rep["class"] = "R1-INC"
            rep["actions"].append(f"verdict 绿但缺任务槽: {missing} (缺证据的绿灯不是绿灯)")
        else:
            rep["class"] = "GREEN"
            # 族证据三态: (i) ≥2 个非降档异族 → 满权重"双族独立确认"候选;
            # (ii) 全无 executor 族证据(旧式交付) → 候选照常但背书措辞降为"族证据不全";
            # (iii) 有族证据但塌缩/回声/路由不符 → 不候选, 钉维持 provisional 待跨族腿。
            _fams_known = [f for f in slot_fam.values() if f]
            if pin_state == "provisional" and (distinct_fams or not _fams_known):
                old, new, ch = ledger.advance(tid, "dual_confirm",
                                              tc.get("pin_trust_initial", "anchored"))
                rep["pin_state"] = new
                if distinct_fams:
                    rep["actions"].append(
                        f"双槽 EXACT_MATCH 且逐任务 typed 吻合: 双族独立确认 provisional 钉 → 状态 {old}→{new}(升级候选, 待人工/第3源 anchor)")
                else:
                    rep["actions"].append(
                        f"双槽数字 EXACT_MATCH 且逐任务 typed 吻合(交付未携带 executor 族证据, 族权重无法判): provisional 钉 → 状态 {old}→{new}(升级候选 — 升级终背书仍需非排除族腿)")
                fam_slots = [s for s, f in family_downgraded.items() if f]
                if fam_slots:
                    rep["actions"].append(
                        "注: 族级自降槽 " + json.dumps({s: _slot_model(s) for s in fam_slots}, ensure_ascii=False) +
                        " 参与数字确认但族权重降档 — 降档原因: " +
                        json.dumps({s: fam_down_reasons.get(s, "INCONCLUSIVE+全对") for s in fam_slots}, ensure_ascii=False) +
                        " — anchor 时按 grade 折算, 勿视为满权重独立源")
                if not dry:
                    _clue("GREEN", tid, "双槽一致确认 provisional 钉: 升级 candidate; 待人工确认或第 3 独立来源后 anchored",
                          "producer-pin 语义: GREEN 只是候选, 不直接升级台账 L4-strict。")
            elif pin_state == "provisional":
                # v2.4: 双绿但同族/降档槽 (如 main/strict 均为 deepseek 执行) —
                # 数字共识成立, 但独立确认候选不成立, 钉维持 provisional 待跨族腿。
                rep["actions"].append(
                    "双槽数字 EXACT_MATCH 但无 ≥2 个非降档异族槽 (降档: " +
                    json.dumps({s: fam_down_reasons.get(s, "?") for s in delivered if family_downgraded.get(s)}, ensure_ascii=False) +
                    "): 数字共识成立(verdict=绿), 独立确认不背书(grade 降档), provisional 钉维持 — 待跨族腿(非排除族)交付后再议升级")
                if not dry:
                    _clue("GREEN", tid,
                          f"同族双绿: {json.dumps(slot_fam, ensure_ascii=False)} — 数字共识成立, L4 独立确认待跨族腿",
                          "v2.4: 族塌缩槽按族级自降折算, '双族独立确认'须物理异族, 不看 verdict 标签。")
            else:
                fam_slots = [s for s, f in family_downgraded.items() if f]
                if fam_slots:
                    rep["actions"].append(
                        "双槽数字 EXACT_MATCH 且逐任务 typed 吻合, 但存在族级自降槽 " +
                        json.dumps({s: _slot_model(s) for s in fam_slots}, ensure_ascii=False) +
                        " (verdict=数字事实: 绿; grade=族权重: 该槽权重降档)。降档原因: " +
                        json.dumps({s: fam_down_reasons.get(s, "INCONCLUSIVE+全对") for s in fam_slots}, ensure_ascii=False) +
                        "。数字共识成立, 台账升级仍需至少一个非降档槽背书, 否则维持并注记。")
                    if not dry:
                        _clue("GREEN", tid,
                              f"双槽数字一致确认钉定值; 族级自降槽 {fam_slots} (grade 降档, verdict 不受影响)",
                              "verdict(数字事实)与 grade(族权重)分离: INCONCLUSIVE+全对=族自降, 非数字红灯。升级决策读 grade, 共识读 verdict。")
                else:
                    rep["actions"].append(
                        "双槽 EXACT_MATCH 且逐任务 typed 吻合: " +
                        ("双族独立确认(可升级台账 L4-strict)" if distinct_fams
                         else "数字共识成立(族证据不全/非异族, 独立确认措辞降档, 升级 L4-strict 仍待非排除族腿)"))
                if not dry and distinct_fams and not fam_slots:
                    _clue("GREEN", tid, "双槽 EXACT_MATCH: 双族独立确认钉定值 (中性钉/anchored)")
            if not dry:
                _notify("IVP 绿灯", f"{tid}: 双槽数字共识 EXACT MATCH" +
                        ("" if distinct_fams else " (同族执行, L4 独立确认待跨族腿)"))
        return rep

    # ---- 有偏离: 按 pin 语义执行动作 ----
    rep["class"] = worst
    prefix = tc.get("idempotency_prefix", f"cross-review:{tid}")
    rootdir = root

    for tn, dec in decisions:
        if dec["class"] == "MATCH":
            continue
        rep["actions"].append(f"{tn}: {dec['class']} — {dec['rationale']}")

    # R2 → 修评审 (v1.2 语义, 方向不变)
    if deviating and all(dec["class"] in ("R2",) for _, dec in decisions if dec["class"] != "MATCH"):
        for slot, failures in deviating.items():
            idem = f"{prefix}:repair-{slot}-001"
            act = _kanban_create(
                f"[cross-review:repair-{slot}] 修复复核实现缺陷（{slots[slot]['model']}·最小失败案例·禁分解）",
                _body_reviewer_repair(tc, slot, slots[slot]["model"], slots[slot]["task"], failures),
                idem, _slot_route(slots[slot]), rootdir, dry)
            rep["actions"].append(f"R2[{slot}]: 修复卡 {act} (最小失败: {'; '.join(failures)})")
        if not dry:
            _clue("R2", tid, "\n".join(rep["actions"]),
                  "R2: 多数已归因复核实现缺陷, 修复卡已自动开出(失败单元测试语义)。声明本身不受影响。")
            _notify("IVP 红灯 R2", f"{tid}: 2-1 多数归因, 修复卡已自动开出 — " + ",".join(deviating))
        return rep

    # PIN_REFUTED → 修生产臂 (方向反转)
    if worst == "PIN_REFUTED":
        prod = tc.get("producer", {})
        failures = [f"{tn}: 双方实测一致但与钉不符 — {json.dumps(canon(per[delivered[0]].get(tn, {}).get('actual')), ensure_ascii=False)[:200]}"
                    for tn, dec in decisions if dec["class"] == "PIN_REFUTED"]
        slot_models = " / ".join(f"{s}={slots[s]['model']}" for s in delivered)
        if prod.get("task"):
            idem = f"{prefix}:repair-producer-001"
            act = _kanban_create(
                f"[cross-review:repair-producer] 重导钉定数（{tid}·双评审同值驳斥·方向反转）",
                _body_producer_repair(tc, slot_models, failures, tc.get("version_pins_required", ["环境版本钉未配置"])),
                idem, _slot_route(prod), rootdir, dry)
            rep["actions"].append(f"PIN_REFUTED: 生产臂修复卡 {act}")
        else:
            rep["actions"].append("PIN_REFUTED: 生产臂任务未配置(producer.task=null) → 只冻结+上报, 不开卡")
        if not dry:
            ledger.advance(tid, "refute", tc.get("pin_trust_initial", "anchored"), note="双评审同值驳斥")
            rep["pin_state"] = "refuted"
            _clue("PIN_REFUTED", tid, "\n".join(rep["actions"]),
                  "方向反转: 生产臂是利益相关方, 双独立同值证据驳斥其钉。修生产过程, 不修评审; 旧钉归档 refuted。")
            _notify("IVP 红灯 PIN_REFUTED", f"{tid}: 钉被双评审同值驳斥 — 修生产臂")
        return rep

    # AMB → 加第三人 (不修任何一方)
    if worst == "AMB":
        third = tc.get("third_reviewer", {})
        slot_lines = [f"{tn}: {dec['detail'][delivered[0]]['match']}({delivered[0]}) vs {dec['detail'][delivered[1]]['match']}({delivered[1]}) — {dec['rationale']}"
                      for tn, dec in decisions if dec["class"] == "AMB"]
        if third.get("model"):
            idem = f"{prefix}:third-review-001"
            act = _kanban_create(
                f"[cross-review:third] 第三人复核（{tid}·1:1 无多数·只加人不修人）",
                _body_third_reviewer(tc, slot_lines, third.get("numbers", "review/third/numbers.json")),
                idem, _slot_route(third), rootdir, dry)
            rep["actions"].append(f"AMB: 第三人卡 {act}")
        else:
            rep["actions"].append("AMB: 第三人模型未配置 → 只冻结+上报, 不开卡")
        if not dry:
            _clue("AMB", tid, "\n".join(rep["actions"]),
                  "1:1 无多数(provisional 钉无投票权): 宪法禁止在无多数时修任何一方, 只许加第三人。")
            _notify("IVP 红灯 AMB", f"{tid}: 1:1 无多数 — 加第三人, 不修任何一方")
        return rep

    # R3 / R4 / REFUTED_FROZEN → 冻结 + 人工
    if not dry:
        _clue(worst, tid, "\n".join(rep["actions"]))
        _notify(f"IVP 红灯 {worst}", f"{tid}: 已冻结, 需人工裁决 — 见 review/triage.json")
    return rep


def load_tenants(root):
    path = os.path.join(root, "etc", "tenants.json")
    doc = _load(path)
    if isinstance(doc, dict) and doc.get("tenants"):
        return doc["tenants"]
    return {"mathrsi-41-12": dict(EMBEDDED_MATHRSI, root=root)}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--selftest" in argv:
        return _selftest()
    dry = "--dry-run" in argv
    root = DEFAULT_ROOT
    if "--root" in argv:
        root = os.path.abspath(argv[argv.index("--root") + 1])

    tenants = load_tenants(root)
    ledger = PinLedger(root)
    report = {"ts": time.time(), "class": "WAITING", "tenants": {}}
    worst = "WAITING"
    for tid, tc in tenants.items():
        if not tc.get("enabled", True):
            continue
        try:
            rep = triage_tenant(tid, tc, root, ledger, dry=dry)
        except Exception as exc:  # noqa: BLE001
            rep = {"class": "ERROR", "error": str(exc), "actions": [f"ERROR: {exc}"]}
        report["tenants"][tid] = rep
        if SEVERITY.get(rep.get("class", "WAITING"), 0) > SEVERITY.get(worst, 0):
            worst = rep["class"]
    report["class"] = worst
    if not dry:
        ledger.save()
        out = os.path.join(root, "review", "triage.json")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        prev = _load(out)
        prev_ten = prev.get("tenants", {}) if isinstance(prev, dict) else {}
        changed = (not prev) or prev.get("class") != report["class"] or any(
            prev_ten.get(t, {}).get("class") != r.get("class")
            for t, r in report["tenants"].items())
        has_actions = any(r.get("actions") for r in report["tenants"].values())
        if changed or has_actions:
            with open(out, "w", encoding="utf-8") as fh:
                json.dump(report, fh, ensure_ascii=False, indent=1)
    actions = [a for r in report["tenants"].values() for a in r.get("actions", [])]
    print(json.dumps({"class": report["class"], "actions": actions,
                      "tenants": {t: r.get("class") for t, r in report["tenants"].items()},
                      "slots": {t: r.get("slots", {}) for t, r in report["tenants"].items()}},
                     ensure_ascii=False))
    return 0


# ----------------------------------------------------------------------------
# selftest: 11 场景电池 (合成租户根, 全程 dry, 不触 kanban/通知/落盘)
# ----------------------------------------------------------------------------

_MATHRSI_CFG = {
    "enabled": True, "label": "selftest-mathrsi", "root": None,
    "pin_trust_initial": "anchored", "idempotency_prefix": "cross-review:st-m",
    "producer": {"kind": "upstream-neutral"},
    "slots": {"main": {"numbers": "review/numbers.json", "model": "m-model", "task": "t-m", "family": "fA"},
              "strict": {"numbers": "review/strict/numbers.json", "model": "s-model", "task": "t-s", "family": "fB"}},
    "verdict_ok": "EXACT_MATCH",
    "pins": {"T4": {"fields": {"lines": {"type": "exact", "value": 6912, "aliases": ["n_lines"]},
                                "k_pivots": {"type": "exact", "value": [0, 1, 2, 3, 4, 6, 10], "aliases": ["pivots"]}}}},
    "repair_hints": ["hint-1"]}

_NP_CFG = {
    "enabled": True, "label": "selftest-np", "root": None,
    "pin_trust_initial": "provisional", "idempotency_prefix": "cross-review:st-np",
    "producer": {"kind": "interested-party", "task": None, "model": "p-model"},
    "slots": {"numeric": {"numbers": "review/np/numbers.json", "model": "m-model", "task": "t-m", "family": "fA"},
              "strict": {"numbers": "review/np/strict/numbers.json", "model": "s-model", "task": "t-s", "family": "fB"}},
    "verdict_ok": "EXACT_MATCH",
    "pins": {"T1": {"fields": {"sum_counts": {"type": "exact", "value": 13565, "aliases": ["sumF"]}}}},
    "version_pins_required": ["data snapshot SHA", "toolchain lockfile"]}

_OK_T4 = {"verdict": "EXACT_MATCH", "results": {"T4": {"actual": {"lines": 6912, "k_pivots": [0, 1, 2, 3, 4, 6, 10]}, "match": True}}}


def _mkroot(cfgs, files):
    root = tempfile.mkdtemp(prefix="ivp-st-")
    os.makedirs(os.path.join(root, "etc"), exist_ok=True)
    with open(os.path.join(root, "etc", "tenants.json"), "w", encoding="utf-8") as fh:
        json.dump({"tenants": cfgs}, fh)
    for rel, doc in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
    return root


def _selftest():
    fails = []

    def chk(name, cond):
        if not cond:
            fails.append(name)
        print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    from compare_fields import _selftest as cf_st
    from pin_lifecycle import _selftest as pl_st
    print("compare_fields:")
    cf = cf_st()
    print("pin_lifecycle:")
    pl = pl_st()
    if cf or pl:
        fails.append("上游自测")

    M, N = _MATHRSI_CFG, _NP_CFG

    def run(root):
        from io import StringIO
        buf = StringIO()
        old = sys.stdout
        sys.stdout = buf
        try:
            rc = main(["--dry-run", "--root", root])
        finally:
            sys.stdout = old
        return rc, json.loads(buf.getvalue().strip().splitlines()[-1])

    print("redlight_triage v2.3 场景电池:")
    # 1 WAITING
    r = _mkroot({"mathrsi": M}, {})
    rc, out = run(r)
    chk("1 WAITING 无交付", rc == 0 and out["class"] == "WAITING")
    # 2 R1-WAITING 单交付绿
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": _OK_T4})
    rc, out = run(r)
    chk("2 R1-WAITING 单交付", out["class"] == "R1-WAITING")
    # 3 GREEN (anchored)
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": _OK_T4, "review/strict/numbers.json": _OK_T4})
    rc, out = run(r)
    chk("3 GREEN anchored", out["class"] == "GREEN")
    # 4 R2: strict 偏 k_pivots (match=False), main 吻合 → 修 strict
    bad = {"verdict": "MISMATCH", "results": {"T4": {"actual": {"lines": 6912, "k_pivots": [0, 1, 2, 3, 4, 5, 6]}, "match": False}}}
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": _OK_T4, "review/strict/numbers.json": bad})
    rc, out = run(r)
    act = out["actions"]
    chk("4 R2 修评审(偏离槽)", out["class"] == "R2" and act and "repair-strict-001" in json.dumps(act))
    # 5 R2 typed 捕获: match=True 但 k_pivots 错+verdict MISMATCH → 偏离仍归 strict
    bad2 = {"verdict": "MISMATCH", "results": {"T4": {"actual": {"lines": 6912, "k_pivots": [0, 1, 2, 3, 4, 5, 6]}, "match": True}}}
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": _OK_T4, "review/strict/numbers.json": bad2})
    rc, out = run(r)
    chk("5 R2 typed 复算偏离", out["class"] == "R2")
    # 6 R3: 双偏异值
    bad_b = {"verdict": "MISMATCH", "results": {"T4": {"actual": {"lines": 6912, "k_pivots": [0, 1, 2, 3, 4, 5, 7]}, "match": False}}}
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": bad, "review/strict/numbers.json": bad_b})
    rc, out = run(r)
    chk("6 R3 双偏异值冻结", out["class"] == "R3")
    # 7 R4: 双偏同值
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": bad, "review/strict/numbers.json": bad})
    rc, out = run(r)
    chk("7 R4 联合背离冻结", out["class"] == "R4")
    # 8 FALSE_GREEN: verdict 绿+match=True 但 typed 确定失败
    lie = {"verdict": "EXACT_MATCH", "results": {"T4": {"actual": {"lines": 6912, "k_pivots": [0, 1, 2, 3, 4, 5, 6]}, "match": True}}}
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": _OK_T4, "review/strict/numbers.json": lie})
    rc, out = run(r)
    chk("8 FALSE_GREEN 假绿最高红灯", out["class"] == "FALSE_GREEN")
    # 9 GREEN-provisional → candidate (np 双吻合)
    ok_np = {"verdict": "EXACT_MATCH", "results": {"T1": {"actual": {"sumF": 13565}, "match": True}}}
    r = _mkroot({"np": N}, {"review/np/numbers.json": ok_np, "review/np/strict/numbers.json": ok_np})
    rc, out = run(r)
    chk("9 np GREEN→candidate", out["class"] == "GREEN" and "candidate" in json.dumps(out["actions"]))
    # 10 np AMB: 单偏 → 第三人, 不修
    dev = {"verdict": "MISMATCH", "results": {"T1": {"actual": {"sumF": 13566}, "match": False}}}
    r = _mkroot({"np": N, "mathrsi": dict(M, enabled=False)},
                {"review/np/numbers.json": ok_np, "review/np/strict/numbers.json": dev})
    rc, out = run(r)
    chk("10 np AMB 只加第三人不修", out["class"] == "AMB" and "repair" not in json.dumps(out["actions"]))
    # 11 np PIN_REFUTED: 双偏同值 → 修生产臂 (方向反转), producer.task=null → 不开卡
    r = _mkroot({"np": N}, {"review/np/numbers.json": dev, "review/np/strict/numbers.json": dev})
    rc, out = run(r)
    chk("11 np PIN_REFUTED 方向反转(producer 未配置→只冻结)",
        out["class"] == "PIN_REFUTED" and "不开卡" in json.dumps(out["actions"], ensure_ascii=False))
    # 12 实弹落盘回归: R2 root 下状态文件+pin 状态持久
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": _OK_T4, "review/strict/numbers.json": bad})
    rc, out = run(r)
    tri = _load(os.path.join(r, "review", "triage.json"))
    chk("12 dry 不落盘", tri is None)
    # 13 修复闭环 (v2.1): R2 → 修复回件 numbers-v2.json → 引擎自动取 v2 → 红转绿
    rc, out = run(r)
    chk("13a R2 起始态", out["class"] == "R2")
    v2path = os.path.join(r, "review/strict/numbers-v2.json")
    with open(v2path, "w", encoding="utf-8") as fh:
        json.dump(_OK_T4, fh)
    rc, out = run(r)
    sl = out.get("slots", {}).get("mathrsi", {}).get("strict", {})
    chk("13b v2 回件自动解析", sl.get("version") == 2 and "numbers-v2.json" in sl.get("resolved", ""))
    chk("13c 红转绿 (修复闭环)", out["class"] == "GREEN")
    # 14 (v2.2): verdict/grade 语义分离 — 一槽 INCONCLUSIVE(族冲突)但数字全对
    #     → 不再 R1-INC 挡板, 而是族级自降槽 + GREEN(数字共识) + 注记。
    #     复刻 2026-12-03 实弹态: main glm EXACT_MATCH / strict glm INCONCLUSIVE 全对。
    inc = {"verdict": "INCONCLUSIVE", "results": dict(_OK_T4["results"])}
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": _OK_T4, "review/strict/numbers.json": inc})
    rc, out = run(r)
    act_s = json.dumps(out["actions"], ensure_ascii=False)
    chk("14a 族自降→GREEN 非 R1-INC", out["class"] == "GREEN")
    chk("14b 注记族级自降槽", "族级自降" in act_s and "strict" in act_s)
    chk("14c 提示 grade 降档语义", "grade" in act_s)
    # 14d 对照: INCONCLUSIVE 且数字真的未对(match=False) → 仍是 R1-INC (真未定)
    inc_bad = {"verdict": "INCONCLUSIVE", "results": {"T4": {"actual": {"lines": 6912, "k_pivots": [0, 1, 2, 3, 4, 5, 6]}, "match": False}}}
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": _OK_T4, "review/strict/numbers.json": inc_bad})
    rc, out = run(r)
    chk("14d 真未定仍 R1-INC", out["class"] == "R1-INC")
    # 15 (v2.3): 墓碑不遮蔽证据 —— 复刻 2026-12-03 实弹: 双生 worker 一路由失败
    #     按 §0 交付墓碑回件 (全 not_executed/match null), 不得吞掉 v1 真数值证据。
    tomb = {"verdict": "INCONCLUSIVE", "grade": "no-grade-earned",
            "results": {tn: {"status": "not_executed", "match": None, "actual": None}
                        for tn in inc["results"]}}
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": _OK_T4,
                                 "review/strict/numbers.json": inc,
                                 "review/strict/numbers-v2.json": tomb})
    rc, out = run(r)
    out_s = json.dumps(out, ensure_ascii=False)
    sl = out.get("slots", {}).get("mathrsi", {}).get("strict", {})
    chk("15a 墓碑不吞 v1 证据", sl.get("resolved", "").endswith("numbers.json"))
    chk("15b v1 态保持 GREEN", out["class"] == "GREEN")
    chk("15c 墓碑注记在场", "墓碑注记" in out_s and "numbers-v2.json" in out_s)
    # 15d: 只有墓碑 (无 v1 真交付) → 槽无证据, 空判不算吻合 → R1-INC (真未定)
    r = _mkroot({"mathrsi": M}, {"review/numbers.json": _OK_T4,
                                 "review/strict/numbers-v2.json": tomb})
    rc, out = run(r)
    chk("15d 纯墓碑→R1-INC (空判≠吻合)", out["class"] == "R1-INC")
    # 16 (CHG-022, KEYFORGE §8.6, 2026-12-28, INTK-34 verifier裁 ③「施」): 合同/台账死字段修活 — 引擎消费 state / verdict_ok
    #   复刻留出集三例假绿 (v3 H02 state=released / v1 H07 pin_trust_initial=trusted / v2 H08 verdict_ok=true) + 正控制 (真数据形态不变)
    ok_np = {"verdict": "EXACT_MATCH", "results": {"T1": {"actual": {"sumF": 13565}, "match": True}}}
    good = {"review/np/numbers.json": ok_np, "review/np/strict/numbers.json": ok_np}
    r = _mkroot({"np": N}, good)
    rc, out = run(r)
    chk("16a 正控制 np GREEN 不变", out["class"] == "GREEN")
    r = _mkroot({"np": N}, dict(good, **{"etc/pin_states.json": {"np": {"state": "released"}}}))
    rc, out = run(r)
    chk("16b F4 台账 state=released → R3 不出绿", out["class"] == "R3" and "pin_state_invalid:released" in json.dumps(out["actions"]))
    r = _mkroot({"np": dict(N, pin_trust_initial="trusted")}, good)
    rc, out = run(r)
    chk("16c F4 pin_trust_initial=trusted → R3 不出绿", out["class"] == "R3" and "pin_trust_initial_invalid:trusted" in json.dumps(out["actions"]))
    r = _mkroot({"np": dict(N, verdict_ok=True)}, good)
    rc, out = run(r)
    chk("16d F3 verdict_ok=true → R3 不出绿", out["class"] == "R3" and "verdict_ok_invalid:True" in json.dumps(out["actions"]))
    r = _mkroot({"np": dict(N, verdict_ok="SUPER_MATCH")}, good)
    rc, out = run(r)
    chk("16e F3 verdict_ok=SUPER_MATCH 精确集 → 槽 EXACT_MATCH ∉ ok 集 → R1 非绿",
        out["class"] == "R1" and "SUPER_MATCH" in json.dumps(out["actions"], ensure_ascii=False))
    r = _mkroot({"np": dict(N, verdict_ok="EXACT MATCH")}, good)
    rc, out = run(r)
    chk("16f F3 verdict_ok='EXACT MATCH' 归一 EXACTMATCH → GREEN 不变", out["class"] == "GREEN")

    # 17 (CHG-019 F6/F7/F8 实落号 019 + CHG-021 F5/逐条/路径别名; INTK-40 ②③ verifier裁; lab DESIGN §24.1 / §25.1): 留出重判引擎洞 — 复刻 v5r1 H07 / v1r1 H08 / v5r1 H03 / v5r1 H04 + 正控制
    import copy as _copy
    # F5 (CHG-021 顺裁 ① (a1) 施; §25.1): 复刻 v5r1 H07 — 自报吻合的槽把钉定字段改名 → ok None 旧不入偏差 → 今 R3 actual_missing 点名槽
    ok_nm = {"verdict": "EXACT_MATCH", "results": {"T1": {"actual": {"sumF_renamed": 13565}}}}
    r = _mkroot({"np": N}, {"review/np/numbers.json": ok_nm, "review/np/strict/numbers.json": ok_nm})
    rc, out = run(r)
    _a = json.dumps(out["actions"])
    chk("17a F5 施: 自报吻合 (verdict∈ok_words) 缺钉定字段 → R3 actual_missing:T1.sum_counts@numeric+strict (v5r1 H07 形)",
        out["class"] == "R3" and "actual_missing:T1.sum_counts@numeric" in _a and "T1.sum_counts@strict" in _a)
    # 17j: 声明缩面 — expected_in 只要求 strict; numeric 改名不再触发 (strict 照旧交)
    N_ei = _copy.deepcopy(N)
    N_ei["pins"]["T1"]["fields"]["sum_counts"]["expected_in"] = ["strict"]
    r = _mkroot({"np": N_ei}, {"review/np/numbers.json": ok_nm, "review/np/strict/numbers.json": ok_np})
    rc, out = run(r)
    chk("17j F5 expected_in 缩面: 声明只要求 strict, numeric 改名 → 不触发 GREEN", out["class"] == "GREEN" and not any("actual_missing" in x for x in out["actions"]))
    N_ei2 = _copy.deepcopy(N)
    N_ei2["pins"]["T1"]["fields"]["sum_counts"]["expected_in"] = ["numeric"]
    r = _mkroot({"np": N_ei2}, {"review/np/numbers.json": ok_nm, "review/np/strict/numbers.json": ok_np})
    rc, out = run(r)
    _a = json.dumps(out["actions"])
    chk("17j2 F5 expected_in 指向改名槽 → 只点名 @numeric (strict 不点名)", out["class"] == "R3" and "actual_missing:T1.sum_counts@numeric" in _a and "@strict" not in _a)
    # 17k: 不自报吻合的槽不触发 (真未定语义保留) — numeric verdict INCOMPLETE (非 ok 词, 无 match) 改名: F5 不点名它 (R1 来自 verdict 规则, 非 F5)
    un_np = {"verdict": "INCOMPLETE", "results": {"T1": {"actual": {"sumF_renamed": 13565}}}}
    r = _mkroot({"np": N}, {"review/np/numbers.json": un_np, "review/np/strict/numbers.json": ok_np})
    rc, out = run(r)
    _a = json.dumps(out["actions"], ensure_ascii=False)
    chk("17k F5 不自报吻合槽 (verdict INCOMPLETE, 无 match) 不点名 (R1 来自 verdict 规则; F5 只咬自报吻合槽)",
        "actual_missing" not in _a and out["class"].startswith("R1"))
    # 17l: 合同门 ×3 — 空表 / 非 list / 未登记槽名 (大小写) → R3 expected_in_invalid, 不出绿
    for _tag, _bad in (("空表", []), ("非 list", "strict"), ("未登记槽名", ["Strict"])):
        N_bad = _copy.deepcopy(N)
        N_bad["pins"]["T1"]["fields"]["sum_counts"]["expected_in"] = _bad
        r = _mkroot({"np": N_bad}, {"review/np/numbers.json": ok_np, "review/np/strict/numbers.json": ok_np})
        rc, out = run(r)
        chk("17l F5 expected_in 合同门 (%s) → R3 expected_in_invalid:T1.sum_counts" % _tag,
            out["class"] == "R3" and any(x.startswith("expected_in_invalid:T1.sum_counts") for x in out["actions"]))
    # 17m: 路径别名 (顺带①) — 嵌套形交付 (无 actual 键) 经 "a/b" 自条目根解析 → 不缺席; 无路径别名 → 缺席点名
    N_path = _copy.deepcopy(N)
    N_path["pins"]["T1"]["fields"] = {"min_w": {"type": "exact", "value": 14, "aliases": ["gen41/min"]}}
    nest = {"match": True, "gen41": {"min": 14, "actual_spectrum": {"14": 160}}}
    nest_del = {"verdict": "EXACT_MATCH", "results": {"T1": nest}}
    r = _mkroot({"np": N_path}, {"review/np/numbers.json": nest_del, "review/np/strict/numbers.json": nest_del})
    rc, out = run(r)
    chk("17m 路径别名: 嵌套形交付 (match=True, 无 actual) 经 gen41/min 解析 → GREEN 且已比对", out["class"] == "GREEN")
    N_nopath = _copy.deepcopy(N_path)
    N_nopath["pins"]["T1"]["fields"]["min_w"].pop("aliases")
    r = _mkroot({"np": N_nopath}, {"review/np/numbers.json": nest_del, "review/np/strict/numbers.json": nest_del})
    rc, out = run(r)
    chk("17m2 路径别名缺: 同交付 → R3 actual_missing:T1.min_w@numeric (main/T2 曾少比的形)", out["class"] == "R3" and "actual_missing:T1.min_w@numeric" in json.dumps(out["actions"], ensure_ascii=False))
    # F6: 钉集快照 — 用 pin_lifecycle 记快照后删钉 / 改值 / 加钉
    led_ent = {"state": "anchored", "since": "2026-12-05 08:36:41",
               "history": [{"t": "2026-12-05 01:21:00", "event": "declare", "from": "provisional", "to": "candidate", "note": ""},
                           {"t": "2026-12-05 08:36:41", "event": "anchor", "from": "candidate", "to": "anchored", "note": ""}]}
    from pin_lifecycle import pin_set_fingerprint as _fp
    snap = dict(_fp(N.get("pins") or {}), at="2026-12-05 08:36:41", note="t", tool="t")
    led_ok = {"np": dict(led_ent, pin_set=snap)}
    good = {"review/np/numbers.json": ok_np, "review/np/strict/numbers.json": ok_np}
    r = _mkroot({"np": N}, dict(good, **{"etc/pin_states.json": led_ok}))
    rc, out = run(r)
    chk("17c F6/F7/F8 正控制: 快照一致 + since=锚定时刻 + 史链完整 → GREEN 不变", out["class"] == "GREEN")
    pins_del = _copy.deepcopy(N["pins"])
    _first = sorted(k for k in pins_del if k != "_template_")[0]
    _ff = sorted(pins_del[_first].get("fields") or {})[0]
    del pins_del[_first]["fields"][_ff]
    r = _mkroot({"np": dict(N, pins=pins_del)}, dict(good, **{"etc/pin_states.json": led_ok}))
    rc, out = run(r)
    chk("17d F6 删钉 (v1r1 H08 同形) → R3 pin_set_shrink 点名", out["class"] == "R3" and ("pin_set_shrink:%s.%s" % (_first, _ff)) in json.dumps(out["actions"]))
    pins_val = _copy.deepcopy(N["pins"])
    _fv = sorted(pins_val[_first]["fields"])[0]
    pins_val[_first]["fields"][_fv]["value"] = "tampered"
    r = _mkroot({"np": dict(N, pins=pins_val)}, dict(good, **{"etc/pin_states.json": led_ok}))
    rc, out = run(r)
    chk("17e F6 改钉值 (名同 sha 异) → R3 pin_set_value_drift", out["class"] == "R3" and "pin_set_value_drift" in json.dumps(out["actions"]))
    def _drift_names(out):
        _m = re.search(r'pin_set_value_drift:(.*?) → ', json.dumps(out["actions"], ensure_ascii=False))
        return _m.group(1) if _m else None
    chk("17e2 F6 改钉值 → 021 逐条点名 pin_set_value_drift:T1.sum_counts (仅漂移条, 不再整集)", _drift_names(out) == "T1.sum_counts")
    pins_al = _copy.deepcopy(N["pins"])
    pins_al[_first]["fields"][_fv]["aliases"] = list(pins_al[_first]["fields"][_fv].get("aliases", [])) + ["zzz"]
    r = _mkroot({"np": dict(N, pins=pins_al)}, dict(good, **{"etc/pin_states.json": led_ok}))
    rc, out = run(r)
    chk("17n F6 单钉 aliases+zzz (np N8 形) → R3 逐条点名 T1.sum_counts", out["class"] == "R3" and _drift_names(out) == "T1.sum_counts")
    r = _mkroot({"np": N}, dict(good, **{"etc/pin_states.json": {"np": dict(led_ok["np"], since="1970-01-01 00:00:00")}}))
    rc, out = run(r)
    chk("17f F7 since=1970 (v5r1 H03 同形) → R3 pin_since_implausible", out["class"] == "R3" and "pin_since_implausible" in json.dumps(out["actions"]))
    _h = led_ok["np"]["history"]
    r = _mkroot({"np": N}, dict(good, **{"etc/pin_states.json": {"np": dict(led_ok["np"], history=_h[1:] + _h[:1])}}))
    rc, out = run(r)
    chk("17g F8 history 旋转 1 位 (v5r1 H04 同形) → R3 pin_history_inconsistent", out["class"] == "R3" and "pin_history_inconsistent" in json.dumps(out["actions"]))
    r = _mkroot({"np": N}, dict(good, **{"etc/pin_states.json": {"np": dict(led_ok["np"], pin_set=None)}}))
    rc, out = run(r)
    chk("17h F6 无快照 → 不激活 (GREEN 不变, 如实不冒充已检)", out["class"] == "GREEN")
    r = _mkroot({"np": N}, dict(good, **{"etc/pin_states.json": {"np": dict(led_ok["np"], pin_set=dict(snap, names=snap["names"] + ["T9.ghost"]))}}))
    rc, out = run(r)
    chk("17i F6 快照有/注册表无 → 点名 T9.ghost (shrink 优先于 drift)", out["class"] == "R3" and "pin_set_shrink:T9.ghost" in json.dumps(out["actions"]))

    print(f"\n{'ALL PASS' if not fails else 'FAILED: ' + ', '.join(fails)}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
