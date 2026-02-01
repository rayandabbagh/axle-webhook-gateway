import pytest
import json
from unittest.mock import AsyncMock, patch, MagicMock
import httpx

from src.delivery import DeliveryService
from src.database import WebhookEvent, EventStatus, DeliveryStatus
from src.config import settings


class TestRetryLogic:
    def test_initial_retry_delay(self):
        service = DeliveryService(MagicMock())
        delay = service.calculate_next_retry_delay(0)
        assert delay == settings.INITIAL_RETRY_DELAY_SECONDS

    def test_exponential_backoff(self):
        service = DeliveryService(MagicMock())
        delays = [service.calculate_next_retry_delay(i) for i in range(5)]
        for i in range(1, len(delays)):
            assert delays[i] >= delays[i-1]

    def test_max_delay_cap(self):
        service = DeliveryService(MagicMock())
        delay = service.calculate_next_retry_delay(100)
        assert delay <= settings.MAX_RETRY_DELAY_SECONDS


class TestDeliveryAttempts:
    @pytest.mark.asyncio
    async def test_delivery_success(self, test_session):
        event = WebhookEvent(
            idempotency_key="test_success_001",
            event_type="policy.cancelled",
            payload=json.dumps({"policy_id": "pol_123"}),
            target_url="http://localhost:9999/webhook",
            status=EventStatus.PENDING
        )
        test_session.add(event)
        await test_session.commit()
        await test_session.refresh(event)

        service = DeliveryService(test_session)
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = '{"status": "ok"}'

        with patch.object(httpx.AsyncClient, 'post', new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_response
            success, attempt = await service.deliver_webhook(event)

        assert success is True
        assert event.status == EventStatus.DELIVERED

    @pytest.mark.asyncio
    async def test_delivery_failure(self, test_session):
        event = WebhookEvent(
            idempotency_key="test_failure_001",
            event_type="policy.cancelled",
            payload=json.dumps({"policy_id": "pol_456"}),
            target_url="http://localhost:9999/webhook",
            status=EventStatus.PENDING
        )
        test_session.add(event)
        await test_session.commit()
        await test_session.refresh(event)

        service = DeliveryService(test_session)
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = 'Error'

        with patch.object(httpx.AsyncClient, 'post', new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_response
            success, attempt = await service.deliver_webhook(event)

        assert success is False
        assert attempt.status == DeliveryStatus.FAILED

    @pytest.mark.asyncio
    async def test_timeout_handling(self, test_session):
        event = WebhookEvent(
            idempotency_key="test_timeout_001",
            event_type="policy.cancelled",
            payload=json.dumps({"policy_id": "pol_789"}),
            target_url="http://localhost:9999/webhook",
            status=EventStatus.PENDING
        )
        test_session.add(event)
        await test_session.commit()
        await test_session.refresh(event)

        service = DeliveryService(test_session)

        with patch.object(httpx.AsyncClient, 'post', new_callable=AsyncMock) as mock_post:
            mock_post.side_effect = httpx.TimeoutException("Timeout")
            success, attempt = await service.deliver_webhook(event)

        assert success is False
        assert "timed out" in attempt.error_message.lower()
