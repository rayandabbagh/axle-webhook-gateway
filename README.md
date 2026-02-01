# Axle Webhook Gateway

A reliable webhook delivery layer with retries, replay, and full observability.

## Problem

When Axle sends a `policy.cancelled` webhook, the customer must receive it. A missed webhook = $20,000+ in uninsured exposure.

But webhooks fail silently:
- Customer server down
- Network timeout
- 500 errors

**Without a reliability layer, critical alerts disappear.**

## Solution

```
Axle --> Gateway --> Customer
            |
            +-- persists every event
            +-- retries with exponential backoff
            +-- provides replay on demand
            +-- full audit trail
```

## Quick Start

```bash
# Install
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Terminal 1: Start gateway (port 8000)
make run-gateway

# Terminal 2: Start mock customer (port 8001)
make run-customer

# Terminal 3: Run demo
make demo
```

## API

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/events` | Send webhook event |
| `GET` | `/events/{id}` | Get event + delivery history |
| `POST` | `/events/{id}/replay` | Replay a failed event |
| `GET` | `/events` | List all events |
| `GET` | `/stats` | Delivery statistics |

## Demo Output

```
[1] Customer server goes DOWN
[2] Send policy.cancelled ($25,000 exposure)
    Status: pending (delivery failed)
[3] Event safely stored in gateway
[4] Customer server comes back UP
[5] Replay the event
    Status: delivered
[6] Full audit trail available
```

## Key Features

- **Persistence**: Events stored before delivery attempt
- **Retries**: Exponential backoff (1s, 2s, 4s, 8s...)
- **Idempotency**: Duplicate events handled via idempotency keys
- **Replay**: Re-deliver any event with one API call
- **Audit Trail**: Every delivery attempt logged with HTTP status, timing, errors
- **Signatures**: HMAC-SHA256 for webhook authenticity

## Project Structure

```
src/
  main.py        - FastAPI application
  delivery.py    - Retry logic + background worker
  database.py    - SQLAlchemy models
  schemas.py     - Pydantic models
  signatures.py  - HMAC signing
  config.py      - Settings

mock/
  customer_server.py  - Simulated customer (configurable failures)
  axle_simulator.py   - Simulates Axle sending events

tests/              - pytest test suite
```

## Tests

```bash
make test
```

## Configuration

Environment variables (optional):
- `MAX_RETRY_ATTEMPTS` - Default: 5
- `INITIAL_RETRY_DELAY_SECONDS` - Default: 1.0
- `WEBHOOK_TIMEOUT_SECONDS` - Default: 30.0
