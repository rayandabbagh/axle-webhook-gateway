import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_complete_lifecycle(client: AsyncClient):
    create_response = await client.post("/events", json={
        "event_type": "policy.cancelled",
        "payload": {"policy_id": "pol_lifecycle", "exposure_amount": 20000},
        "target_url": "http://localhost:9999/webhook",
        "idempotency_key": "lifecycle_001"
    })
    assert create_response.status_code == 201
    event = create_response.json()
    event_id = event["id"]

    get_response = await client.get(f"/events/{event_id}")
    assert get_response.status_code == 200

    list_response = await client.get("/events")
    event_ids = [e["id"] for e in list_response.json()["events"]]
    assert event_id in event_ids

    replay_response = await client.post(f"/events/{event_id}/replay", json={"force": True})
    assert replay_response.status_code == 200


@pytest.mark.asyncio
async def test_event_persistence(client: AsyncClient):
    response = await client.post("/events", json={
        "event_type": "policy.expired",
        "payload": {"policy_id": "pol_persist"},
        "target_url": "http://localhost:9999/nonexistent",
        "idempotency_key": "persist_001"
    })
    event_id = response.json()["id"]

    get_response = await client.get(f"/events/{event_id}")
    assert get_response.status_code == 200
    assert len(get_response.json()["delivery_attempts"]) >= 1


@pytest.mark.asyncio
async def test_idempotency_prevents_duplicates(client: AsyncClient):
    key = "idem_e2e_001"
    r1 = await client.post("/events", json={
        "event_type": "policy.cancelled",
        "payload": {"policy_id": "pol_1"},
        "target_url": "http://localhost:9999/webhook",
        "idempotency_key": key
    })
    r2 = await client.post("/events", json={
        "event_type": "policy.cancelled",
        "payload": {"policy_id": "pol_2"},
        "target_url": "http://localhost:9999/webhook",
        "idempotency_key": key
    })
    assert r1.json()["id"] == r2.json()["id"]
