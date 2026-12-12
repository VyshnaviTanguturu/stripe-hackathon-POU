"""The ONLY module that imports stripe; stripe_for(hat) helper."""
import stripe
from app.config import settings

def stripe_for(hat: str) -> stripe.StripeClient:
    """Return a StripeClient for the given hat ('A' or 'B').
    In the hackathon both hats share one sandbox key.
    """
    return stripe.StripeClient(settings.stripe_secret_key)
