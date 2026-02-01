from datetime import datetime
from typing import Optional, List, Any, Dict
from pydantic import BaseModel, Field
from enum import Enum


class DeliveryStatusEnum(str, Enum):
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"
    RETRYING = "retrying"


class EventStatusEnum(str, Enum):
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"


class WebhookEventCreate(BaseModel):
    event_type: str = Field(..., description="Type of event")
    payload: Dict[str, Any] = Field(..., description="Event payload data")
    target_url: str = Field(..., description="Customer webhook URL")
    idempotency_key: Optional[str] = Field(None, description="Unique key to prevent duplicates")


class ReplayRequest(BaseModel):
    force: bool = Field(False, description="Force replay even if already delivered")


class DeliveryAttemptResponse(BaseModel):
    id: str
    attempt_number: int
    status: DeliveryStatusEnum
    response_status_code: Optional[int]
    response_body: Optional[str]
    error_message: Optional[str]
    attempted_at: datetime
    duration_ms: Optional[int]

    class Config:
        from_attributes = True


class WebhookEventResponse(BaseModel):
    id: str
    idempotency_key: str
    event_type: str
    payload: Dict[str, Any]
    target_url: str
    status: EventStatusEnum
    retry_count: int
    next_retry_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    delivered_at: Optional[datetime]
    signature: Optional[str]
    delivery_attempts: List[DeliveryAttemptResponse] = []

    class Config:
        from_attributes = True


class WebhookEventSummary(BaseModel):
    id: str
    idempotency_key: str
    event_type: str
    status: EventStatusEnum
    retry_count: int
    created_at: datetime
    delivered_at: Optional[datetime]

    class Config:
        from_attributes = True


class EventListResponse(BaseModel):
    events: List[WebhookEventSummary]
    total: int
    page: int
    page_size: int


class GatewayStats(BaseModel):
    total_events: int
    pending_events: int
    delivered_events: int
    failed_events: int
    total_delivery_attempts: int
    success_rate: float


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
