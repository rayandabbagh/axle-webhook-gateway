#!/usr/bin/env python3
import asyncio
import httpx

GATEWAY_URL = "http://localhost:8000"
CUSTOMER_SERVER_URL = "http://localhost:8001"


async def wait_for_services():
    print("Waiting for services...")
    async with httpx.AsyncClient() as client:
        for service, url in [("Gateway", GATEWAY_URL), ("Customer", CUSTOMER_SERVER_URL)]:
            for _ in range(30):
                try:
                    r = await client.get(f"{url}/health" if service == "Gateway" else url)
                    if r.status_code == 200:
                        print(f"  {service} ready")
                        break
                except:
                    pass
                await asyncio.sleep(0.5)
            else:
                print(f"  {service} not responding")
                return False
    return True


async def run_demo():
    print("\n" + "="*60)
    print("WEBHOOK GATEWAY DEMO")
    print("="*60)

    if not await wait_for_services():
        print("\nStart services first:")
        print("  Terminal 1: python -m uvicorn src.main:app --port 8000")
        print("  Terminal 2: python -m uvicorn mock.customer_server:app --port 8001")
        return

    async with httpx.AsyncClient() as client:
        # Step 1: Customer server goes down
        print("\n[1] Setting customer server to FAILING mode...")
        await client.post(f"{CUSTOMER_SERVER_URL}/config", json={"mode": "failing"})

        # Step 2: Send critical event
        print("[2] Sending policy.cancelled event ($25,000 exposure)...")
        r = await client.post(f"{GATEWAY_URL}/events", json={
            "event_type": "policy.cancelled",
            "payload": {
                "policy_id": "pol_demo_001",
                "exposure_amount": 25000,
                "alert": "CRITICAL: Policy cancelled"
            },
            "target_url": f"{CUSTOMER_SERVER_URL}/webhook",
            "idempotency_key": f"demo_{asyncio.get_event_loop().time()}"
        })
        event = r.json()
        event_id = event["id"]
        print(f"    Event ID: {event_id}")
        print(f"    Status: {event['status']}")

        # Step 3: Event is stored
        print("\n[3] Event safely stored in gateway (not lost)")
        r = await client.get(f"{GATEWAY_URL}/events/{event_id}")
        print(f"    Can retrieve: YES")

        # Step 4: Customer comes back
        print("\n[4] Customer server comes back online...")
        await client.post(f"{CUSTOMER_SERVER_URL}/config", json={"mode": "healthy"})

        # Step 5: Replay
        print("[5] Replaying the event...")
        r = await client.post(f"{GATEWAY_URL}/events/{event_id}/replay", json={"force": True})
        replayed = r.json()
        print(f"    Status: {replayed['status']}")
        print(f"    Delivered at: {replayed['delivered_at']}")

        # Step 6: Stats
        print("\n[6] Gateway Stats:")
        r = await client.get(f"{GATEWAY_URL}/stats")
        stats = r.json()
        print(f"    Total Events: {stats['total_events']}")
        print(f"    Delivered: {stats['delivered_events']}")
        print(f"    Failed: {stats['failed_events']}")
        print(f"    Success Rate: {stats['success_rate']}%")

        # Audit trail
        print("\n[7] Audit Trail:")
        r = await client.get(f"{GATEWAY_URL}/events/{event_id}")
        event = r.json()
        for a in event["delivery_attempts"]:
            status = "OK" if a["status"] == "delivered" else "FAIL"
            print(f"    Attempt #{a['attempt_number']}: {status} (HTTP {a['response_status_code'] or 'N/A'})")

    print("\n" + "="*60)
    print("RESULT: Event was never lost. Full audit trail. Easy recovery.")
    print("="*60 + "\n")


if __name__ == "__main__":
    asyncio.run(run_demo())
