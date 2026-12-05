#!/usr/bin/env python3
"""recompute_verify.py — 月度全量重算对钉裁决器 (CHG-017)
对照: pipeline/ 重算产物 (p_qc_out.json, p_deg_out.json) vs 包内钉 (review/np/numbers.json results.T1/T2 actual)
判级 (双轨容差 — 首次跨底座实测: 结构 8/8 全等, 深尾 padj 相对漂移 ~1e-3, 2026-12-05 run 47474367849):
  logFC 轨 (logfc_mean/median, top20[].logFC): GREEN <=1e-9, AMBER <=1e-6, RED >1e-6
  padj  轨 (top20[].padj, 深尾 p 值相对不稳但结构稳):  GREEN <=1e-9, AMBER <=1e-2, RED >1e-2
  结构轨 (int/列表/基因序/集合): 全等否则直接 RED
AMBER = 浮点漂移入账观察 (月度账本跟踪 max_rel_diff 走势); RED = 结构崩或浮点粗散。
字节级 sha16 与脚本 sha16 为**信息项**不入判级 (scrub 路径补丁天然改变脚本字节; 跨底座 BLAS 差异可致浮点 repr 翻)。
exit: 0=GREEN, 3=AMBER, 4=RED; 裁决落 run/recompute_verdict.json
纯 stdlib; 路径全相对 (包根 = 本脚本上两级)。
"""
import json, hashlib, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOL_GREEN = 1e-9
TOL_LOGFC = 1e-6   # logFC 轨 AMBER 上限
TOL_PADJ = 1e-2    # padj 深尾轨 AMBER 上限


