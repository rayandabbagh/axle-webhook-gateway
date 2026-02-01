import asyncio
import uuid
from datetime import datetime
from typing import Optional
import httpx


class AxleSimulator:
    def __init__(self, gateway_url: str = "http://localhost:8000"):
        self.gateway_url = gateway_url
        self.client = httpx.AsyncClient()

    async def close(self):
        await self.client.aclose()

    async def send_policy_cancelled(
        self,
        customer_webhook_url: str,
        policy_id: Optional[str] = None,
        account_id: Optional[str] = None,
        reason: str = "non_payment",
        exposure_amount: int = 20000
    ) -> dict:
        policy_id = policy_id or f"pol_{uuid.uuid4().hex[:8]}"
        account_id = account_id or f"acc_{uuid.uuid4().hex[:8]}"

        event = {
            "event_type": "policy.cancelled",
            "payload": {
                "policy_id": policy_id,
                "account_id": account_id,
                "carrier": "GEICO",
                "reason": reason,
                "cancelled_at": datetime.utcnow().isoformat() + "Z",
                "exposure_amount": exposure_amount,
            },
            "target_url": customer_webhook_url,
            "idempotency_key": f"evt_{uuid.uuid4().hex[:16]}"
        }

        response = await self.client.post(f"{self.gateway_url}/events", json=event)
        return response.json()

    async def send_policy_updated(
        self,
        customer_webhook_url: str,
        policy_id: Optional[str] = None,
        account_id: Optional[str] = None,
        changes: Optional[dict] = None
    ) -> dict:
        policy_id = policy_id or f"pol_{uuid.uuid4().hex[:8]}"
        account_id = account_id or f"acc_{uuid.uuid4().hex[:8]}"

        event = {
            "event_type": "policy.updated",
            "payload": {
                "policy_id": policy_id,
                "account_id": account_id,
                "carrier": "Progressive",
                "updated_at": datetime.utcnow().isoformat() + "Z",
                "changes": changes or {"coverage": "updated"}
            },
            "target_url": customer_webhook_url,
            "idempotency_key": f"evt_{uuid.uuid4().hex[:16]}"
        }

        response = await self.client.post(f"{self.gateway_url}/events", json=event)
        return response.json()

    async def send_policy_expired(
        self,
        customer_webhook_url: str,
        policy_id: Optional[str] = None,
        account_id: Optional[str] = None,
        exposure_amount: int = 15000
    ) -> dict:
        policy_id = policy_id or f"pol_{uuid.uuid4().hex[:8]}"
        account_id = account_id or f"acc_{uuid.uuid4().hex[:8]}"

        event = {
            "event_type": "policy.expired",
            "payload": {
                "policy_id": policy_id,
                "account_id": account_id,
                "carrier": "State Farm",
                "expired_at": datetime.utcnow().isoformat() + "Z",
                "exposure_amount": exposure_amount,
            },
            "target_url": customer_webhook_url,
            "idempotency_key": f"evt_{uuid.uuid4().hex[:16]}"
        }

        response = await self.client.post(f"{self.gateway_url}/events", json=event)
        return response.json()


async def main():
    simulator = AxleSimulator()
    try:
        result = await simulator.send_policy_cancelled(
            customer_webhook_url="http://localhost:8001/webhook",
            exposure_amount=25000
        )
        print(f"Event sent: {result['id']} - Status: {result['status']}")
    finally:
        await simulator.close()


if __name__ == "__main__":
    asyncio.run(main())
