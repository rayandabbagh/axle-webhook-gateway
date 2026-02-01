import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


@pytest.mark.asyncio
async def test_create_event(client: AsyncClient):
    event_data = {
        "event_type": "policy.cancelled",
        "payload": {"policy_id": "pol_test123", "exposure_amount": 20000},
        "target_url": "http://localhost:9999/webhook",
        "idempotency_key": "test_key_001"
    }
    response = await client.post("/events", json=event_data)
    assert response.status_code == 201
    data = response.json()
    assert data["event_type"] == "policy.cancelled"
    assert data["idempotency_key"] == "test_key_001"


@pytest.mark.asyncio
async def test_idempotency(client: AsyncClient):
    event_data = {
        "event_type": "policy.updated",
        "payload": {"policy_id": "pol_123"},
        "target_url": "http://localhost:9999/webhook",
        "idempotency_key": "idempotent_key_001"
    }
    response1 = await client.post("/events", json=event_data)
    response2 = await client.post("/events", json=event_data)
    assert response1.json()["id"] == response2.json()["id"]


@pytest.mark.asyncio
async def test_list_events(client: AsyncClient):
    for i in range(3):
        await client.post("/events", json={
            "event_type": "policy.cancelled",
            "payload": {"policy_id": f"pol_{i}"},
            "target_url": "http://localhost:9999/webhook",
            "idempotency_key": f"list_test_{i}"
        })
    response = await client.get("/events")
    assert response.status_code == 200
    assert response.json()["total"] >= 3


@pytest.mark.asyncio
async def test_get_event_by_id(client: AsyncClient):
    create_response = await client.post("/events", json={
        "event_type": "policy.expired",
        "payload": {"policy_id": "pol_specific"},
        "target_url": "http://localhost:9999/webhook",
        "idempotency_key": "specific_event_001"
    })
    event_id = create_response.json()["id"]
    response = await client.get(f"/events/{event_id}")
    assert response.status_code == 200
    assert response.json()["id"] == event_id


@pytest.mark.asyncio
async def test_get_nonexistent_event(client: AsyncClient):
    response = await client.get("/events/nonexistent-id-12345")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_stats_endpoint(client: AsyncClient):
    response = await client.get("/stats")
    assert response.status_code == 200
    data = response.json()
    assert "total_events" in data
    assert "success_rate" in data
