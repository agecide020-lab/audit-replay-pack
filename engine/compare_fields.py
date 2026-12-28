#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""compare_fields.py — IVP 数字契约字段类型比较器 (tenant spec v2)

契约字段类型系统（取代"差1红灯"一刀切）:

  exact      逐位/递归结构完全一致（int/float 统一, 千分位逗号剥离, dict/list 递归）
  tolerance  相对/绝对容差浮点比较: |a-b| <= max(abs, rel*max(|a|,|b|))
  ranked     排序表比较: top-k 重叠率 >= min_overlap (基因排序类)
  set        集合比较: 对称差 <= tol (通路集合类)
  sha256     v2.4 (CHG-018b): spec 带 sha256 且 delivered 为字符串列表时,
             对规范形 (换行连接 + 尾换行, 与钉作者一致) 验哈希 —— 字节级精确钉
             (成员+序全保), 替代宽松 overlap; 形态不符则回落 type 语义

返回语义: ok=True/False 为确定裁决; ok=None 为 AMBIGUOUS(形态不可比) —— 形态噪音
不等于数值偏差, 分诊引擎把 ambiguous 当 AMB 而不是 deviate, 杜绝假红灯。

用法:
  作为库:  from compare_fields import compare, same_as, compare_task
  自测:    python3 compare_fields.py --selftest
