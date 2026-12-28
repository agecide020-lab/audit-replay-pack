#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pin_lifecycle.py — IVP 钉定数生命周期状态机 (tenant spec v2)

认识论核心（np 融合可行性分析的落地）:

  钉定数(pinned numbers)不是天生平等的 —— MathRSI 的钉生而"anchored"
  (原审计 3 独立来源交叉钉定), np 的钉生而"provisional"(单一生产臂产出,
  生产臂=利益相关方). 这决定了:

  1. 谁有投票权:  anchored 钉在共识里算一票;  provisional 钉不算票
                  (利益相关方的自我声明不能当证据).
  2. R2 自动修复的门槛与方向:
     neutral-pin  (anchored):  单评审偏离 + 另一评审吻合 → 2:1 多数 →
                  自动修"评审" (卡开给偏离槽位, 修实现缺陷).
     producer-pin (provisional): 单评审偏离 → 1:1 无多数 → AMB, 不许
                  修任何一方, 只许加第三人 (third-reviewer 卡).
     producer-pin (provisional): 双评审共同偏离同一值 → 两独立证据 vs
                  一个利益方 → 钉被驳 → 修"生产臂" (方向反转! 重导钉+环境
                  版本核查), 旧钉归档 refuted-vN.
  3. GREEN 的含金量:  neutral-pin GREEN = 终局绿;  producer-pin GREEN =
                  candidate (升级候选), 需人工确认或第 3 独立来源才 anchored.

状态:  provisional →(双评审吻合) candidate →(人工/第3源) anchored
       provisional →(双评审同值驳斥) refuted →(重导新钉) provisional(v+1)
       anchored →(双评审同值驳斥) refuted + 冻结 + §2 目录漂移疑云(最高红灯)

用法:
  库:  from pin_lifecycle import adjudicate_task, PinLedger, pin_set_fingerprint
  自测: python3 pin_lifecycle.py --selftest
  钉集快照 (CHG-019 F6 实落号 019, 2026-12-28, INTK-40 ② verifier回显即裁; lab DESIGN §24.1):
        python3 pin_lifecycle.py pin-set --root <root> <tenant> [--note "…"] [--force]
        只在 state=anchored 记 etc/pin_states.json.<tenant>.pin_set = {count, sha256, names, entries, at, note, tool};
        已有不同快照 → 拒 (须 --force, 留 history 事件 pin_set_record from=to=state). 引擎 (redlight_triage v2.6+)
        据此判 pin_set_shrink / pin_set_unrecorded / pin_set_value_drift = R3 不出绿.
  逐条 entries (CHG-20261228-021 顺带②): 快照 +entries {"T.f": sha} → value_drift 只列漂移条 (legacy 快照无 entries → 整集 legacy:).
  台账转 tracked · 写入收口 land.sh (CHG-20261228-021 verifier裁 ②, lab DESIGN §25.1):
        有效台账 = tracked (etc/pin_states.json, git tracked) ∪ staged (run/pin_states.staged.json, 运行时域; 租户条目整条覆盖).
        台账 tracked 时 advance()/pin-set 只写 staged (运行时不碰树, 不弄脏 land 门); 未 tracked / 非 git 根 → 照旧直写.
        落地: land.sh ⓪c → PIN_LEDGER_APPLY=1 python3 bin/pin_lifecycle.py land-apply --root . [--cid X] [--sweep]
        (staged → tracked 一次合并 + 删 staged; 无 staged = no-op; staged 属他方 cid 且无 --sweep → rc2 拒).
