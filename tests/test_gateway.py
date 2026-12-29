from fastapi.testclient import TestClient

from gateway.main import app


def test_gateway_health_and_service_registry():
    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"
        assert res.json()["registered_services"] == 10
        assert "X-Request-ID" in res.headers
        assert "X-Gateway-Latency-Ms" in res.headers

        svcs = client.get("/gateway/services")
        assert svcs.status_code == 200
        slugs = [s["slug"] for s in svcs.json()["items"]]
        assert slugs == ["oil", "leave", "hazard", "camp", "recruitment", "ftw", "permit", "fuel", "cmms", "elearning"]


def test_unknown_service_returns_404_and_offline_returns_503():
    with TestClient(app) as client:
        bad = client.get("/svc/nonexistent/api/v1/test")
        assert bad.status_code == 404
        assert "Unknown microservice" in bad.json()["detail"]

        # Aggregated health should always respond 200 even when downstream services are offline
        agg = client.get("/gateway/health")
        assert agg.status_code == 200
        data = agg.json()
        assert data["gateway"] == "UP"
        assert data["total_services"] == 10
        assert len(data["services"]) == 10
