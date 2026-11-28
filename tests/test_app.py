"""Testes automatizados do recomendador e dos endpoints FastAPI."""

from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["rules_loaded"] == 496
        assert body["items_loaded"] == 2811
        assert client.head("/health").status_code == 200


def test_root_html() -> None:
    with TestClient(app) as client:
        res = client.get("/")
        assert res.status_code == 200
        assert "Online Retail" in res.text
        assert "Dashboard de Regras" in res.text
        assert "496 regras" in res.text
        assert "__HEADER_META__" not in res.text
        assert "__ASSET_VERSION__" not in res.text
        assert client.head("/").status_code == 200


def test_items_autocomplete() -> None:
    with TestClient(app) as client:
        res = client.get("/api/items?q=TEACUP")
        assert res.status_code == 200
        body = res.json()
        assert body["total"] > 0
        assert any("TEACUP" in name for name in body["items"])


def test_recommend_with_matching_rule() -> None:
    with TestClient(app) as client:
        res = client.post(
            "/api/recommend",
            json={"items": ["GREEN REGENCY TEACUP AND SAUCER"], "top_n": 5},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["used_fallback"] is False
        assert body["matched_rules_count"] >= 3
        items = [rec["item"] for rec in body["recommendations"]]
        assert "ROSES REGENCY TEACUP AND SAUCER" in items
        assert "GREEN REGENCY TEACUP AND SAUCER" not in items


def test_recommend_fallback_when_no_rule_matches() -> None:
    with TestClient(app) as client:
        res = client.post(
            "/api/recommend",
            json={"items": ["PRODUTO INEXISTENTE"], "top_n": 4},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["used_fallback"] is True
        assert len(body["recommendations"]) == 4
        assert all(rec["source"] == "fallback" for rec in body["recommendations"])


def test_rules_filter_endpoint() -> None:
    with TestClient(app) as client:
        res = client.get("/api/rules?item=TEACUP&min_lift=5&min_conf=0.5&sort=lift&limit=20")
        assert res.status_code == 200
        body = res.json()
        assert body["total_rules"] == 496
        assert body["returned_count"] > 0
        for rule in body["rules"]:
            assert rule["lift"] >= 5.0
            assert rule["confidence"] >= 0.5
            assert any("TEACUP" in s for s in rule["antecedents"] + rule["consequents"])