"""
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime

STATES = ("provisional", "candidate", "anchored", "refuted")

# 严重度序 (分诊取最坏任务定级; WAITING/R1 由分诊引擎前置处理)
SEVERITY = {
    "MATCH": 0,
    "R2": 3,            # 多数存在 → 自动修复评审实现 (合法)
    "PIN_REFUTED": 3,   # 多数存在但指向钉 → 自动修复生产臂 (方向反转, 合法)
    "AMB": 4,           # 无多数 → 只许加第三人, 不许修任何一方
    "R3": 5,            # 双偏且值不同 → 方法有洞 → 冻结人工
    "R4": 6,            # 双偏同值 vs anchored 钉 → 目录漂移疑云 → 冻结+§2
    "REFUTED_FROZEN": 7,  # 钉已被驳待重导 → 一切比较无意义 → 冻结
}


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def mode_of(pin_state):
    """钉状态 → 共识模式. anchored/candidate 走 neutral-pin; provisional/refuted 走 producer-pin."""
    return "neutral-pin" if pin_state in ("anchored", "candidate") else "producer-pin"


def adjudicate_task(pin_state, deviators, agree_between_reviewers):
    """单个任务的裁决.

    pin_state: 'provisional' | 'candidate' | 'anchored' | 'refuted'
    deviators: 偏离钉的槽位名列表 (len 0/1/2)
    agree_between_reviewers: 两个交付的 actual 彼此是否一致 (compare_fields.same_as)

    返回 {class, repair_target, pin_event, rationale}
      repair_target: 'reviewer:<slot>' | 'producer' | 'third_reviewer' | None
      pin_event: 'dual_confirm' | 'refute' | None (供 PinLedger 推进状态)
    """
    n = len(deviators)
    if n == 0:
        return {"class": "MATCH", "repair_target": None, "pin_event": "dual_confirm" if pin_state == "provisional" else None,
                "rationale": f"双槽均吻合 [{pin_state}]"}

    if pin_state == "refuted":
        return {"class": "REFUTED_FROZEN", "repair_target": "producer",
                "pin_event": None,
                "rationale": "钉已处于 refuted, 待生产臂重导新版本钉; 在新钉落地前一切比较冻结"}

    if mode_of(pin_state) == "neutral-pin":
        # ---- anchored / candidate: 钉有投票权 ----
        if n == 1:
            slot = deviators[0]
            return {"class": "R2", "repair_target": f"reviewer:{slot}",
                    "pin_event": None,
                    "rationale": f"2:1 多数 (钉+另一评审 vs {slot}): 偏离方实现缺陷 → 修评审 [{pin_state}]"}
        # n == 2
        if agree_between_reviewers:
            return {"class": "R4", "repair_target": None,
                    "pin_event": None,
                    "rationale": "两族独立评审共同偏离 anchored 钉且彼此一致: 目录/钉漂移疑云(§2 双证据复核) → 冻结人工"}
        return {"class": "R3", "repair_target": None,
                "pin_event": None,
                "rationale": "双评审偏离且值互不相同: 复核方法可能有洞 → 冻结人工"}

    # ---- provisional: 钉无投票权 (生产臂=利益相关方) ----
    if n == 1:
        return {"class": "AMB", "repair_target": "third_reviewer",
                "pin_event": None,
                "rationale": f"1:1 无多数 ({deviators[0]} 偏离, 另一评审吻合, 但 provisional 钉不算票): 只许加第三人, 不许修任何一方"}
    if n == 2 and agree_between_reviewers:
        return {"class": "PIN_REFUTED", "repair_target": "producer",
                "pin_event": "refute",
                "rationale": "两个独立评审同值驳斥 provisional 钉: 钉被驳 → 修生产臂(重导钉+环境版本核查) [方向反转]"}
    return {"class": "R3", "repair_target": None,
            "pin_event": None,
            "rationale": "双评审偏离且值互不相同: 任务欠定或方法有洞 → 冻结人工"}


PIN_SET_TOOL = "pin_lifecycle.pin_set v2 (CHG-019 F6 + CHG-021 entries)"


def pin_set_fingerprint(tenant_pins):
    """租户 pins (tenants.<tid>.pins) → {count, sha256, names, entries}. names = sorted "T.f" (跳过 _template_);
    sha256 = 按 names 排序的整个钉条目 canonical JSON (sort_keys, 紧凑分隔) 的 sha256 — 钉 = 整个条目, 值/类型/rel/aliases/expected_in 任一改即 drift.
    entries (v2.7, CHG-20261228-021 顺带②) = {"T.f": sha256(canon([T, f, 条目]))} 逐条指纹 — 供 check_pin_set 把整集 drift 点名到条 (整集 sha 算法不变, 旧快照兼容)."""
    rows = []
    for tn, tp in sorted((tenant_pins or {}).items()):
        if tn == "_template_" or not isinstance(tp, dict):
            continue
        for f, fp in sorted((tp.get("fields") or {}).items()):
            rows.append([tn, f, fp])
    canon = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    entries = {"%s.%s" % (tn, f): hashlib.sha256(json.dumps([tn, f, fp], ensure_ascii=False, sort_keys=True,
                                                            separators=(",", ":")).encode("utf-8")).hexdigest()
               for tn, f, fp in rows}
    return {"count": len(rows), "sha256": hashlib.sha256(canon.encode("utf-8")).hexdigest(),
            "names": ["%s.%s" % (r[0], r[1]) for r in rows], "entries": entries}


def _ledger_is_tracked(root, path):
    """CHG-20261228-021 (verifier裁 ②): 台账是否 git tracked — `git ls-files --error-unmatch` 命中. 非 git 根 / 未 tracked → False (照旧直写)."""
    try:
        r = subprocess.run(["git", "-C", root, "ls-files", "--error-unmatch", os.path.relpath(path, root)],
                           capture_output=True, text=True, timeout=5)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def ledger_stage_path(root):
    return os.path.join(root, "run", "pin_states.staged.json")


def load_staged(root):
    """读 staged 台账 {tid: entry} (运行时域 run/pin_states.staged.json; 缺/坏 → {})."""
    p = ledger_stage_path(root)
    if not os.path.exists(p):
        return {}
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def land_apply(root, cid="", sweep=False):
    """CHG-20261228-021 (verifier裁 ② 写入统一收口 land.sh): staged → tracked 台账一次合并 + 删 staged. 返回 (rc, msg).
    须 env PIN_LEDGER_APPLY=1 (只有 land.sh 设); 无 staged = no-op rc0; staged meta.cid 与 cid 皆有且不同 → rc2 拒 (他方在飞同口径, sweep 解)."""
    if os.environ.get("PIN_LEDGER_APPLY") != "1":
        return 2, "refused: land-apply 须 env PIN_LEDGER_APPLY=1 (台账收口只由 land.sh 调用)"
    staged = load_staged(root)
    if not staged:
        return 0, "no-op: 无 staged 台账 (run/pin_states.staged.json 缺)"
    meta = staged.get("_meta") or {}
    if not sweep and cid and meta.get("cid") and meta["cid"] != cid:
        return 2, "refused: staged 台账属他方 (cid=%s ≠ %s) — 让路待其落, 或verifier点名联落 --sweep" % (meta.get("cid"), cid)
    led = PinLedger(root)
    applied = [t for t in staged if not t.startswith("_")]
    for t in applied:
        led.tracked[t] = staged[t]
    led.write_tracked()
    try:
        os.remove(ledger_stage_path(root))
    except OSError:
        pass
    return 0, "applied %d tenant(s): %s (staged %s by %s)" % (len(applied), ",".join(sorted(applied)),
                                                             meta.get("ts", "?"), meta.get("cid") or meta.get("tool") or "?")


class PinLedger:
    """钉生命周期持久账本. 有效台账 = tracked (etc/pin_states.json) ∪ staged (run/pin_states.staged.json, 租户条目整条覆盖).

    CHG-20261228-021 (verifier裁 ②): MR 台账转 tracked, 写入统一收口 land.sh — tracked 台账只许 land-apply (land.sh ⓪c) 落;
    advance()/record_pin_set() 对 tracked 台账只写 staged (运行时不碰树), 引擎与 CLI 状态判断皆读有效台账 → 落地前预检所见 = 落后所见.
    未 tracked / 非 git 根 (lab 副本, selftest 临时根) → 照旧直写 etc/pin_states.json (旧语义)."""

    def __init__(self, root):
        self.root = root
        self.path = os.path.join(root, "etc", "pin_states.json")
        self.tracked = {}
        if os.path.exists(self.path):
            try:
                with open(self.path, encoding="utf-8") as fh:
                    self.tracked = json.load(fh)
            except (json.JSONDecodeError, OSError):
                self.tracked = {}
        self.staged = load_staged(root)
        self.data = dict(self.tracked)
        for t, ent in self.staged.items():
            if not t.startswith("_"):
                self.data[t] = ent
        self.is_tracked = _ledger_is_tracked(root, self.path)
        self.last_save = None  # "tracked" | "staged" (最近一次 save 落点, 供 CLI 披露)

    def write_tracked(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(self.tracked, fh, ensure_ascii=False, indent=1)

    def save(self):
        if not self.is_tracked:
            self.tracked = dict(self.data)
            self.write_tracked()
            self.last_save = "tracked"
            return
        # tracked 台账: 只写 staged (变更租户整条目), 不碰树
        changed = {t: ent for t, ent in self.data.items() if ent != self.tracked.get(t)}
        if not changed:
            self.last_save = "staged"
            return
        staged = dict(self.staged)
        staged.update(changed)
        staged["_meta"] = {"ts": _now(), "tool": "pin_lifecycle.save v1 (CHG-021 staged)", "cid": os.environ.get("EQ_CID", "")}
        sp = ledger_stage_path(self.root)
        os.makedirs(os.path.dirname(sp), exist_ok=True)
        with open(sp, "w", encoding="utf-8") as fh:
            json.dump(staged, fh, ensure_ascii=False, indent=1)
        self.staged = staged
        self.last_save = "staged"

    def state_of(self, tenant, initial="anchored"):
        ent = self.data.get(tenant)
        if not ent:
            return initial
        return ent.get("state", initial)

    def advance(self, tenant, event, initial="anchored", note=""):
        """按事件推进状态. 返回 (old, new, changed).
        dual_confirm: provisional→candidate
        refute: provisional→refuted; anchored→refuted (触发方在分诊层升级 R4/冻结)
        anchor_confirm: candidate→anchored (人工/第3源)
        pin_revoked: refuted→provisional (新钉版本)
        """
        cur = self.state_of(tenant, initial)
        table = {
            ("provisional", "dual_confirm"): "candidate",
            ("provisional", "refute"): "refuted",
            ("candidate", "refute"): "refuted",
            ("anchored", "refute"): "refuted",
            ("candidate", "anchor_confirm"): "anchored",
            ("refuted", "pin_revoked"): "provisional",
        }
        new = table.get((cur, event), cur)
        changed = new != cur
        if changed or tenant not in self.data:
            now = _now()  # 单一时刻: since 与 history[-1].t 同源 (F7 pin_since 口径)
            cur_ent = self.data.setdefault(tenant, {"state": initial, "since": now, "history": []})
            hist = cur_ent.get("history", [])
            hist.append({"t": now, "event": event, "from": cur, "to": new, "note": note})
            # CHG-019 F6 (实落号 019): 重写条目时保留 pin_set 等附加键 (旧实现整条覆盖会丢快照)
            self.data[tenant] = dict(cur_ent, state=new, since=now, history=hist[-20:])
        return cur, new, changed

    def record_pin_set(self, tenant, tenant_pins, note="", force=False, initial="anchored"):
        """CHG-019 F6 (实落号 019) + 021 逐条 entries: 记锚定钉集快照 (只允许 state=anchored; 已有不同快照须 force). 返回 (ok, msg).
        留史: history 追加 {t, event: pin_set_record, from=to=state, note} — F8 链式校验下合法."""
        state = self.state_of(tenant, initial)
        if state != "anchored":
            return False, "refused: state=%s ≠ anchored (钉集快照只在锚定后记; 未锚定钉可合法变)" % state
        fp = pin_set_fingerprint(tenant_pins)
        ent = self.data.setdefault(tenant, {"state": state, "since": _now(), "history": []})
        old = ent.get("pin_set")
        if old and old.get("sha256") != fp["sha256"] and not force:
            return False, "refused: pin_set 已锚定且不同 (旧 count=%s → 新 count=%s); 合法改钉须 --force + --note 留史" % (
                old.get("count"), fp["count"])
        if old and old.get("sha256") == fp["sha256"] and old.get("entries") and not force:
            return True, "unchanged count=%s sha256=%s (快照已含逐条 entries)" % (fp["count"], fp["sha256"][:12])
        now = _now()
        rec = dict(fp, at=now, note=note, tool=PIN_SET_TOOL)
        hist = ent.get("history")
        if hist is None:
            hist = ent["history"] = []
        hist.append({"t": now, "event": "pin_set_record", "from": state, "to": state,
                     "note": "count=%s sha256=%s%s" % (fp["count"], fp["sha256"][:12], (" | " + note) if note else "")})
        self.data[tenant] = dict(ent, pin_set=rec, history=hist[-20:])
        return True, ("replaced" if old else "recorded") + " count=%s sha256=%s entries=%d" % (fp["count"], fp["sha256"][:12], len(fp["entries"]))

    def check_pin_set(self, tenant, tenant_pins):
        """CHG-019 F6 (引擎侧): 快照在场才检. 返回 (code, detail) 或 None. code ∈ pin_set_shrink | pin_set_unrecorded | pin_set_value_drift.
        021 逐条: 快照含 entries 时 value_drift 只列漂移条 (T.f); legacy 快照 (无 entries) → 仍整集并注 legacy."""
        ent = self.data.get(tenant) or {}
        snap = ent.get("pin_set")
        if not isinstance(snap, dict) or not snap.get("names"):
            return None  # 无锚定快照 → 不激活 (如实披露, 不冒充已检)
        fp = pin_set_fingerprint(tenant_pins)
        names_snap, names_cur = list(snap["names"]), fp["names"]
        missing = [n for n in names_snap if n not in names_cur]
        if missing:
            return "pin_set_shrink", ",".join(missing)
        extra = [n for n in names_cur if n not in names_snap]
        if extra:
            return "pin_set_unrecorded", ",".join(extra)
        if fp["sha256"] != snap.get("sha256"):
            snap_entries = snap.get("entries")
            if isinstance(snap_entries, dict) and snap_entries:
                drift = [n for n in names_cur if snap_entries.get(n) != fp["entries"].get(n)]
                return "pin_set_value_drift", ",".join(drift) if drift else "(entries 全同而整集 sha 异 — 快照损坏?)"
            drift = []
            for tn, tp in sorted((tenant_pins or {}).items()):
                if tn == "_template_" or not isinstance(tp, dict):
                    continue
                for f, fpin in sorted((tp.get("fields") or {}).items()):
                    drift.append("%s.%s" % (tn, f))  # legacy 快照: 整集标 drift (无逐条指纹不可定位)
            return "pin_set_value_drift", "legacy:" + ",".join(drift)
        return None


def _selftest():
    fails = []

    def chk(name, cond):
        if not cond:
            fails.append(name)
        print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    print("pin_lifecycle selftest:")
    # anchored (neutral-pin) 语义 — 与 MathRSI 现行 R1-R4 完全兼容
    d = adjudicate_task("anchored", [], True)
    chk("anchored/双吻合 → MATCH", d["class"] == "MATCH")
    d = adjudicate_task("anchored", ["strict"], False)
    chk("anchored/单偏 → R2 修评审",
        d["class"] == "R2" and d["repair_target"] == "reviewer:strict")
    d = adjudicate_task("anchored", ["main", "strict"], True)
    chk("anchored/双偏同值 → R4 冻结", d["class"] == "R4" and d["pin_event"] is None)
    d = adjudicate_task("anchored", ["main", "strict"], False)
    chk("anchored/双偏异值 → R3 冻结", d["class"] == "R3")

    # provisional (producer-pin) 语义 — np 反转
    d = adjudicate_task("provisional", [], True)
    chk("provisional/双吻合 → MATCH+dual_confirm",
        d["class"] == "MATCH" and d["pin_event"] == "dual_confirm")
    d = adjudicate_task("provisional", ["strict"], False)
    chk("provisional/单偏 → AMB 加第三人 不修任何一方",
        d["class"] == "AMB" and d["repair_target"] == "third_reviewer")
    d = adjudicate_task("provisional", ["main", "strict"], True)
    chk("provisional/双偏同值 → PIN_REFUTED 修生产臂(方向反转)",
        d["class"] == "PIN_REFUTED" and d["repair_target"] == "producer" and d["pin_event"] == "refute")
    d = adjudicate_task("provisional", ["main", "strict"], False)
    chk("provisional/双偏异值 → R3 冻结", d["class"] == "R3")

    # refuted
    d = adjudicate_task("refuted", ["main"], True)
    chk("refuted → REFUTED_FROZEN", d["class"] == "REFUTED_FROZEN")

    # 状态机推进
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        led = PinLedger(td)
        o, n, c = led.advance("np-x", "dual_confirm", initial="provisional")
        chk("advance provisional→candidate", c and n == "candidate")
        o, n, c = led.advance("np-x", "anchor_confirm")
        chk("advance candidate→anchored", c and n == "anchored")
        o, n, c = led.advance("np-x", "dual_confirm")
        chk("anchored + dual_confirm 不变 (已是终局绿)", not c and n == "anchored")
        o, n, c = led.advance("np-x", "refute")
        chk("anchored + refute → refuted", c and n == "refuted")
        o, n, c = led.advance("np-x", "pin_revoked")
        chk("refuted + pin_revoked → provisional", c and n == "provisional")
        led.save()
        led2 = PinLedger(td)
        chk("持久化往返", led2.state_of("np-x", "anchored") == "provisional"
            and len(led2.data["np-x"]["history"]) == 4)  # 无变化的那次不落历史

    # CHG-019 F6 (实落号 019; DESIGN §24.1): 钉集快照 — 指纹 / anchored 才记 / force 才改 / advance 保留 / 引擎侧三态
    import copy
    pins0 = {"T1": {"fields": {"a": {"type": "number", "value": 1}, "b": {"type": "number", "value": 2}}},
             "T2": {"fields": {"c": {"type": "set", "value": ["x"], "sha": "abc"}}}, "_template_": {"fields": {"z": {}}}}
    fp = pin_set_fingerprint(pins0)
    chk("F6 指纹: count=3 names 排序 跳过 _template_", fp["count"] == 3 and fp["names"] == ["T1.a", "T1.b", "T2.c"])
    chk("F6 指纹: 条目任一键变 → sha 变", pin_set_fingerprint(copy.deepcopy(pins0))["sha256"] == fp["sha256"]
        and pin_set_fingerprint({"T1": {"fields": {"a": {"type": "number", "value": 1}}}, "T2": pins0["T2"]})["sha256"] != fp["sha256"]
        and pin_set_fingerprint({"T1": {"fields": {"a": {"type": "number", "value": 1, "size": 0}, "b": {"type": "number", "value": 2}}}, "T2": pins0["T2"]})["sha256"] != fp["sha256"])
    with tempfile.TemporaryDirectory() as td:
        led = PinLedger(td)
        ok, msg = led.record_pin_set("np-y", pins0, note="t", initial="provisional")
        chk("F6 非 anchored 拒记 (initial=provisional 无条目)", not ok and "refused" in msg)
        led.advance("np-y", "dual_confirm", initial="provisional")
        led.advance("np-y", "anchor_confirm")
        ok, msg = led.record_pin_set("np-y", pins0, note="锚定快照")
        chk("F6 anchored 首记 OK", ok and led.data["np-y"]["pin_set"]["count"] == 3 and led.data["np-y"]["pin_set"]["names"] == ["T1.a", "T1.b", "T2.c"])
        chk("F6 留史 pin_set_record from=to=anchored", led.data["np-y"]["history"][-1]["event"] == "pin_set_record"
            and led.data["np-y"]["history"][-1]["from"] == led.data["np-y"]["history"][-1]["to"] == "anchored")
        pins_del = copy.deepcopy(pins0)
        del pins_del["T2"]["fields"]["c"]
        ok2, msg2 = led.record_pin_set("np-y", pins_del)
        chk("F6 已有不同快照 无 force 拒", not ok2 and "--force" in msg2 and led.data["np-y"]["pin_set"]["count"] == 3)
        code, det = led.check_pin_set("np-y", pins_del)
        chk("F6 引擎侧: 删钉 → pin_set_shrink 点名", code == "pin_set_shrink" and det == "T2.c")
        pins_add = copy.deepcopy(pins0)
        pins_add["T1"]["fields"]["d"] = {"type": "number", "value": 4}
        code, det = led.check_pin_set("np-y", pins_add)
        chk("F6 引擎侧: 加钉无痕迹 → pin_set_unrecorded", code == "pin_set_unrecorded" and det == "T1.d")
        pins_val = copy.deepcopy(pins0)
        pins_val["T1"]["fields"]["a"]["value"] = 99
        code, det = led.check_pin_set("np-y", pins_val)
        chk("F6 引擎侧: 改值 → pin_set_value_drift", code == "pin_set_value_drift")
        chk("F6 引擎侧: 正控制 同集 → None; 无快照租户 → None", led.check_pin_set("np-y", pins0) is None and led.check_pin_set("np-z", pins0) is None)
        led.advance("np-y", "refute")
        chk("F6 advance 重写条目保留 pin_set", led.data["np-y"]["pin_set"]["count"] == 3 and led.data["np-y"]["state"] == "refuted")
        led.advance("np-y", "pin_revoked")
        led.advance("np-y", "dual_confirm")
        led.advance("np-y", "anchor_confirm")
        ok3, msg3 = led.record_pin_set("np-y", pins_del, force=True, note="合法改钉 12-05 钉清理同形")
        chk("F6 force 改钉 OK 且 count=2", ok3 and led.data["np-y"]["pin_set"]["count"] == 2 and led.check_pin_set("np-y", pins_del) is None)
        led.save()
        chk("F6 持久化往返含快照", PinLedger(td).data["np-y"]["pin_set"]["count"] == 2)
    # CHG-20261228-021 顺带② (DESIGN §25.1): 逐条 entries — drift 点名到条; legacy 快照 (无 entries) 仍整集
    chk("021 entries: 指纹含逐条 sha 且键 = names", sorted(fp["entries"]) == ["T1.a", "T1.b", "T2.c"] and len(fp["entries"]["T1.a"]) == 64)
    chk("021 entries: 改一条只变该条 sha", pin_set_fingerprint({"T1": {"fields": {"a": {"type": "number", "value": 1}, "b": {"type": "number", "value": 22}}}, "T2": pins0["T2"]})["entries"]["T1.a"] == fp["entries"]["T1.a"])
    with tempfile.TemporaryDirectory() as td:
        led = PinLedger(td)
        led.data["np-e"] = {"state": "anchored", "since": _now(), "history": []}
        ok, _m = led.record_pin_set("np-e", pins0, note="逐条")
        chk("021 entries: 快照含 entries", ok and len(led.data["np-e"]["pin_set"]["entries"]) == 3)
        pins_alias = copy.deepcopy(pins0)
        pins_alias["T1"]["fields"]["b"]["aliases"] = ["zzz"]
        code, det = led.check_pin_set("np-e", pins_alias)
        chk("021 entries: 单钉 aliases+zzz → value_drift 仅点名 T1.b", code == "pin_set_value_drift" and det == "T1.b")
        pins_val = copy.deepcopy(pins0)
        pins_val["T1"]["fields"]["a"]["value"] = 99
        code, det = led.check_pin_set("np-e", pins_val)
        chk("021 entries: 改值 → 仅点名 T1.a", code == "pin_set_value_drift" and det == "T1.a")
        led.data["np-e"]["pin_set"].pop("entries")  # 模拟 019 旧快照
        code, det = led.check_pin_set("np-e", pins_val)
        chk("021 entries: legacy 快照 → 整集 legacy:", code == "pin_set_value_drift" and det.startswith("legacy:") and det == "legacy:T1.a,T1.b,T2.c")
    # CHG-20261228-021 verifier裁 ② (DESIGN §25.1): 台账 tracked → 只写 staged; 有效台账 = tracked ∪ staged; land-apply 合并
    import subprocess as _sp
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "etc"))
        with open(os.path.join(td, "etc", "pin_states.json"), "w") as fh:
            json.dump({}, fh)
        _sp.run(["git", "init", "-q", td], check=True)
        _sp.run(["git", "-C", td, "add", "etc/pin_states.json"], check=True)
        _sp.run(["git", "-C", td, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "init"], check=True)
        led = PinLedger(td)
        chk("021 staged: git 根 tracked 台账识别", led.is_tracked is True)
        led.advance("np-s", "dual_confirm", initial="provisional")
        led.save()
        chk("021 staged: advance 后 tracked 文件不变、staged 落 run/", json.load(open(led.path)) == {} and os.path.exists(ledger_stage_path(td))
            and led.last_save == "staged")
        chk("021 staged: 有效台账 = tracked ∪ staged (新实例见 candidate)", PinLedger(td).state_of("np-s", "provisional") == "candidate")
        chk("021 staged: 同内容再 save 不重写 (无变更)", (lambda l: (l.save(), l.last_save == "staged" and json.load(open(ledger_stage_path(td)))["np-s"]["state"] == "candidate")[1])(PinLedger(td)))
        rc, msg = land_apply(td)
        chk("021 land-apply: 无 env 拒 rc2", rc == 2 and "PIN_LEDGER_APPLY" in msg)
        os.environ["PIN_LEDGER_APPLY"] = "1"
        staged = json.load(open(ledger_stage_path(td)))
        staged["_meta"]["cid"] = "other-session"
        json.dump(staged, open(ledger_stage_path(td), "w"))
        rc, msg = land_apply(td, cid="me")
        chk("021 land-apply: staged 属他方 cid → 拒 rc2", rc == 2 and "他方" in msg)
        rc, msg = land_apply(td, cid="me", sweep=True)
        chk("021 land-apply: --sweep 合并 → tracked 含 candidate, staged 清除", rc == 0 and json.load(open(led.path))["np-s"]["state"] == "candidate"
            and not os.path.exists(ledger_stage_path(td)))
        rc, msg = land_apply(td, cid="me")
        chk("021 land-apply: 无 staged → no-op rc0", rc == 0 and msg.startswith("no-op"))
        chk("021 staged: git 视 tracked 台账已改 (待 commit)", _sp.run(["git", "-C", td, "status", "--short", "etc/pin_states.json"], capture_output=True, text=True).stdout.startswith(" M"))
        del os.environ["PIN_LEDGER_APPLY"]
    with tempfile.TemporaryDirectory() as td:
        led = PinLedger(td)
        chk("021 直写: 非 git 根 → 照旧直写 etc/pin_states.json", led.is_tracked is False and (led.advance("x", "dual_confirm", initial="provisional"), led.save(), led.last_save == "tracked" and os.path.exists(led.path))[-1])
    # 严重度
    chk("severity 序自洽", SEVERITY["MATCH"] < SEVERITY["R2"] == SEVERITY["PIN_REFUTED"]
        < SEVERITY["AMB"] < SEVERITY["R3"] < SEVERITY["R4"] < SEVERITY["REFUTED_FROZEN"])

    print(f"\n{'ALL PASS' if not fails else 'FAILED: ' + ', '.join(fails)}")
    return 0 if not fails else 1


def _cli_pin_set(argv):
    """pin-set --root <root> <tenant> [--note …] [--force] → 读 etc/tenants.json 记快照并 save."""
    import argparse
    ap = argparse.ArgumentParser(prog="pin_lifecycle.py pin-set", description="CHG-018 F6 锚定钉集快照")
    ap.add_argument("--root", required=True)
    ap.add_argument("tenant")
    ap.add_argument("--note", default="")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    with open(os.path.join(a.root, "etc", "tenants.json"), encoding="utf-8") as fh:
        tenants = json.load(fh).get("tenants", {})
    if a.tenant not in tenants:
        print("refused: tenant %r 不在 etc/tenants.json" % a.tenant)
        return 2
    led = PinLedger(a.root)
    ok, msg = led.record_pin_set(a.tenant, tenants[a.tenant].get("pins") or {}, note=a.note, force=a.force,
                                 initial=tenants[a.tenant].get("pin_trust_initial", "anchored"))
    print(("OK " if ok else "") + msg)
    if not ok:
        return 2
    if a.dry_run:
        print("dry-run: 不落盘")
        return 0
    if led.is_tracked and msg.startswith("unchanged"):
        print("tracked 台账, 无变更 → 不写")
        return 0
    led.save()
    if led.last_save == "staged":
        print("staged → %s (tracked 台账写入收口 land.sh ⓪c land-apply; 有效台账 = tracked ∪ staged, 引擎/CLI 预检已见)" % os.path.relpath(ledger_stage_path(a.root), a.root))
    else:
        print("written → %s" % os.path.relpath(led.path, a.root))
    return 0


def _cli_land_apply(argv):
    """land-apply --root <root> [--cid X] [--sweep] (须 env PIN_LEDGER_APPLY=1; 只由 land.sh ⓪c 调用)."""
    import argparse
    ap = argparse.ArgumentParser(prog="pin_lifecycle.py land-apply", description="CHG-021 台账收口: staged → tracked (land.sh 专用)")
    ap.add_argument("--root", required=True)
    ap.add_argument("--cid", default="")
    ap.add_argument("--sweep", action="store_true")
    a = ap.parse_args(argv)
    rc, msg = land_apply(a.root, cid=a.cid, sweep=a.sweep)
    print(("land-apply: " if rc == 0 else "land-apply REFUSED: ") + msg)
    return rc


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    if len(sys.argv) > 1 and sys.argv[1] == "pin-set":
        sys.exit(_cli_pin_set(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == "land-apply":
        sys.exit(_cli_land_apply(sys.argv[2:]))
    print(__doc__)
