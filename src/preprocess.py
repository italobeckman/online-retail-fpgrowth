"""Pré-processamento do dataset Online Retail (UCI) para mineração com FP-Growth.

Este módulo executa a leitura única do arquivo Excel (com cache em Parquet),
limpeza de inconsistências (cancelamentos, quantidades/preços inválidos,
descrições nulas e códigos não-produto), padronização textual, filtragem por país
(Reino Unido), montagem das cestas transacionais e codificação one-hot esparsa.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pandas as pd
from mlxtend.preprocessing import TransactionEncoder

DEFAULT_RAW_XLSX = Path("data/raw/Online Retail.xlsx")
DEFAULT_RAW_PARQUET = Path("data/processed/online_retail_raw.parquet")
DEFAULT_CLEAN_PARQUET = Path("data/processed/transactions_clean.parquet")
DEFAULT_BASKETS_PARQUET = Path("data/processed/baskets.parquet")

NON_PRODUCT_CODES = frozenset(
    {
        "POST",
        "D",
        "M",
        "DOT",
        "BANK CHARGES",
        "AMAZONFEE",
        "CRUK",
        "S",
        "C2",
        "B",
        "PADS",
    }
)


def load_raw_dataset(
    xlsx_path: Path = DEFAULT_RAW_XLSX,
    raw_parquet_path: Path = DEFAULT_RAW_PARQUET,
) -> pd.DataFrame:
    """Carrega o dataset bruto a partir do cache Parquet ou converte do Excel."""
    if raw_parquet_path.exists():
        return pd.read_parquet(raw_parquet_path)

    df = pd.read_excel(xlsx_path, dtype={"InvoiceNo": str, "StockCode": str})
    df["InvoiceNo"] = df["InvoiceNo"].astype(str)
    df["StockCode"] = df["StockCode"].astype(str)
    df["Description"] = df["Description"].where(
        df["Description"].isna(), df["Description"].astype(str)
    )
    raw_parquet_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(raw_parquet_path, index=False)
    return df


def clean_transactions(
    df: pd.DataFrame,
    country: str | None = "United Kingdom",
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Limpa transações inválidas, padroniza descrições e aplica filtros.

    Retorna o DataFrame limpo e um dicionário com a contagem de registros
    após cada etapa da limpeza para rastreabilidade no relatório.
    """
    stats: dict[str, int] = {"raw_rows": int(len(df))}

    clean = df.copy()
    clean["InvoiceNo"] = clean["InvoiceNo"].astype(str).str.strip()
    clean["StockCode"] = clean["StockCode"].astype(str).str.strip()

    # 1. Remover notas canceladas (InvoiceNo iniciado por 'C')
    clean = clean[~clean["InvoiceNo"].str.upper().str.startswith("C")]
    stats["after_cancel_removal"] = int(len(clean))

    # 2. Remover quantidades e preços unitários não positivos
    clean = clean[(clean["Quantity"] > 0) & (clean["UnitPrice"] > 0)]
    stats["after_qty_price_filter"] = int(len(clean))

    # 3. Remover descrições nulas ou vazias
    clean = clean[clean["Description"].notna()].copy()
    clean["Description"] = (
        clean["Description"]
        .astype(str)
        .str.strip()
        .str.upper()
        .str.replace(r"\s+", " ", regex=True)
    )
    clean = clean[clean["Description"] != ""]
    stats["after_description_filter"] = int(len(clean))

    # 4. Remover códigos que não representam produtos (taxas, frete, descontos, ajustes)
    clean = clean[~clean["StockCode"].str.upper().isin(NON_PRODUCT_CODES)]
    stats["after_non_product_removal"] = int(len(clean))

    # 5. Remover linhas duplicadas exatas após padronização
    clean = clean.drop_duplicates()
    stats["after_deduplication"] = int(len(clean))

    # 6. Filtrar país (Reino Unido concentra ~91% das transações)
    if country is not None:
        clean = clean[clean["Country"] == country]
    stats["after_country_filter"] = int(len(clean))

    return clean, stats


def build_baskets(
    clean_df: pd.DataFrame,
    min_item_freq: int = 20,
    min_basket_size: int = 2,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Agrupa transações por InvoiceNo e filtra itens raros e cestas unitárias."""
    grouped = (
        clean_df.groupby("InvoiceNo")["Description"]
        .apply(lambda s: sorted(set(s)))
        .reset_index(name="items")
    )
    stats: dict[str, int] = {
        "total_invoices_before_basket_filter": int(len(grouped)),
        "distinct_items_before_freq_filter": int(clean_df["Description"].nunique()),
    }

    # Frequência de documentos (em quantas notas cada item aparece)
    item_doc_freq = (
        grouped.explode("items")["items"].value_counts()
    )
    frequent_items = set(item_doc_freq[item_doc_freq >= min_item_freq].index)
    stats["items_kept_after_freq_filter"] = int(len(frequent_items))

    grouped["items"] = grouped["items"].apply(
        lambda items: [item for item in items if item in frequent_items]
    )
    grouped = grouped[grouped["items"].map(len) >= min_basket_size].reset_index(drop=True)
    stats["final_baskets"] = int(len(grouped))
    stats["avg_basket_size"] = round(float(grouped["items"].map(len).mean()), 2)

    return grouped, stats


def encode_baskets(baskets: list[list[str]], sparse: bool = True) -> pd.DataFrame:
    """Converte lista de cestas em matriz one-hot booleana (esparsa por padrão)."""
    te = TransactionEncoder()
    te_ary = te.fit(baskets).transform(baskets, sparse=sparse)
    if sparse:
        return pd.DataFrame.sparse.from_spmatrix(te_ary, columns=te.columns_)
    return pd.DataFrame(te_ary, columns=te.columns_)


def run_preprocessing(
    xlsx_path: Path = DEFAULT_RAW_XLSX,
    raw_parquet_path: Path = DEFAULT_RAW_PARQUET,
    clean_parquet_path: Path = DEFAULT_CLEAN_PARQUET,
    baskets_parquet_path: Path = DEFAULT_BASKETS_PARQUET,
    country: str | None = "United Kingdom",
    min_item_freq: int = 20,
    min_basket_size: int = 2,
) -> dict[str, Any]:
    """Executa o pipeline completo de pré-processamento e salva os Parquet."""
    raw_df = load_raw_dataset(xlsx_path=xlsx_path, raw_parquet_path=raw_parquet_path)
    clean_df, clean_stats = clean_transactions(raw_df, country=country)
    baskets_df, basket_stats = build_baskets(
        clean_df,
        min_item_freq=min_item_freq,
        min_basket_size=min_basket_size,
    )

    clean_parquet_path.parent.mkdir(parents=True, exist_ok=True)
    clean_df.to_parquet(clean_parquet_path, index=False)
    baskets_df.to_parquet(baskets_parquet_path, index=False)

    return {**clean_stats, **basket_stats}


def main() -> None:
    """Ponto de entrada CLI para rodar o pré-processamento."""
    parser = argparse.ArgumentParser(
        description="Pré-processa o dataset Online Retail para mineração FP-Growth."
    )
    parser.add_argument("--min-item-freq", type=int, default=20)
    parser.add_argument("--min-basket-size", type=int, default=2)
    args = parser.parse_args()

    summary = run_preprocessing(
        min_item_freq=args.min_item_freq,
        min_basket_size=args.min_basket_size,
    )
    for key, value in summary.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
