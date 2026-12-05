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
  库:  from pin_lifecycle import adjudicate_task, PinLedger
  自测: python3 pin_lifecycle.py --selftest
"""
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
            hist = self.data.setdefault(tenant, {"state": initial, "since": _now(), "history": []}).get("history", [])
            hist.append({"t": _now(), "event": event, "from": cur, "to": new, "note": note})
            self.data[tenant] = {"state": new, "since": _now(), "history": hist[-20:]}
        return cur, new, changed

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

    # 严重度
    chk("severity 序自洽", SEVERITY["MATCH"] < SEVERITY["R2"] == SEVERITY["PIN_REFUTED"]
        < SEVERITY["AMB"] < SEVERITY["R3"] < SEVERITY["R4"] < SEVERITY["REFUTED_FROZEN"])

    print(f"\n{'ALL PASS' if not fails else 'FAILED: ' + ', '.join(fails)}")
    return 0 if not fails else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    print(__doc__)