def sha16(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def rel_diff(a, b):
    if a == b:
        return 0.0
    m = max(abs(a), abs(b))
    return abs(a - b) / m if m else abs(a - b)


def finish(v, code):
    os.makedirs(os.path.join(ROOT, "run"), exist_ok=True)
    with open(os.path.join(ROOT, "run/recompute_verdict.json"), "w") as f:
        json.dump(v, f, indent=1, sort_keys=True)
    f = v["floats"]
    print(f"[recompute_verify] class={v['class']} "
          f"structural {len(v['structural']['failed'])}/{v['structural']['checked']} fail, "
          f"floats max_rel_diff={f['max_rel_diff']:.3e} "
          f"({len(f['drifted'])}/{f['checked']} drift, "
          f"logfc轨 max={f.get('max_rel_diff_logfc', 0):.3e} padj轨 max={f.get('max_rel_diff_padj', 0):.3e})")
    for d in sorted(f["drifted"], key=lambda x: -x["rel_diff"])[:10]:
        print(f"  drift {d['field']}: pin={d['pin']:.6e} computed={d['computed']:.6e} rel={d['rel_diff']:.3e}")
    for k, b in v["byte_level"].items():
        if isinstance(b, dict):
            print(f"  byte {k}: computed={b.get('computed_sha16')} pin={b.get('pin_sha16')} "
                  f"identical={b.get('identical')}")
    return code


def main():
    v = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "engine": "recompute-pipeline v1 (p_qc→p_deg→pins)",
        "structural": {"checked": 0, "failed": []},
        "floats": {"checked": 0, "drifted": [], "max_rel_diff": 0.0,
                   "max_rel_diff_logfc": 0.0, "max_rel_diff_padj": 0.0,
                   "tol": {"green": TOL_GREEN, "logfc_amber": TOL_LOGFC, "padj_amber": TOL_PADJ}},
        "byte_level": {}, "class": "RED",
    }
    try:
        pins = json.load(open(os.path.join(ROOT, "review/np/numbers.json")))
        qc = json.load(open(os.path.join(ROOT, "review/np/p_qc_out.json")))
        deg = json.load(open(os.path.join(ROOT, "review/np/p_deg_out.json")))
    except Exception as e:
        v["error"] = f"输入缺失/损坏: {e}"
        return finish(v, 4)
    t1, t2 = pins["results"]["T1"]["actual"], pins["results"]["T2"]["actual"]
    scripts = pins.get("evidence_package", {}).get("worker_artifacts", {})

    def fail(field, pin, comp):
        v["structural"]["failed"].append({"field": field, "pin": pin, "computed": comp})

    # ---- T1: QC 结构钉 (全 exact) ----
    for k in ("n_samples_ah", "n_samples_control", "genes_after_filter", "total_counts"):
        v["structural"]["checked"] += 1
        if qc.get(k) != t1[k]:
            fail(f"T1.{k}", t1[k], qc.get(k))

    # ---- T2 结构钉 ----
    v["structural"]["checked"] += 1
    if deg.get("n_deg_fdr05_lfc1") != t2["n_deg_fdr05_lfc1"]:
        fail("T2.n_deg_fdr05_lfc1", t2["n_deg_fdr05_lfc1"], deg.get("n_deg_fdr05_lfc1"))
    for key in ("top50_ranked", "deg_set_fdr05"):
        v["structural"]["checked"] += 1
        if deg.get(key) != t2[key]:
            fail(f"T2.{key} (len pin={len(t2[key])} comp={len(deg.get(key, []))})",
                 f"len={len(t2[key])}", f"len={len(deg.get(key, []))}")
    pin_genes = [it["gene"] for it in t2["top20"]]
    comp_genes = [it.get("gene") for it in deg.get("top20", [])]
    v["structural"]["checked"] += 1
    if pin_genes != comp_genes:
        fail("T2.top20 gene 序", "|".join(pin_genes[:3]) + "…", "|".join(map(str, comp_genes[:3])) + "…")

    # ---- T2 浮点钉 (双轨: logFC 轨 / padj 深尾轨) ----
    def fchk(field, pin, comp, track):
        if not isinstance(comp, (int, float)) or isinstance(comp, bool):
            fail(f"T2.{field}", pin, comp)
            return
        d = rel_diff(pin, comp)
        fr = v["floats"]
        fr["checked"] += 1
        fr["max_rel_diff"] = max(fr["max_rel_diff"], d)
        fr[f"max_rel_diff_{track}"] = max(fr[f"max_rel_diff_{track}"], d)
        if d > TOL_GREEN:
            fr["drifted"].append({"field": field, "track": track,
                                  "pin": pin, "computed": comp, "rel_diff": d})

    fchk("logfc_mean", t2["logfc_mean"], deg.get("logfc_mean"), "logfc")
    fchk("logfc_median", t2["logfc_median"], deg.get("logfc_median"), "logfc")
    for i, (p, c) in enumerate(zip(t2["top20"], deg.get("top20", []))):
        fchk(f"top20[{i}].logFC", p["logFC"], c.get("logFC"), "logfc")
        fchk(f"top20[{i}].padj", p["padj"], c.get("padj"), "padj")

    # ---- 字节级/脚本 sha (信息项) ----
    for name, p in (("p_qc_out.json", "review/np/p_qc_out.json"),
                    ("p_deg_out.json", "review/np/p_deg_out.json")):
        fp = os.path.join(ROOT, p)
        if os.path.exists(fp):
            cs = sha16(fp)
            v["byte_level"][name] = {"computed_sha16": cs, "pin_sha16": scripts.get(name),
                                     "identical": cs == scripts.get(name)}
    v["byte_level"]["note"] = "信息项: 跨底座 BLAS 差异可致浮点 repr 翻; 不入判级"
    v["pipeline_scripts"] = {"note": "pack 管线含 scrub 路径可移植补丁, 与生产 sha16 差属预期; 信息项"}
    for name, p in (("p_qc.py", "pipeline/p_qc.py"), ("p_deg.py", "pipeline/p_deg.py")):
        fp = os.path.join(ROOT, p)
        if os.path.exists(fp):
            v["pipeline_scripts"][name] = {"pack_sha16": sha16(fp), "production_sha16": scripts.get(name)}

    # ---- 判级 (结构崩→RED; 任一轨超其 AMBER 上限→RED; 否则有漂移→AMBER, 无→GREEN) ----
    if v["structural"]["failed"]:
        v["class"] = "RED"
    elif (v["floats"]["max_rel_diff_logfc"] > TOL_LOGFC
          or v["floats"]["max_rel_diff_padj"] > TOL_PADJ):
        v["class"] = "RED"
    elif v["floats"]["max_rel_diff"] > TOL_GREEN:
        v["class"] = "AMBER"
    else:
        v["class"] = "GREEN"
    return finish(v, {"GREEN": 0, "AMBER": 3, "RED": 4}[v["class"]])


if __name__ == "__main__":
    sys.exit(main())
