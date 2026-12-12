"""Buyer 'now' (test-clock-aware) and billing period lookup."""
import time
from datetime import datetime, timezone
from typing import Optional, Tuple
from app.services.stripe_client import stripe_for

_clock_cache = {}  # clock_id -> (frozen_time, fetched_at)
CLOCK_CACHE_TTL = 5  # seconds

def buyer_now(buyer) -> datetime:
    """Return the buyer's 'now': test clock time or real UTC now."""
    if buyer.test_clock_id:
        return _get_clock_time(buyer.test_clock_id)
    return datetime.now(timezone.utc)

def _get_clock_time(clock_id: str) -> datetime:
    cached = _clock_cache.get(clock_id)
    if cached:
        frozen, fetched_at = cached
        elapsed = time.time() - fetched_at
        if elapsed < CLOCK_CACHE_TTL:
            return frozen
    client = stripe_for("B")
    clock = client.test_helpers.test_clocks.retrieve(clock_id)
    frozen = datetime.fromtimestamp(clock.frozen_time, tz=timezone.utc)
    _clock_cache[clock_id] = (frozen, time.time())
    return frozen

def invalidate_clock_cache(clock_id: str = None):
    if clock_id:
        _clock_cache.pop(clock_id, None)
    else:
        _clock_cache.clear()

def get_billing_period(buyer) -> Optional[Tuple[datetime, datetime]]:
    """Get current billing period from the buyer's Stripe subscription."""
    if not buyer.stripe_subscription_id:
        return None
    client = stripe_for("B")
    sub = client.subscriptions.retrieve(buyer.stripe_subscription_id, params={"expand": ["items"]})
    # Try subscription items first (current API)
    if sub.items and sub.items.data:
        item = sub.items.data[0]
        start = getattr(item, "current_period_start", None)
        end = getattr(item, "current_period_end", None)
        if start and end:
            return (
                datetime.fromtimestamp(start, tz=timezone.utc),
                datetime.fromtimestamp(end, tz=timezone.utc),
            )
    # Fallback to subscription level
    start = getattr(sub, "current_period_start", None)
    end = getattr(sub, "current_period_end", None)
    if start and end:
        return (
            datetime.fromtimestamp(start, tz=timezone.utc),
            datetime.fromtimestamp(end, tz=timezone.utc),
        )
    return None
