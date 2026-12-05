#!/usr/bin/env python3
"""np 生产腿 QC 步: GSE167308 AH vs Control
过滤规则: 保留在 >=12 个样本中 counts >= 10 的基因
输出: review/np/p_qc_out.json
"""
import json
import gzip
import pandas as pd
import numpy as np

ROOT = __import__("os").environ.get("NP_ROOT", __import__("os").getcwd())  # scrub: 路径可移植补丁 (CHG-017), 统计语义零改动
COUNTS = f"{ROOT}/data/GSE167308_rawcount.tsv.gz"
PHENO = f"{ROOT}/data/sample_phenotype.json"
OUT = f"{ROOT}/review/np/p_qc_out.json"

AH = ["S410", "S412", "S415", "S416", "S421", "S422", "S443"]
CTRL = ["S387", "S389", "S390", "S391", "S395"]
SAMPLES = AH + CTRL

def main():
    with open(PHENO) as f:
        pheno = json.load(f)

    # 读取计数矩阵 (只取 AH + Control 12 样本)
    df = pd.read_csv(COUNTS, sep="\t", compression="gzip", index_col=0)
    df = df[SAMPLES]
    assert df.shape[1] == 12, f"expect 12 samples, got {df.shape[1]}"

    total_counts = int(df.values.sum())

    # QC 过滤: >=12 样本中 counts >= 10
    keep = (df >= 10).sum(axis=1) >= 12
    df_f = df.loc[keep]
    genes_after = int(df_f.shape[0])

    # 落盘过滤后矩阵供 DEG 步使用
    df_f.to_csv(f"{ROOT}/review/np/p_qc_filtered_counts.tsv", sep="\t")

    out = {
        "step": "T1_QC",
        "filter_rule": "keep genes with counts >= 10 in >= 12 samples",
        "n_samples_ah": len(AH),
        "n_samples_control": len(CTRL),
        "samples_ah": AH,
        "samples_control": CTRL,
        "genes_input": int(df.shape[0]),
        "genes_after_filter": genes_after,
        "total_counts": total_counts,
        "filtered_matrix": "review/np/p_qc_filtered_counts.tsv",
    }
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(json.dumps(out, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
