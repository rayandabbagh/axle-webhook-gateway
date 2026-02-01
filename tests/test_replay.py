import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_replay_event(client: AsyncClient):
    create_response = await client.post("/events", json={
        "event_type": "policy.cancelled",
        "payload": {"policy_id": "pol_replay"},
        "target_url": "http://localhost:9999/webhook",
        "idempotency_key": "replay_test_001"
    })
    event_id = create_response.json()["id"]
    initial_attempts = len(create_response.json()["delivery_attempts"])

    replay_response = await client.post(f"/events/{event_id}/replay", json={"force": True})
    assert replay_response.status_code == 200
    assert len(replay_response.json()["delivery_attempts"]) > initial_attempts


@pytest.mark.asyncio
async def test_replay_nonexistent_event(client: AsyncClient):
    response = await client.post("/events/nonexistent-id/replay")
    assert response.status_code == 404
