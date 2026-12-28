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
  钉集快照 (CHG-018 F6, 2026-12-28, INTK-40 ② verifier回显即裁; lab DESIGN §24.1):
        python3 pin_lifecycle.py pin-set --root <root> <tenant> [--note "…"] [--force]
        只在 state=anchored 记 etc/pin_states.json.<tenant>.pin_set = {count, sha256, names, at, note, tool};
        已有不同快照 → 拒 (须 --force, 留 history 事件 pin_set_record from=to=state). 引擎 (redlight_triage v2.6)
        据此判 pin_set_shrink / pin_set_unrecorded / pin_set_value_drift = R3 不出绿.
"""
import hashlib
import json
import os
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


PIN_SET_TOOL = "pin_lifecycle.pin_set v1 (CHG-018 F6)"


def pin_set_fingerprint(tenant_pins):
    """租户 pins (tenants.<tid>.pins) → {count, sha256, names}. names = sorted "T.f" (跳过 _template_);
    sha256 = 按 names 排序的整个钉条目 canonical JSON (sort_keys, 紧凑分隔) 的 sha256 — 钉 = 整个条目, 值/类型/rel 任一改即 drift."""
    rows = []
    for tn, tp in sorted((tenant_pins or {}).items()):
        if tn == "_template_" or not isinstance(tp, dict):
            continue
        for f, fp in sorted((tp.get("fields") or {}).items()):
            rows.append([tn, f, fp])
    canon = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {"count": len(rows), "sha256": hashlib.sha256(canon.encode("utf-8")).hexdigest(),
            "names": ["%s.%s" % (r[0], r[1]) for r in rows]}


class PinLedger:
    """钉生命周期持久账本 (etc/pin_states.json), 只在状态变化时写盘."""

    def __init__(self, root):
        self.path = os.path.join(root, "etc", "pin_states.json")
        self.data = {}
        if os.path.exists(self.path):
            try:
                with open(self.path, encoding="utf-8") as fh:
                    self.data = json.load(fh)
            except (json.JSONDecodeError, OSError):
                self.data = {}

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
            # CHG-018 F6: 重写条目时保留 pin_set 等附加键 (旧实现整条覆盖会丢快照)
            self.data[tenant] = dict(cur_ent, state=new, since=now, history=hist[-20:])
        return cur, new, changed

    def record_pin_set(self, tenant, tenant_pins, note="", force=False, initial="anchored"):
        """CHG-018 F6: 记锚定钉集快照 (只允许 state=anchored; 已有不同快照须 force). 返回 (ok, msg).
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
        now = _now()
        rec = dict(fp, at=now, note=note, tool=PIN_SET_TOOL)
        hist = ent.get("history", [])
        hist.append({"t": now, "event": "pin_set_record", "from": state, "to": state,
                     "note": "count=%s sha256=%s%s" % (fp["count"], fp["sha256"][:12], (" | " + note) if note else "")})
        self.data[tenant] = dict(ent, pin_set=rec, history=hist[-20:])
        return True, ("replaced" if old else "recorded") + " count=%s sha256=%s" % (fp["count"], fp["sha256"][:12])

    def check_pin_set(self, tenant, tenant_pins):
        """CHG-018 F6 (引擎侧): 快照在场才检. 返回 (code, detail) 或 None. code ∈ pin_set_shrink | pin_set_unrecorded | pin_set_value_drift."""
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
            drift = []
            for tn, tp in sorted((tenant_pins or {}).items()):
                if tn == "_template_" or not isinstance(tp, dict):
                    continue
                for f, fpin in sorted((tp.get("fields") or {}).items()):
                    drift.append("%s.%s" % (tn, f))  # 名同 sha 异: 整集标 drift (逐条比旧值需旧条目, 快照只存 sha)
            return "pin_set_value_drift", ",".join(drift)
        return None

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=1)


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

    # CHG-018 F6 (DESIGN §24.1): 钉集快照 — 指纹 / anchored 才记 / force 才改 / advance 保留 / 引擎侧三态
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
    led.save()
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    if len(sys.argv) > 1 and sys.argv[1] == "pin-set":
        sys.exit(_cli_pin_set(sys.argv[2:]))
    print(__doc__)
