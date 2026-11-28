"""Backend FastAPI para inferência de recomendações e dashboard de regras FP-Growth."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.recommender import RuleRecommender

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
METRICS_PATH = Path("models/mining_metrics.json")
ASSET_VERSION = "3"


class RecommendRequest(BaseModel):
    """Payload de entrada para o endpoint de recomendação."""

    items: list[str] = Field(
        default_factory=list,
        description="Lista de descrições de produtos atualmente no carrinho.",
    )
    top_n: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Quantidade máxima de itens recomendados.",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Carrega regras e artefatos em memória uma única vez no boot do servidor."""
    app.state.recommender = RuleRecommender()
    if METRICS_PATH.exists():
        with METRICS_PATH.open("r", encoding="utf-8") as f:
            app.state.mining_metrics = json.load(f)
    else:
        app.state.mining_metrics = {}
    yield


app = FastAPI(
    title="Online Retail FP-Growth Recommender",
    description=(
        "Sistema de recomendação baseado em regras de associação mineradas com "
        "FP-Growth sobre o dataset Online Retail (UCI)."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _get_recommender() -> RuleRecommender:
    """Obtém a instância carregada do recomendador no estado da aplicação."""
    recommender: RuleRecommender | None = getattr(app.state, "recommender", None)
    if recommender is None:
        raise HTTPException(status_code=503, detail="Modelo ainda não carregado.")
    return recommender


@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def read_root() -> HTMLResponse:
    """Serve a interface web com contadores iniciais e cache-busting."""
    recommender = _get_recommender()
    html = (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")
    initial_badge = (
        f"{len(recommender.rules)} regras · "
        f"{len(recommender.items):,} itens".replace(",", ".")
    )
    html = html.replace("__HEADER_META__", initial_badge).replace(
        "__ASSET_VERSION__", ASSET_VERSION
    )
    return HTMLResponse(
        content=html,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@app.api_route("/health", methods=["GET", "HEAD"])
def health_check() -> dict[str, Any]:
    """Health check utilizado pelo Render e monitoramento local."""
    recommender = _get_recommender()
    return {
        "status": "ok",
        "rules_loaded": len(recommender.rules),
        "items_loaded": len(recommender.items),
    }


@app.get("/api/items")
def list_items(
    q: str | None = Query(default=None, description="Filtro opcional por substring"),
    limit: int = Query(default=3000, ge=1, le=5000),
) -> dict[str, Any]:
    """Retorna a lista de itens disponíveis para autocomplete no carrinho."""
    recommender = _get_recommender()
    items = recommender.items
    if q:
        needle = q.strip().upper()
        items = [it for it in items if needle in it["name"]]
    sliced = items[:limit]
    return {
        "total": len(items),
        "items": [it["name"] for it in sliced],
        "details": sliced,
    }


@app.post("/api/recommend")
def recommend_items(payload: RecommendRequest) -> dict[str, Any]:
    """Infere recomendações de produtos para um carrinho usando regras FP-Growth."""
    recommender = _get_recommender()
    return recommender.recommend(cart_items=payload.items, top_n=payload.top_n)


@app.get("/api/rules")
def get_rules(
    item: str | None = Query(default=None, description="Filtrar por nome do item"),
    min_lift: float = Query(default=1.0, ge=0.0),
    min_conf: float = Query(default=0.0, ge=0.0, le=1.0),
    sort: Literal["lift", "confidence", "support", "score"] = Query(default="lift"),
    limit: int = Query(default=200, ge=1, le=1000),
) -> dict[str, Any]:
    """Retorna regras filtradas e metadados de mineração para o dashboard."""
    recommender = _get_recommender()
    filtered = recommender.filter_rules(
        item=item,
        min_lift=min_lift,
        min_conf=min_conf,
        sort_by=sort,
        limit=limit,
    )
    metrics = getattr(app.state, "mining_metrics", {})
    return {
        "total_rules": len(recommender.rules),
        "returned_count": len(filtered),
        "metrics_summary": {
            "n_baskets": metrics.get("n_baskets"),
            "n_distinct_items": metrics.get("n_distinct_items"),
            "min_support": metrics.get("min_support"),
            "min_confidence": metrics.get("min_confidence"),
            "n_frequent_itemsets": metrics.get("n_frequent_itemsets"),
        },
        "rules": filtered,
    }
