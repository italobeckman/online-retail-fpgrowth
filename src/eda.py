"""Análise Exploratória de Dados (EDA) e geração de gráficos do Online Retail."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from src.preprocess import (
    DEFAULT_BASKETS_PARQUET,
    DEFAULT_CLEAN_PARQUET,
    load_raw_dataset,
)

FIGURES_DIR = Path("relatorio/figures")


def generate_eda_report(
    figures_dir: Path = FIGURES_DIR,
    clean_parquet: Path = DEFAULT_CLEAN_PARQUET,
    baskets_parquet: Path = DEFAULT_BASKETS_PARQUET,
) -> dict[str, object]:
    """Gera os gráficos exploratórios em PNG e retorna métricas resumidas."""
    figures_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", context="notebook")

    raw_df = load_raw_dataset()
    clean_df = pd.read_parquet(clean_parquet)
    baskets_df = pd.read_parquet(baskets_parquet)

    # Estatísticas gerais do dataset bruto e limpo
    raw_invoices = raw_df["InvoiceNo"].astype(str)
    non_null_desc = raw_df["Description"].dropna().astype(str)
    top_countries = (
        raw_df.groupby("Country")["InvoiceNo"]
        .nunique()
        .sort_values(ascending=False)
        .head(10)
    )

    # 1. Gráfico: Top 20 itens mais frequentes (por quantidade de cestas no UK limpo)
    exploded = baskets_df.explode("items")
    top20 = exploded["items"].value_counts().head(20).sort_values(ascending=True)

    fig, ax = plt.subplots(figsize=(10, 7))
    top20.plot(kind="barh", ax=ax, color="#2563eb")
    ax.set_title("Top 20 Itens Mais Frequentes (Cestas do Reino Unido)")
    ax.set_xlabel("Número de Notas Fiscais (Cestas)")
    ax.set_ylabel("")
    plt.tight_layout()
    fig.savefig(figures_dir / "eda_top20_items.png", dpi=180)
    plt.close(fig)

    # 2. Gráfico: Distribuição da quantidade de itens por transação
    basket_sizes = baskets_df["items"].map(len)
    fig, ax = plt.subplots(figsize=(9, 4.8))
    clipped = basket_sizes.clip(upper=60)
    ax.hist(clipped, bins=30, color="#0d9488", edgecolor="white")
    ax.axvline(basket_sizes.mean(), color="#dc2626", linestyle="--", label=f"Média: {basket_sizes.mean():.1f}")
    ax.axvline(basket_sizes.median(), color="#f59e0b", linestyle=":", linewidth=2, label=f"Mediana: {basket_sizes.median():.0f}")
    ax.set_title("Distribuição do Tamanho das Cestas (limitado a 60+ para visualização)")
    ax.set_xlabel("Itens distintos por nota fiscal")
    ax.set_ylabel("Quantidade de cestas")
    ax.legend()
    plt.tight_layout()
    fig.savefig(figures_dir / "eda_basket_size_hist.png", dpi=180)
    plt.close(fig)

    # 3. Gráfico: Transações por país (Top 10 no dataset bruto)
    fig, ax = plt.subplots(figsize=(9, 4.8))
    top_countries.sort_values(ascending=True).plot(kind="barh", ax=ax, color="#4f46e5")
    ax.set_title("Top 10 Países por Número de Notas Fiscais (Dataset Bruto)")
    ax.set_xlabel("Notas fiscais distintas")
    ax.set_ylabel("")
    plt.tight_layout()
    fig.savefig(figures_dir / "eda_countries.png", dpi=180)
    plt.close(fig)

    # 4. Gráfico: Heatmap de coocorrência dos Top 15 itens
    top15_items = exploded["items"].value_counts().head(15).index.tolist()
    short_labels = [item[:26] + "..." if len(item) > 26 else item for item in top15_items]
    filtered_exp = exploded[exploded["items"].isin(top15_items)]
    mat = pd.crosstab(filtered_exp["InvoiceNo"], filtered_exp["items"])
    mat = mat.reindex(columns=top15_items, fill_value=0)
    coocc = mat.T.dot(mat).to_numpy(copy=True)
    np.fill_diagonal(coocc, 0)
    coocc_df = pd.DataFrame(coocc, index=top15_items, columns=top15_items)

    fig, ax = plt.subplots(figsize=(11, 9))
    sns.heatmap(
        coocc_df,
        xticklabels=short_labels,
        yticklabels=short_labels,
        cmap="YlGnBu",
        annot=True,
        fmt="d",
        annot_kws={"size": 7},
        ax=ax,
    )
    ax.set_title("Matriz de Coocorrência dos Top 15 Itens (diagonal zerada)")
    plt.xticks(rotation=45, ha="right", fontsize=8)
    plt.yticks(fontsize=8)
    plt.tight_layout()
    fig.savefig(figures_dir / "eda_cooccurrence_heatmap.png", dpi=180)
    plt.close(fig)

    summary = {
        "raw_rows": int(len(raw_df)),
        "raw_invoices": int(raw_invoices.nunique()),
        "raw_stock_codes": int(raw_df["StockCode"].astype(str).nunique()),
        "raw_descriptions": int(non_null_desc.nunique()),
        "raw_customers": int(raw_df["CustomerID"].nunique()),
        "raw_countries": int(raw_df["Country"].nunique()),
        "missing_customer_id": int(raw_df["CustomerID"].isna().sum()),
        "missing_description": int(raw_df["Description"].isna().sum()),
        "cancelled_rows": int(raw_invoices.str.upper().str.startswith("C").sum()),
        "qty_le_zero": int((raw_df["Quantity"] <= 0).sum()),
        "price_le_zero": int((raw_df["UnitPrice"] <= 0).sum()),
        "exact_duplicates": int(raw_df.duplicated().sum()),
        "clean_uk_rows": int(len(clean_df)),
        "final_baskets": int(len(baskets_df)),
        "final_distinct_items": int(exploded["items"].nunique()),
        "basket_size_min": int(basket_sizes.min()),
        "basket_size_median": float(basket_sizes.median()),
        "basket_size_mean": round(float(basket_sizes.mean()), 2),
        "basket_size_max": int(basket_sizes.max()),
        "top5_countries": {k: int(v) for k, v in top_countries.head(5).items()},
        "top10_items": {k: int(v) for k, v in exploded["items"].value_counts().head(10).items()},
    }
    return summary


if __name__ == "__main__":
    stats = generate_eda_report()
    print(json.dumps(stats, indent=2, ensure_ascii=False))
