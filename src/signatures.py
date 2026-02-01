import hmac
import hashlib
import json
from typing import Dict, Any

from src.config import settings


def generate_signature(payload: Dict[str, Any], secret: str = None) -> str:
    if secret is None:
        secret = settings.WEBHOOK_SECRET
    payload_bytes = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    signature = hmac.new(secret.encode('utf-8'), payload_bytes, hashlib.sha256).hexdigest()
    return f"sha256={signature}"


def verify_signature(payload: Dict[str, Any], signature: str, secret: str = None) -> bool:
    if secret is None:
        secret = settings.WEBHOOK_SECRET
    expected_signature = generate_signature(payload, secret)
    return hmac.compare_digest(expected_signature, signature)