"""
import ast
import hashlib
import json
import sys

# ----------------------------------------------------------------------------
# 规范化: "12,384" -> 12384, " 41 " -> 41, "0.42" -> 0.42, bool/None 保持
# ----------------------------------------------------------------------------


def _canon_scalar(v):
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, str):
        s = v.strip().replace(",", "").replace("_", "")
        if not s:
            return v
        try:
            return int(s)
        except ValueError:
            pass
        try:
            return float(s)
        except ValueError:
            pass
        return v.strip()
    return v


def _coerce(v, template):
    """若模板是 dict/list 而交付是字符串, 尝试把字符串解析成结构 (json 优先, ast 兜底)。"""
    if isinstance(template, (dict, list)) and isinstance(v, str):
        s = v.strip()
        for parser in (json.loads, ast.literal_eval):
            try:
                out = parser(s)
                if isinstance(out, (dict, list)):
                    return out
            except (ValueError, SyntaxError, TypeError, json.JSONDecodeError):
                continue
    return v


def canon(v):
    v = _canon_scalar(v)
    if isinstance(v, dict):
        return {_canon_scalar(k): canon(x) for k, x in v.items()}
    if isinstance(v, list):
        return [canon(x) for x in v]
    return v


# ----------------------------------------------------------------------------
# exact: 递归结构比较 (以钉定侧为模板: 缺键=违规, 多键=备注不算违规)
# ----------------------------------------------------------------------------


def _exact(a, b, spec=None):
    """a=钉定侧(模板), b=交付侧. 返回 (ok, detail); ok=None 表示形态不可比。"""
    a, b = a, _coerce(b, a)
    if isinstance(a, dict):
        if not isinstance(b, dict):
            return None, f"shape: pin=dict, actual={type(b).__name__}"
        missing = [k for k in a if k not in b]
        if missing and len(missing) == len(a):
            # 全部键缺失: 形态/命名漂移, 交由别名机制与分诊的 AMB 路径处理, 不算确定偏差
            return None, f"missing keys: {missing}"
        if missing:
            # 部分缺失: 存在的键已可比, 缺失键降级为备注 (防假红灯)
            for k in [k for k in a if k in b]:
                ok, detail = _exact(a[k], b[k])
                if ok is not True:
                    if detail:
                        detail = f"[{k}] {detail}"
                    return ok, detail
            return None, f"missing keys (note): {missing}"
        for k in a:
            ok, detail = _exact(a[k], b[k])
            if ok is not True:
                if detail:
                    detail = f"[{k}] {detail}"
                return ok, detail
        extra = [k for k in b if k not in a]
        if extra:
            return True, f"extra keys (note): {extra}"
        return True, None
    if isinstance(a, list):
        if not isinstance(b, list):
            return None, f"shape: pin=list, actual={type(b).__name__}"
        if len(a) != len(b):
            return False, f"len: pin={len(a)}, actual={len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            ok, detail = _exact(x, y)
            if ok is not True:
                if detail:
                    detail = f"[{i}] {detail}"
                return ok, detail
        return True, None
    b = _canon_scalar(b)
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        if isinstance(b, (int, float)) and not isinstance(b, bool):
            return (a == b), (None if a == b else f"{a} != {b}")
        return None, f"shape: pin={a!r}, actual={b!r}"
    if isinstance(a, str) or isinstance(b, str):
        return (str(a).strip() == str(b).strip()), (
            None if str(a).strip() == str(b).strip() else f"{a!r} != {b!r}")
    return (a == b), (None if a == b else f"{a!r} != {b!r}")


# ----------------------------------------------------------------------------
# tolerance / ranked / set
# ----------------------------------------------------------------------------


def _tolerance(a, b, spec):
    a, b = _canon_scalar(a), _canon_scalar(_coerce(b, a))
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return None, f"shape: pin={a!r}, actual={b!r}"
    rel = spec.get("rel", 0.0)
    ab = spec.get("abs", 0.0)
    tol = max(ab, rel * max(abs(a), abs(b), 1e-12))
    diff = abs(a - b)
    if diff <= tol:
        return True, None
    rel_diff = diff / max(abs(a), abs(b), 1e-12)
    return False, f"|{a}-{b}|={diff:.3e} > tol={tol:.3e} (rel_diff={rel_diff:.2e})"


def _ranked(pinned, delivered, spec):
    pinned = _coerce(pinned, [])
    delivered = _coerce(delivered, [])
    if not isinstance(pinned, list) or not isinstance(delivered, list):
        return None, f"shape: need lists, got {type(pinned).__name__}/{type(delivered).__name__}"
    pinned = [canon(x) for x in pinned]
    delivered = [canon(x) for x in delivered]
    k = spec.get("k", min(len(pinned), 50))
    k = min(k, len(pinned)) if pinned else k
    top_p, top_d = pinned[:k], delivered[:k]
    set_p, set_d = set(top_p), set(top_d)
    overlap = len(set_p & set_d)
    ratio = overlap / k if k else 1.0
    min_overlap = spec.get("min_overlap", 1.0)
    if ratio >= min_overlap:
        return True, f"top{k} overlap {overlap}/{k} = {ratio:.2f}"
    return False, f"top{k} overlap {overlap}/{k} = {ratio:.2f} < {min_overlap}"


def _set(pinned, delivered, spec):
    pinned = _coerce(pinned, [])
    delivered = _coerce(delivered, [])
    if not isinstance(pinned, (list, set)) or not isinstance(delivered, (list, set)):
        return None, f"shape: need lists/sets"
    set_p = {canon(x) for x in pinned}
    set_d = {canon(x) for x in delivered}
    sz = spec.get("size")   # CHG-022 F2: size 钉 — 交付集基数 (uniq) 须相符, 否则 False (不靠 tol 豁免)
    if isinstance(sz, int) and not isinstance(sz, bool) and len(set_d) != sz:
        return False, f"size: 钉={sz} ≠ delivered uniq={len(set_d)} (基数不符)"
    missing = set_p - set_d
    extra = set_d - set_p
    tol = spec.get("tol", 0)
    if len(missing) + len(extra) <= tol:
        return True, f"sym_diff={len(missing) + len(extra)} <= tol={tol} (missing={sorted(missing)[:5]}, extra={sorted(extra)[:5]})"
    return False, f"sym_diff={len(missing) + len(extra)} > tol={tol}: missing={sorted(missing)[:8]}, extra={sorted(extra)[:8]}"


# ----------------------------------------------------------------------------
# 公开接口
# ----------------------------------------------------------------------------

def compare(pin_value, actual, spec):
    """钉定值 vs 交付值, 按字段类型比较. 返回 {ok, type, expected, actual, detail}."""
    t = spec.get("type", "exact")
    fn = {"exact": _exact, "tolerance": _tolerance,
          "ranked": _ranked, "set": _set}.get(t)
    if fn is None:
        ok, detail = None, f"unknown field type: {t}"
    else:
        ok, detail = fn(pin_value, actual, spec)
    return {"ok": ok, "type": t, "expected": pin_value, "actual": actual, "detail": detail}


def same_as(a, b, spec):
    """两个交付值彼此是否一致（同字段类型语义）— 用于判定"两评审是否共同偏离"。"""
    res = compare(a, b, spec)
    return res["ok"], res.get("detail")


_MISSING = object()


def _walk(root, path):
    """路径别名取值 (v2.7, CHG-20261228-021 顺带①): 自交付条目根逐级取 dict 键; 任一级缺/非 dict → _MISSING."""
    cur = root
    for k in path:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            return _MISSING
    return cur


def compare_task(pin_fields, actual, entry=None):
    """一个任务的全部钉定字段 vs 交付 actual.
    pin_fields: {field: {"type":..., "value":..., ...}}
    actual: 交付的 actual (dict 优先; 其他形态按字段同名取值失败则 ambiguous)
    entry:  可选, 该槽对该任务的整个交付条目 (含 actual 之外的键). 路径别名 "a/b" (v2.7, CHG-20261228-021
            顺带①) 自 entry 根逐级 walk — 供 main/T2 `{gen41: {actual_spectrum, min}, …}` 这类无 actual 键的
            嵌套形交付进比对面; 朴素名仍只在 actual dict 内查 (旧语义不变). actual 为 None 且给了 entry
            时进字段循环 (朴素名不可解析 → field absent; 路径名可解析); actual 为非 dict 标量时仍走旧整任务单值支.
    返回 {field: compare(...)} + 汇总 ok.
    """
    actual = _coerce(actual, {})
    entry = entry if isinstance(entry, dict) else None
    out = {}
    fieldwise = isinstance(actual, dict) or (entry is not None and actual is None)
    if isinstance(pin_fields, dict) and fieldwise:
        for field, spec in pin_fields.items():
            names = [field, str(field)] + list(spec.get("aliases", []))
            val, hit, hit_name = None, False, None
            for name in names:
                if isinstance(name, str) and "/" in name and entry is not None:
                    v = _walk(entry, name.split("/"))
                    if v is not _MISSING:
                        val, hit, hit_name = v, True, name
                        break
                elif isinstance(actual, dict) and name in actual:
                    val, hit, hit_name = actual[name], True, name
                    break
            if not hit:
                out[field] = {"ok": None, "type": spec.get("type", "exact"),
                              "expected": spec.get("value"), "actual": None,
                              "detail": "field absent in delivered actual"}
                continue
            # sha256 钉 (v2.4, CHG-018b): 字符串列表的字节级精确钉 (成员+序), 规范形 = 换行连接+尾换行
            sha = spec.get("sha256")
            if sha and isinstance(val, list) and all(isinstance(x, str) for x in val):
                h = hashlib.sha256(("\n".join(val) + "\n").encode("utf-8")).hexdigest()
                # CHG-022 F2 (KEYFORGE §8.6, 2026-12-28, INTK-34 verifier裁 ③「施」; lab DESIGN §19.2): size 钉不再是死字段 —
                #   sha 命中后基数须相符 (len == size 且 uniq == size); 留出 v2 H06 (size 5830→5829) 曾仍绿。size 缺省 → 旧行为。
                sz = spec.get("size")
                sz = sz if (isinstance(sz, int) and not isinstance(sz, bool)) else None
                if h == sha and sz is not None and not (len(val) == sz and len(set(val)) == sz):
                    out[field] = {"ok": False, "type": "sha256",
                                  "expected": sha[:16] + "…", "actual": h[:16] + "…",
                                  "detail": f"{field}: sha 钉命中但基数不符 — size 钉={sz}, delivered len={len(val)} uniq={len(set(val))}"}
                elif h == sha:
                    out[field] = {"ok": True, "type": "sha256",
                                  "expected": sha[:16] + "…", "actual": h[:16] + "…",
                                  "detail": f"sha 钉命中 ({len(val)} 项, 规范形 nl+lf)"}
                else:
                    out[field] = {"ok": False, "type": "sha256",
                                  "expected": sha[:16] + "…", "actual": h[:16] + "…",
                                  "detail": f"{field}: sha 钉失配 (成员或序被动过)"}
                continue
            res = compare(spec.get("value"), val, spec)
            if res["ok"] is not True and res.get("detail") and hit_name is not None:
                res["detail"] = f"{field} (as '{hit_name}'): {res['detail']}"
            out[field] = res
    else:
        # 整任务钉定为单值时（非字段分解）
        for field, spec in pin_fields.items():
            out[field] = compare(spec.get("value"), actual, spec)
    return out


# ----------------------------------------------------------------------------
# selftest
# ----------------------------------------------------------------------------


def _selftest():
    fails = []

    def chk(name, cond):
        if not cond:
            fails.append(name)
        print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    print("compare_fields selftest:")
    # exact
    chk("exact int vs '12,384'",
        _exact(12384, "12,384") == (True, None))
    chk("exact int vs int", _exact(41, 41)[0] is True)
    chk("exact int vs float-equal", _exact(41, 41.0)[0] is True)
    chk("exact int vs wrong", _exact(41, 40)[0] is False)
    chk("exact dict nested", _exact({"a": {"b": 13565}}, '{"a": {"b": "13,565"}}')[0] is True)
    chk("exact dict missing key → ambiguous", _exact({"sumF": 13565}, {"edges": 15})[0] is None)
    chk("exact dict extra key ok", _exact({"a": 1}, {"a": 1, "z": 9})[0] is True)
    chk("exact dict vs scalar → ambiguous",
        _exact({"a": 1}, "free text") is not None and _exact({"a": 1}, "free text")[0] is None)
    chk("exact list len", _exact([0, 1, 2, 3, 4, 6, 10], [0, 1, 2, 3, 4, 5, 6])[0] is False)
    chk("exact list str-parse", _exact([1, 2], "[1, 2]")[0] is True)
    # tolerance
    chk("tolerance within rel", _tolerance(0.42, 0.4200000001, {"rel": 1e-9})[0] is True)
    chk("tolerance outside rel", _tolerance(0.42, 0.43, {"rel": 1e-9})[0] is False)
    chk("tolerance abs", _tolerance(1.0, 1.05, {"abs": 0.1})[0] is True)
    chk("tolerance shape → ambiguous", _tolerance(0.42, "n/a", {"rel": 1e-9})[0] is None)
    # ranked
    spec = {"type": "ranked", "k": 5, "min_overlap": 0.8}
    chk("ranked overlap ok",
        _ranked(list("ABCDE"), list("ABCDF"), spec)[0] is True)
    chk("ranked overlap fail",
        _ranked(list("ABCDE"), list("FGHIJ"), spec)[0] is False)
    chk("ranked order-insensitive",
        _ranked(list("ABCDE"), list("EDCBA"), {"type": "ranked", "k": 5, "min_overlap": 1.0})[0] is True)
    # set
    chk("set within tol", _set([1, 2, 3, 4], [1, 2, 3, 5], {"tol": 2})[0] is True)
    chk("set outside tol", _set([1, 2, 3, 4], [1, 2, 9, 8], {"tol": 1})[0] is False)
    # same_as
    chk("same_as exact", same_as(12384, 12384, {"type": "exact"})[0] is True)
    chk("same_as tolerance", same_as(0.42, 0.4200001, {"type": "tolerance", "rel": 1e-6})[0] is True)
    # compare_task
    pins = {"sumF": {"type": "exact", "value": 13565},
            "edges": {"type": "exact", "value": 15}}
    r = compare_task(pins, {"sumF": "13565", "edges": 15})
    chk("compare_task all ok", all(v["ok"] is True for v in r.values()))
    r2 = compare_task(pins, {"sumF": 13566, "edges": 15})
    chk("compare_task one fail", r2["sumF"]["ok"] is False and r2["edges"]["ok"] is True)
    r3 = compare_task(pins, "字符串形态")
    chk("compare_task shape ambiguous", all(v["ok"] is None for v in r3.values()))
    # sha256 钉 (v2.4, CHG-018b)
    sha_ok = hashlib.sha256("a\nb\nc\n".encode()).hexdigest()
    pin_sha = {"k": {"type": "set", "sha256": sha_ok}}
    chk("sha 钉命中", compare_task(pin_sha, {"k": ["a", "b", "c"]})["k"]["ok"] is True)
    chk("sha 钉序篡改→失配", compare_task(pin_sha, {"k": ["b", "a", "c"]})["k"]["ok"] is False)
    chk("sha 钉成员篡改→失配", compare_task(pin_sha, {"k": ["a", "b", "x"]})["k"]["ok"] is False)
    chk("sha 钉非列表→回落 type 语义",
        compare_task(pin_sha, {"k": 5})["k"]["ok"] is None)
    # size 钉 (CHG-022 F2, 2026-12-28): sha 命中后基数须相符 — 死字段修活; 缺省 → 旧行为
    pin_sz = {"k": {"type": "set", "sha256": sha_ok, "size": 3}}
    chk("size 钉相符→True", compare_task(pin_sz, {"k": ["a", "b", "c"]})["k"]["ok"] is True)
    r_sz = compare_task({"k": {"type": "set", "sha256": sha_ok, "size": 2}}, {"k": ["a", "b", "c"]})["k"]
    chk("size 钉篡改(3→2) sha 命中仍 False", r_sz["ok"] is False and "基数不符" in r_sz["detail"])
    chk("size 钉缺省→旧行为 True", compare_task(pin_sha, {"k": ["a", "b", "c"]})["k"]["ok"] is True)
    chk("_set size 钉: uniq 不符→False", _set(["a", "b"], ["a", "b", "c"], {"type": "set", "size": 2})[0] is False)
    chk("_set size 钉: 相符→True", _set(["a", "b"], ["a", "b"], {"type": "set", "size": 2})[0] is True)
    chk("_set 无 size→旧行为", _set(["a", "b"], ["a", "b"], {"type": "set"})[0] is True)
    # 路径别名 (v2.7, CHG-20261228-021 顺带①): "a/b" 自 entry 根 walk; 朴素名仍只查 actual
    pin_path = {"min_w": {"type": "exact", "value": 14, "aliases": ["gen41/min"]},
                "spec_w": {"type": "exact", "value": {"14": 160}, "aliases": ["gen41/actual_spectrum"]},
                "plain": {"type": "exact", "value": 7}}
    ent = {"gen41": {"min": 14, "actual_spectrum": {"14": 160}, "expected_spectrum": {"14": 999}}, "match": True}
    r_p = compare_task(pin_path, None, entry=ent)
    chk("路径别名: actual=None + entry → 解析 ok True", r_p["min_w"]["ok"] is True and r_p["spec_w"]["ok"] is True)
    chk("路径别名: 朴素名在 actual=None 下仍 absent", r_p["plain"]["ok"] is None and r_p["plain"]["detail"] == "field absent in delivered actual")
    chk("路径别名: 不传 entry → 旧整任务单值支 (ambiguous)",
        all(v["ok"] is None for v in compare_task(pin_path, None).values()))
    chk("路径别名: 断链/越级 → absent", compare_task({"x": {"type": "exact", "value": 1, "aliases": ["gen41/nope/deep"]}}, {}, entry=ent)["x"]["ok"] is None)
    chk("路径别名: 命中名入 detail", "(as 'gen41/min')" in compare_task({"min_w": {"type": "exact", "value": 15, "aliases": ["gen41/min"]}}, None, entry=ent)["min_w"]["detail"])
    chk("路径别名: actual 为 dict 时朴素名优先于路径 (顺序即优先级)",
        compare_task({"k": {"type": "exact", "value": 1, "aliases": ["g/k"]}}, {"k": 1}, entry={"g": {"k": 2}})["k"]["actual"] == 1)
    chk("路径别名: actual 为非 dict 标量仍走旧单值支", compare_task({"k": {"type": "exact", "value": 1}}, "1", entry=ent)["k"]["ok"] is True)

    print(f"\n{'ALL PASS' if not fails else 'FAILED: ' + ', '.join(fails)}")
    return 0 if not fails else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    print(__doc__)
