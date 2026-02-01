import asyncio
import random
from enum import Enum
from datetime import datetime

from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel


class ServerMode(str, Enum):
    HEALTHY = "healthy"
    FAILING = "failing"
    INTERMITTENT = "intermittent"
    TIMEOUT = "timeout"


class ServerConfig(BaseModel):
    mode: ServerMode = ServerMode.HEALTHY
    failure_rate: float = 0.5
    timeout_seconds: float = 60


config = ServerConfig()
received_webhooks = []

app = FastAPI(title="Mock Customer Webhook Server")


@app.get("/")
async def root():
    return {
        "service": "Mock Customer Webhook Server",
        "mode": config.mode.value,
        "received_webhooks": len(received_webhooks)
    }


@app.get("/config")
async def get_config():
    return config


@app.post("/config")
async def set_config(new_config: ServerConfig):
    global config
    config = new_config
    return {"status": "updated", "config": config}


@app.post("/webhook")
async def receive_webhook(request: Request):
    body = await request.json()
    headers = dict(request.headers)

    event_id = headers.get("x-webhook-event-id", "unknown")
    event_type = headers.get("x-webhook-event-type", "unknown")
    attempt = headers.get("x-webhook-attempt", "1")
    is_replay = headers.get("x-webhook-replay", "false")
    signature = headers.get("x-webhook-signature", "none")

    webhook_record = {
        "received_at": datetime.utcnow().isoformat(),
        "event_id": event_id,
        "event_type": event_type,
        "attempt": attempt,
        "is_replay": is_replay,
        "signature": signature,
        "payload": body,
        "mode": config.mode.value
    }

    if config.mode == ServerMode.FAILING:
        webhook_record["status"] = "rejected"
        received_webhooks.append(webhook_record)
        raise HTTPException(status_code=500, detail="Server error - configured to fail")

    if config.mode == ServerMode.INTERMITTENT:
        if random.random() < config.failure_rate:
            webhook_record["status"] = "rejected"
            received_webhooks.append(webhook_record)
            raise HTTPException(status_code=500, detail="Intermittent server error")

    if config.mode == ServerMode.TIMEOUT:
        await asyncio.sleep(config.timeout_seconds)

    webhook_record["status"] = "accepted"
    received_webhooks.append(webhook_record)

    return {
        "status": "accepted",
        "event_id": event_id,
        "processed_at": datetime.utcnow().isoformat()
    }


@app.get("/webhooks")
async def list_webhooks():
    return {"total": len(received_webhooks), "webhooks": received_webhooks}


@app.delete("/webhooks")
async def clear_webhooks():
    global received_webhooks
    received_webhooks = []
    return {"status": "cleared"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
