import json
import uuid
import asyncio
from datetime import datetime
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Depends, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import func

from src.database import (
    init_db,
    get_session,
    async_session,
    WebhookEvent,
    DeliveryAttempt,
    EventStatus,
    DeliveryStatus
)
from src.schemas import (
    WebhookEventCreate,
    WebhookEventResponse,
    WebhookEventSummary,
    EventListResponse,
    ReplayRequest,
    GatewayStats,
    HealthResponse,
    DeliveryAttemptResponse,
    EventStatusEnum,
    DeliveryStatusEnum
)
from src.delivery import DeliveryService, retry_worker
from src.signatures import generate_signature
from src.config import settings


retry_task = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global retry_task
    await init_db()
    retry_task = asyncio.create_task(retry_worker(async_session))
    yield
    if retry_task:
        retry_task.cancel()
        try:
            await retry_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Axle Webhook Gateway",
    description="Reliable webhook delivery layer with retries, replay, and observability.",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check():
    return HealthResponse(status="healthy", version="1.0.0", database="connected")


@app.get("/stats", response_model=GatewayStats, tags=["Health"])
async def get_stats(session: AsyncSession = Depends(get_session)):
    total_result = await session.execute(select(func.count(WebhookEvent.id)))
    total_events = total_result.scalar() or 0

    pending_events = delivered_events = failed_events = 0
    for status in [EventStatus.PENDING, EventStatus.DELIVERED, EventStatus.FAILED]:
        result = await session.execute(
            select(func.count(WebhookEvent.id)).where(WebhookEvent.status == status)
        )
        count = result.scalar() or 0
        if status == EventStatus.PENDING:
            pending_events = count
        elif status == EventStatus.DELIVERED:
            delivered_events = count
        else:
            failed_events = count

    attempts_result = await session.execute(select(func.count(DeliveryAttempt.id)))
    total_attempts = attempts_result.scalar() or 0
    success_rate = (delivered_events / total_events * 100) if total_events > 0 else 0.0

    return GatewayStats(
        total_events=total_events,
        pending_events=pending_events,
        delivered_events=delivered_events,
        failed_events=failed_events,
        total_delivery_attempts=total_attempts,
        success_rate=round(success_rate, 2)
    )


@app.post("/events", response_model=WebhookEventResponse, status_code=201, tags=["Events"])
async def create_event(
    event_data: WebhookEventCreate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session)
):
    idempotency_key = event_data.idempotency_key or f"evt_{uuid.uuid4().hex[:16]}"

    existing = await session.execute(
        select(WebhookEvent)
        .where(WebhookEvent.idempotency_key == idempotency_key)
        .options(selectinload(WebhookEvent.delivery_attempts))
    )
    existing_event = existing.scalar_one_or_none()

    if existing_event:
        return _event_to_response(existing_event)

    event = WebhookEvent(
        idempotency_key=idempotency_key,
        event_type=event_data.event_type,
        payload=json.dumps(event_data.payload),
        target_url=event_data.target_url,
        status=EventStatus.PENDING
    )

    session.add(event)
    await session.commit()
    await session.refresh(event)

    delivery_service = DeliveryService(session)
    await delivery_service.deliver_webhook(event)

    await session.refresh(event)
    result = await session.execute(
        select(WebhookEvent)
        .where(WebhookEvent.id == event.id)
        .options(selectinload(WebhookEvent.delivery_attempts))
    )
    event = result.scalar_one()

    return _event_to_response(event)


@app.get("/events", response_model=EventListResponse, tags=["Events"])
async def list_events(
    status: Optional[EventStatusEnum] = Query(None),
    event_type: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_session)
):
    query = select(WebhookEvent)

    if status:
        query = query.where(WebhookEvent.status == status.value)
    if event_type:
        query = query.where(WebhookEvent.event_type == event_type)

    count_result = await session.execute(select(func.count()).select_from(query.subquery()))
    total = count_result.scalar() or 0

    query = query.order_by(WebhookEvent.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await session.execute(query)
    events = result.scalars().all()

    return EventListResponse(
        events=[
            WebhookEventSummary(
                id=e.id,
                idempotency_key=e.idempotency_key,
                event_type=e.event_type,
                status=EventStatusEnum(e.status.value),
                retry_count=e.retry_count,
                created_at=e.created_at,
                delivered_at=e.delivered_at
            )
            for e in events
        ],
        total=total,
        page=page,
        page_size=page_size
    )


@app.get("/events/{event_id}", response_model=WebhookEventResponse, tags=["Events"])
async def get_event(event_id: str, session: AsyncSession = Depends(get_session)):
    result = await session.execute(
        select(WebhookEvent)
        .where(WebhookEvent.id == event_id)
        .options(selectinload(WebhookEvent.delivery_attempts))
    )
    event = result.scalar_one_or_none()

    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    return _event_to_response(event)


@app.post("/events/{event_id}/replay", response_model=WebhookEventResponse, tags=["Events"])
async def replay_event(
    event_id: str,
    replay_request: ReplayRequest = ReplayRequest(),
    session: AsyncSession = Depends(get_session)
):
    result = await session.execute(
        select(WebhookEvent)
        .where(WebhookEvent.id == event_id)
        .options(selectinload(WebhookEvent.delivery_attempts))
    )
    event = result.scalar_one_or_none()

    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    if event.status == EventStatus.DELIVERED and not replay_request.force:
        raise HTTPException(status_code=400, detail="Event already delivered. Use force=true to replay anyway.")

    event.status = EventStatus.PENDING

    delivery_service = DeliveryService(session)
    await delivery_service.deliver_webhook(event, is_replay=True)

    await session.refresh(event)
    result = await session.execute(
        select(WebhookEvent)
        .where(WebhookEvent.id == event.id)
        .options(selectinload(WebhookEvent.delivery_attempts))
    )
    event = result.scalar_one()

    return _event_to_response(event)


def _event_to_response(event: WebhookEvent) -> WebhookEventResponse:
    return WebhookEventResponse(
        id=event.id,
        idempotency_key=event.idempotency_key,
        event_type=event.event_type,
        payload=json.loads(event.payload),
        target_url=event.target_url,
        status=EventStatusEnum(event.status.value),
        retry_count=event.retry_count,
        next_retry_at=event.next_retry_at,
        created_at=event.created_at,
        updated_at=event.updated_at,
        delivered_at=event.delivered_at,
        signature=event.signature,
        delivery_attempts=[
            DeliveryAttemptResponse(
                id=a.id,
                attempt_number=a.attempt_number,
                status=DeliveryStatusEnum(a.status.value),
                response_status_code=a.response_status_code,
                response_body=a.response_body,
                error_message=a.error_message,
                attempted_at=a.attempted_at,
                duration_ms=a.duration_ms
            )
            for a in event.delivery_attempts
        ]
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.HOST, port=settings.PORT)
