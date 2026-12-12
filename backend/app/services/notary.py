"""HMAC notary signature."""
import hmac
import hashlib
from app.config import settings

def notary_sig(tenant_id: str, seal_id: str, seal_hash_val: str, received_at_iso: str) -> str:
    key_hex = settings.notary_hmac_key
    msg = f"{tenant_id}|{seal_id}|{seal_hash_val}|{received_at_iso}".encode()
    return hmac.new(bytes.fromhex(key_hex), msg, hashlib.sha256).hexdigest()

def verify_notary_sig(tenant_id: str, seal_id: str, seal_hash_val: str, received_at_iso: str, sig: str) -> bool:
    expected = notary_sig(tenant_id, seal_id, seal_hash_val, received_at_iso)
    return hmac.compare_digest(expected, sig)
