"""Mineração de regras de associação com FP-Growth e exportação dos artefatos.

Este módulo executa:
1. Varredura de limiares de suporte mínimo ({0.03, 0.02, 0.015, 0.01, 0.008, 0.006});
2. Comparação empírica de tempo de execução entre FP-Growth e Apriori;
3. Geração dos gráficos de avaliação em relatorio/figures/;
4. Exportação dos artefatos de produção em models/ (rules.parquet, items.json,
   top_items.json e mining_metrics.json).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from mlxtend.frequent_patterns import apriori, association_rules, fpgrowth

from src.preprocess import DEFAULT_BASKETS_PARQUET, encode_baskets

MODELS_DIR = Path("models")
FIGURES_DIR = Path("relatorio/figures")

SWEEP_SUPPORTS = [0.03, 0.02, 0.015, 0.01, 0.008, 0.006]


def run_benchmark_and_sweep(
    ohe_df: pd.DataFrame,
    min_confidence: float = 0.40,
    supports: list[float] = SWEEP_SUPPORTS,
) -> pd.DataFrame:
    """Compara FP-Growth e Apriori em múltiplos limiares de suporte mínimo."""
    rows: list[dict[str, float | int]] = []
    for sup in supports:
        t0 = time.perf_counter()
        fi_fp = fpgrowth(ohe_df, min_support=sup, use_colnames=True)
        fp_time = time.perf_counter() - t0

        t0 = time.perf_counter()
        fi_ap = apriori(ohe_df, min_support=sup, use_colnames=True, low_memory=True)
        ap_time = time.perf_counter() - t0

        n_rules = 0
        if len(fi_fp) > 0:
            rules = association_rules(
                fi_fp, metric="confidence", min_threshold=min_confidence
            )
            n_rules = int((rules["lift"] > 1.0).sum()) if len(rules) > 0 else 0

        rows.append(
            {
                "min_support": sup,
                "fpgrowth_time_s": round(fp_time, 4),
                "apriori_time_s": round(ap_time, 4),
                "itemsets": int(len(fi_fp)),
                "apriori_itemsets": int(len(fi_ap)),
                "rules_lift_gt_1": n_rules,
            }
        )
    return pd.DataFrame(rows)


def save_mining_charts(
    sweep_df: pd.DataFrame,
    figures_dir: Path = FIGURES_DIR,
    chosen_support: float = 0.015,
) -> None:
    """Salva os gráficos de justificativa de limiar e comparação FP-Growth vs Apriori."""
    figures_dir.mkdir(parents=True, exist_ok=True)
    ordered = sweep_df.sort_values("min_support", ascending=False)
    labels = [f"{s:.3f}" for s in ordered["min_support"]]

    # Gráfico 1: Nº de itemsets e regras vs suporte mínimo
    fig, ax1 = plt.subplots(figsize=(9, 4.8))
    x = range(len(ordered))
    ax1.plot(x, ordered["itemsets"], marker="o", color="#2563eb", linewidth=2, label="Itemsets frequentes")
    ax1.set_ylabel("Itemsets frequentes", color="#2563eb")
    ax1.tick_params(axis="y", labelcolor="#2563eb")
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(labels)
    ax1.set_xlabel("Suporte mínimo (min_support)")

    ax2 = ax1.twinx()
    ax2.plot(x, ordered["rules_lift_gt_1"], marker="s", color="#dc2626", linewidth=2, linestyle="--", label="Regras (conf >= 0,40, lift > 1)")
    ax2.set_ylabel("Regras de associação", color="#dc2626")
    ax2.tick_params(axis="y", labelcolor="#dc2626")

    if chosen_support in ordered["min_support"].values:
        idx = list(ordered["min_support"]).index(chosen_support)
        ax1.axvline(idx, color="#16a34a", linestyle=":", linewidth=2, label=f"Limiar escolhido ({chosen_support:.3f})")

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left")
    plt.title("Impacto do Suporte Mínimo na Quantidade de Itemsets e Regras")
    plt.tight_layout()
    fig.savefig(figures_dir / "mining_threshold_sweep.png", dpi=180)
    plt.close(fig)

    # Gráfico 2: Comparação de tempo FP-Growth vs Apriori
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.plot(x, ordered["fpgrowth_time_s"], marker="o", linewidth=2, color="#0d9488", label="FP-Growth")
    ax.plot(x, ordered["apriori_time_s"], marker="^", linewidth=2, color="#f59e0b", label="Apriori (low_memory=True)")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels)
    ax.set_xlabel("Suporte mínimo (min_support)")
    ax.set_ylabel("Tempo de execução (segundos)")
    ax.set_title("Tempo de Execução: FP-Growth vs Apriori em Diferentes Suportes")
    ax.grid(True, linestyle="--", alpha=0.5)
    ax.legend()
    plt.tight_layout()
    fig.savefig(figures_dir / "mining_fpgrowth_vs_apriori.png", dpi=180)
    plt.close(fig)


def mine_and_export(
    baskets_parquet: Path = DEFAULT_BASKETS_PARQUET,
    models_dir: Path = MODELS_DIR,
    figures_dir: Path = FIGURES_DIR,
    min_support: float = 0.015,
    min_confidence: float = 0.40,
    min_lift: float = 1.0,
) -> dict[str, object]:
    """Executa a mineração final com FP-Growth e exporta regras e metadados."""
    models_dir.mkdir(parents=True, exist_ok=True)

    baskets_df = pd.read_parquet(baskets_parquet)
    baskets = [list(items) for items in baskets_df["items"]]
    n_baskets = len(baskets)

    ohe_df = encode_baskets(baskets, sparse=True)

    # Benchmark e varredura
    sweep_df = run_benchmark_and_sweep(ohe_df, min_confidence=min_confidence)
    save_mining_charts(sweep_df, figures_dir=figures_dir, chosen_support=min_support)

    # Mineração definitiva
    freq_itemsets = fpgrowth(ohe_df, min_support=min_support, use_colnames=True)
    raw_rules = association_rules(
        freq_itemsets, metric="confidence", min_threshold=min_confidence
    )
    rules = raw_rules[raw_rules["lift"] > min_lift].copy()

    rules["antecedents"] = rules["antecedents"].apply(lambda s: sorted(list(s)))
    rules["consequents"] = rules["consequents"].apply(lambda s: sorted(list(s)))
    rules = rules.rename(
        columns={
            "antecedent support": "antecedent_support",
            "consequent support": "consequent_support",
        }
    )
    rules["score"] = rules["confidence"] * rules["lift"]

    keep_cols = [
        "antecedents",
        "consequents",
        "antecedent_support",
        "consequent_support",
        "support",
        "confidence",
        "lift",
        "leverage",
        "conviction",
        "score",
    ]
    rules = rules[keep_cols].sort_values(
        by=["lift", "confidence", "support"], ascending=False
    ).reset_index(drop=True)

    rules.to_parquet(models_dir / "rules.parquet", index=False)

    # Itens frequentes e top_items para autocomplete e fallback
    item_counts = baskets_df.explode("items")["items"].value_counts()
    rule_items = set()
    for ant, con in zip(rules["antecedents"], rules["consequents"]):
        rule_items.update(ant)
        rule_items.update(con)

    items_payload = [
        {
            "name": str(name),
            "count": int(cnt),
            "support": round(float(cnt) / n_baskets, 6),
            "in_rules": str(name) in rule_items,
        }
        for name, cnt in item_counts.items()
    ]
    with (models_dir / "items.json").open("w", encoding="utf-8") as f:
        json.dump(items_payload, f, ensure_ascii=False, indent=2)

    top_items_payload = items_payload[:20]
    with (models_dir / "top_items.json").open("w", encoding="utf-8") as f:
        json.dump(top_items_payload, f, ensure_ascii=False, indent=2)

    metrics_payload = {
        "n_baskets": n_baskets,
        "n_distinct_items": len(items_payload),
        "n_items_in_rules": len(rule_items),
        "min_support": min_support,
        "min_confidence": min_confidence,
        "min_lift": min_lift,
        "n_frequent_itemsets": int(len(freq_itemsets)),
        "n_rules": int(len(rules)),
        "sweep": sweep_df.to_dict(orient="records"),
    }
    with (models_dir / "mining_metrics.json").open("w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, ensure_ascii=False, indent=2)

    return metrics_payload


def main() -> None:
    """Ponto de entrada CLI para mineração e exportação dos artefatos."""
    parser = argparse.ArgumentParser(
        description="Minera regras FP-Growth e exporta artefatos em models/."
    )
    parser.add_argument("--min-support", type=float, default=0.015)
    parser.add_argument("--min-confidence", type=float, default=0.40)
    parser.add_argument("--min-lift", type=float, default=1.0)
    args = parser.parse_args()

    result = mine_and_export(
        min_support=args.min_support,
        min_confidence=args.min_confidence,
        min_lift=args.min_lift,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
