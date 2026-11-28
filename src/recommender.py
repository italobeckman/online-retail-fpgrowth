"""Motor de recomendação baseado em regras de associação FP-Growth."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

DEFAULT_RULES_PATH = Path("models/rules.parquet")
DEFAULT_TOP_ITEMS_PATH = Path("models/top_items.json")
DEFAULT_ITEMS_PATH = Path("models/items.json")


def _safe_float(value: float, cap: float | None = None) -> float | None:
    """Converte floats não finitos (inf/nan) para representação segura em JSON."""
    if value is None or math.isnan(value):
        return None
    if math.isinf(value):
        return cap
    return round(float(value), 6)


@dataclass(frozen=True)
class RuleRecord:
    """Representação em memória de uma regra de associação para matching rápido."""

    antecedents: frozenset[str]
    consequents: frozenset[str]
    antecedents_list: tuple[str, ...]
    consequents_list: tuple[str, ...]
    support: float
    confidence: float
    lift: float
    leverage: float
    conviction: float | None
    score: float

    def to_dict(self) -> dict[str, Any]:
        """Serializa a regra para resposta da API REST."""
        return {
            "antecedents": list(self.antecedents_list),
            "consequents": list(self.consequents_list),
            "support": round(self.support, 6),
            "confidence": round(self.confidence, 6),
            "lift": round(self.lift, 4),
            "leverage": round(self.leverage, 6),
            "conviction": round(self.conviction, 4) if self.conviction is not None else None,
            "score": round(self.score, 4),
        }


class RuleRecommender:
    """Sistema de recomendação de produtos via regras de associação e fallback."""

    def __init__(
        self,
        rules_path: Path = DEFAULT_RULES_PATH,
        top_items_path: Path = DEFAULT_TOP_ITEMS_PATH,
        items_path: Path = DEFAULT_ITEMS_PATH,
    ) -> None:
        self.rules_df = pd.read_parquet(rules_path)
        self.rules: list[RuleRecord] = [
            RuleRecord(
                antecedents=frozenset(row["antecedents"]),
                consequents=frozenset(row["consequents"]),
                antecedents_list=tuple(row["antecedents"]),
                consequents_list=tuple(row["consequents"]),
                support=float(row["support"]),
                confidence=float(row["confidence"]),
                lift=float(row["lift"]),
                leverage=float(row["leverage"]),
                conviction=_safe_float(float(row["conviction"]), cap=999.0),
                score=float(row["score"]),
            )
            for _, row in self.rules_df.iterrows()
        ]

        with top_items_path.open("r", encoding="utf-8") as f:
            self.top_items: list[dict[str, Any]] = json.load(f)

        if items_path.exists():
            with items_path.open("r", encoding="utf-8") as f:
                self.items: list[dict[str, Any]] = json.load(f)
        else:
            self.items = self.top_items

    def recommend(self, cart_items: list[str], top_n: int = 5) -> dict[str, Any]:
        """Retorna recomendações para o carrinho C buscando antecedente ⊆ C e consequente ⊄ C.

        Cada item candidato é pontuado pelo maior valor de (confiança × lift) entre as
        regras aplicáveis. Caso nenhuma regra case (ou haja menos que top_n candidatos),
        completa com os itens mais populares ausentes no carrinho (fallback).
        """
        normalized_cart = [item.strip().upper() for item in cart_items if item.strip()]
        cart_set = set(normalized_cart)

        # item -> (rank_tuple, best_rule)
        candidates: dict[str, tuple[tuple[float, float, float, float], RuleRecord]] = {}

        for rule in self.rules:
            if not rule.antecedents.issubset(cart_set):
                continue
            if rule.consequents.issubset(cart_set):
                continue

            rank_key = (rule.score, rule.confidence, rule.lift, rule.support)
            for item in rule.consequents:
                if item in cart_set:
                    continue
                current = candidates.get(item)
                if current is None or rank_key > current[0]:
                    candidates[item] = (rank_key, rule)

        ranked_candidates = sorted(
            candidates.items(),
            key=lambda kv: kv[1][0],
            reverse=True,
        )

        recommendations: list[dict[str, Any]] = []
        seen_items = set(cart_set)

        for item, (_, best_rule) in ranked_candidates[:top_n]:
            seen_items.add(item)
            recommendations.append(
                {
                    "item": item,
                    "source": "rule",
                    "score": round(best_rule.score, 4),
                    "rule": best_rule.to_dict(),
                }
            )

        used_fallback = len(recommendations) == 0
        if len(recommendations) < top_n:
            for pop in self.top_items:
                if len(recommendations) >= top_n:
                    break
                name = pop["name"]
                if name in seen_items:
                    continue
                seen_items.add(name)
                recommendations.append(
                    {
                        "item": name,
                        "source": "fallback",
                        "score": None,
                        "popularity": {
                            "count": pop["count"],
                            "support": pop["support"],
                        },
                        "rule": None,
                    }
                )

        return {
            "cart": normalized_cart,
            "top_n": top_n,
            "matched_rules_count": len(candidates),
            "used_fallback": used_fallback,
            "recommendations": recommendations,
        }

    def filter_rules(
        self,
        item: str | None = None,
        min_lift: float = 1.0,
        min_conf: float = 0.0,
        sort_by: str = "lift",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Filtra e ordena regras mineradas para exibição no dashboard."""
        query = item.strip().upper() if item else ""
        filtered = []
        for rule in self.rules:
            if rule.lift < min_lift or rule.confidence < min_conf:
                continue
            if query:
                all_items = rule.antecedents | rule.consequents
                if not any(query in prod for prod in all_items):
                    continue
            filtered.append(rule)

        valid_sort_keys = {
            "lift": lambda r: (r.lift, r.confidence, r.support),
            "confidence": lambda r: (r.confidence, r.lift, r.support),
            "support": lambda r: (r.support, r.lift, r.confidence),
            "score": lambda r: (r.score, r.lift, r.confidence),
        }
        key_fn = valid_sort_keys.get(sort_by, valid_sort_keys["lift"])
        filtered.sort(key=key_fn, reverse=True)
        return [r.to_dict() for r in filtered[:limit]]
