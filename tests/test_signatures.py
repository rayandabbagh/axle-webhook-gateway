import pytest
from src.signatures import generate_signature, verify_signature


class TestSignatures:
    def test_signature_consistency(self):
        payload = {"policy_id": "pol_123"}
        sig1 = generate_signature(payload)
        sig2 = generate_signature(payload)
        assert sig1 == sig2

    def test_signature_format(self):
        signature = generate_signature({"test": "data"})
        assert signature.startswith("sha256=")
        assert len(signature) == len("sha256=") + 64

    def test_different_payloads(self):
        sig1 = generate_signature({"policy_id": "pol_123"})
        sig2 = generate_signature({"policy_id": "pol_456"})
        assert sig1 != sig2

    def test_verify_valid(self):
        payload = {"policy_id": "pol_verify"}
        secret = "test_secret"
        signature = generate_signature(payload, secret)
        assert verify_signature(payload, signature, secret) is True

    def test_verify_invalid(self):
        payload = {"policy_id": "pol_verify"}
        fake = "sha256=0000000000000000000000000000000000000000000000000000000000000000"
        assert verify_signature(payload, fake) is False
