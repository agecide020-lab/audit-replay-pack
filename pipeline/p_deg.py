#!/usr/bin/env python3
"""np 生产腿 DEG 步: pydeseq2 标准 Wald 检验, AH (处理) vs Control (参照)
输入: review/np/p_qc_filtered_counts.tsv (QC 过滤后矩阵)
输出: review/np/p_deg_out.json

注: pydeseq2 0.5.0 + anndata 0.12.19 存在 obsm/varm 一维数组自动转列向量的兼容性问题
(anndata AlignedMappingBase._validate_value 将一维 ndarray reshape 为 (n,1))。
此处 patch anndata 的 _validate_value, 跳过一维数组的 reshape, 保持 pydeseq2 期望的
一维形状。所有统计逻辑 (size factors / dispersions / Wald test / BH padj) 与官方实现一致。
"""
import json
import pandas as pd
import numpy as np

# Patch anndata 0.12.19 的一维数组自动 reshape 行为
import anndata._core.aligned_mapping as _am

_orig_validate_value = _am.AlignedMappingBase._validate_value


def _patched_validate_value(self, val, key):
    if isinstance(val, np.ndarray) and len(val.shape) == 1:
        for i, axis in enumerate(self.axes):
            if self.parent.shape[axis] == val.shape[0]:
                return val
        raise ValueError(
            f"Length of value {val.shape[0]} does not match parent dimension"
        )
    return _orig_validate_value(self, val, key)


_am.AlignedMappingBase._validate_value = _patched_validate_value

from pydeseq2.dds import DeseqDataSet
from pydeseq2.ds import DeseqStats

ROOT = __import__("os").environ.get("NP_ROOT", __import__("os").getcwd())  # scrub: 路径可移植补丁 (CHG-017), 统计语义零改动
COUNTS_F = f"{ROOT}/review/np/p_qc_filtered_counts.tsv"
OUT = f"{ROOT}/review/np/p_deg_out.json"

AH = ["S410", "S412", "S415", "S416", "S421", "S422", "S443"]
CTRL = ["S387", "S389", "S390", "S391", "S395"]
SAMPLES = AH + CTRL


def main():
    counts = pd.read_csv(COUNTS_F, sep="\t", index_col=0)
    counts = counts[SAMPLES]
    counts_t = counts.T

    metadata = pd.DataFrame(
        {"condition": ["AH"] * len(AH) + ["Control"] * len(CTRL)},
        index=SAMPLES,
    )

    dds = DeseqDataSet(
        counts=counts_t,
        metadata=metadata,
        design="~condition",
    )
    dds.deseq2()

    stat_res = DeseqStats(dds, contrast=["condition", "AH", "Control"])
    stat_res.summary()

    res = stat_res.results_df.copy()
    res.index.name = "gene"
    res = res.reset_index()

    logfc_mean = float(res["log2FoldChange"].mean())
    logfc_median = float(res["log2FoldChange"].median())

    sig = res[res["padj"] < 0.05]
    deg_set = sorted(sig["gene"].tolist())

    deg_lfc = sig[sig["log2FoldChange"].abs() >= 1]
    n_deg_fdr05_lfc1 = int(deg_lfc.shape[0])

    res_sorted = res.sort_values(
        by=["padj", "log2FoldChange"],
        ascending=[True, False],
        key=lambda s: s.abs() if s.name == "log2FoldChange" else s,
    )

    top20 = [
        {"gene": r["gene"], "logFC": float(r["log2FoldChange"]), "padj": float(r["padj"])}
        for _, r in res_sorted.head(20).iterrows()
    ]
    top50_ranked = res_sorted.head(50)["gene"].tolist()

    out = {
        "step": "T2_DEG",
        "method": "pydeseq2 DeseqStats Wald test, contrast AH vs Control (Control ref), BH padj",
        "n_genes_tested": int(res.shape[0]),
        "n_deg_fdr05_lfc1": n_deg_fdr05_lfc1,
        "n_deg_fdr05": int(sig.shape[0]),
        "logfc_mean": logfc_mean,
        "logfc_median": logfc_median,
        "top20": top20,
        "top50_ranked": top50_ranked,
        "deg_set_fdr05": deg_set,
    }
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"n_genes_tested={res.shape[0]}")
    print(f"n_deg_fdr05={sig.shape[0]}")
    print(f"n_deg_fdr05_lfc1={n_deg_fdr05_lfc1}")
    print(f"logfc_mean={logfc_mean:.6f} logfc_median={logfc_median:.6f}")
    print("top5:", [t["gene"] for t in top20[:5]])

if __name__ == "__main__":
    main()
