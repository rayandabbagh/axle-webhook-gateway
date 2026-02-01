import json
import asyncio
from datetime import datetime, timedelta
from typing import Optional, Tuple
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from src.database import WebhookEvent, DeliveryAttempt, EventStatus, DeliveryStatus
from src.config import settings
from src.signatures import generate_signature


class DeliveryService:
    def __init__(self, session: AsyncSession):
        self.session = session

    def calculate_next_retry_delay(self, attempt_number: int) -> float:
        delay = settings.INITIAL_RETRY_DELAY_SECONDS * (
            settings.RETRY_BACKOFF_MULTIPLIER ** attempt_number
        )
        return min(delay, settings.MAX_RETRY_DELAY_SECONDS)

    async def deliver_webhook(
        self,
        event: WebhookEvent,
        is_replay: bool = False
    ) -> Tuple[bool, Optional[DeliveryAttempt]]:
        attempt_number = event.retry_count + 1
        payload = json.loads(event.payload)
        signature = generate_signature(payload)

        headers = {
            "Content-Type": "application/json",
            "X-Webhook-Signature": signature,
            "X-Webhook-Event-Type": event.event_type,
            "X-Webhook-Event-ID": event.id,
            "X-Webhook-Timestamp": datetime.utcnow().isoformat(),
            "X-Webhook-Attempt": str(attempt_number),
            "X-Webhook-Idempotency-Key": event.idempotency_key,
        }

        if is_replay:
            headers["X-Webhook-Replay"] = "true"

        attempt = DeliveryAttempt(
            event_id=event.id,
            attempt_number=attempt_number,
            status=DeliveryStatus.PENDING
        )

        start_time = datetime.utcnow()

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    event.target_url,
                    json=payload,
                    headers=headers,
                    timeout=settings.WEBHOOK_TIMEOUT_SECONDS
                )

            end_time = datetime.utcnow()
            duration_ms = int((end_time - start_time).total_seconds() * 1000)

            attempt.response_status_code = response.status_code
            attempt.response_body = response.text[:1000] if response.text else None
            attempt.duration_ms = duration_ms

            if 200 <= response.status_code < 300:
                attempt.status = DeliveryStatus.DELIVERED
                event.status = EventStatus.DELIVERED
                event.delivered_at = datetime.utcnow()
                event.signature = signature
                success = True
            else:
                attempt.status = DeliveryStatus.FAILED
                attempt.error_message = f"Received non-2xx status code: {response.status_code}"
                success = False

        except httpx.TimeoutException:
            attempt.status = DeliveryStatus.FAILED
            attempt.error_message = f"Request timed out after {settings.WEBHOOK_TIMEOUT_SECONDS}s"
            success = False

        except httpx.ConnectError as e:
            attempt.status = DeliveryStatus.FAILED
            attempt.error_message = f"Connection error: {str(e)}"
            success = False

        except Exception as e:
            attempt.status = DeliveryStatus.FAILED
            attempt.error_message = f"Unexpected error: {str(e)}"
            success = False

        event.retry_count = attempt_number

        if not success:
            if attempt_number >= settings.MAX_RETRY_ATTEMPTS:
                event.status = EventStatus.FAILED
                attempt.error_message = f"{attempt.error_message} (max retries exhausted)"
            else:
                event.status = EventStatus.PENDING
                delay = self.calculate_next_retry_delay(attempt_number)
                event.next_retry_at = datetime.utcnow() + timedelta(seconds=delay)

        self.session.add(attempt)
        await self.session.commit()
        await self.session.refresh(attempt)

        return success, attempt

    async def process_pending_events(self) -> int:
        now = datetime.utcnow()
        result = await self.session.execute(
            select(WebhookEvent)
            .where(WebhookEvent.status == EventStatus.PENDING)
            .where(
                (WebhookEvent.next_retry_at == None) |
                (WebhookEvent.next_retry_at <= now)
            )
            .options(selectinload(WebhookEvent.delivery_attempts))
        )
        events = result.scalars().all()

        processed = 0
        for event in events:
            await self.deliver_webhook(event)
            processed += 1

        return processed


async def retry_worker(session_factory):
    while True:
        try:
            async with session_factory() as session:
                service = DeliveryService(session)
                await service.process_pending_events()
        except Exception:
            pass
        await asyncio.sleep(1)
