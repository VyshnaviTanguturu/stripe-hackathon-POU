"""Stripe setup script (S8.1) — idempotent."""
import sys
import os
import json
import time
from datetime import datetime, timezone
from typing import Optional

# Add parent to path so we can run as `python -m scripts.setup_stripe`
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "../../.env"))

from app.config import settings
from app.services.stripe_client import stripe_for
from app.db import SessionLocal
from app.models import Setting


def save_setting(db, key: str, value):
    """Upsert a setting."""
    existing = db.query(Setting).filter(Setting.key == key).first()
    if existing:
        existing.value = json.loads(json.dumps(value))  # ensure JSON serializable
    else:
        db.add(Setting(key=key, value=value))
    db.flush()


def get_setting(db, key: str):
    row = db.query(Setting).filter(Setting.key == key).first()
    return row.value if row else None


def find_or_create_product(client, name: str, pou_key: str) -> str:
    """Find product by metadata.pou_key or create it."""
    # Use list instead of search (search not available in all regions)
    products = client.products.list(params={"limit": 100, "active": True})
    for p in products.data:
        meta = p.metadata.to_dict() if hasattr(p.metadata, 'to_dict') else (p.metadata or {})
        if meta.get("pou_key") == pou_key:
            print(f"  Found product {pou_key}: {p.id}")
            return p.id
    product = client.products.create(params={
        "name": f"{settings.team_prefix}{name}",
        "metadata": {"pou_key": pou_key},
    })
    print(f"  Created product {pou_key}: {product.id}")
    return product.id


def find_or_create_meter(client, display_name: str, event_name: str) -> str:
    """Find meter by event_name or create it."""
    meters = client.billing.meters.list(params={"status": "active"})
    for m in meters.data:
        if m.event_name == event_name:
            print(f"  Found meter {event_name}: {m.id}")
            return m.id
    meter = client.billing.meters.create(params={
        "display_name": f"{settings.team_prefix}{display_name}",
        "event_name": event_name,
        "default_aggregation": {"formula": "sum"},
        "customer_mapping": {
            "event_payload_key": "stripe_customer_id",
            "type": "by_id",
        },
        "value_settings": {"event_payload_key": "value"},
    })
    print(f"  Created meter {event_name}: {meter.id}")
    return meter.id


def find_or_create_price(client, product_id: str, lookup_key: str, params: dict) -> str:
    """Find price by lookup_key or create it."""
    prices = client.prices.list(params={"lookup_keys": [lookup_key], "active": True})
    if prices.data:
        print(f"  Found price {lookup_key}: {prices.data[0].id}")
        return prices.data[0].id
    params["product"] = product_id
    params["lookup_key"] = lookup_key
    params["transfer_lookup_key"] = True
    price = client.prices.create(params=params)
    print(f"  Created price {lookup_key}: {price.id}")
    return price.id


def find_or_create_customer(client, name: str, pou_key: str, extra_params: Optional[dict] = None) -> str:
    """Find customer by metadata.pou_key or create."""
    # Use list instead of search (search not available in all regions)
    customers = client.customers.list(params={"limit": 100})
    for c in customers.data:
        meta = c.metadata.to_dict() if hasattr(c.metadata, 'to_dict') else (c.metadata or {})
        if meta.get("pou_key") == pou_key:
            print(f"  Found customer {pou_key}: {c.id}")
            return c.id
    params = {
        "name": f"{settings.team_prefix}{name}",
        "metadata": {"pou_key": pou_key},
    }
    if extra_params:
        params.update(extra_params)
    customer = client.customers.create(params=params)
    print(f"  Created customer {pou_key}: {customer.id}")
    return customer.id


def ensure_payment_method(client, customer_id: str, pm_token: str = "pm_card_visa"):
    """Attach a payment method and set as default if needed."""
    customer = client.customers.retrieve(customer_id)
    if customer.invoice_settings and customer.invoice_settings.default_payment_method:
        return
    try:
        pm = client.payment_methods.attach(pm_token, params={"customer": customer_id})
        client.customers.update(customer_id, params={
            "invoice_settings": {"default_payment_method": pm.id},
        })
        print(f"  Attached payment method to {customer_id}")
    except Exception as e:
        # May already be attached
        print(f"  Payment method note: {e}")


def find_or_create_subscription(client, customer_id: str, price_ids: list, test_clock_id: Optional[str] = None) -> str:
    """Find active subscription or create one."""
    subs = client.subscriptions.list(params={"customer": customer_id, "status": "active", "limit": 5})
    if subs.data:
        print(f"  Found subscription: {subs.data[0].id}")
        return subs.data[0].id
    # Also check trialing
    subs = client.subscriptions.list(params={"customer": customer_id, "status": "trialing", "limit": 5})
    if subs.data:
        print(f"  Found subscription (trialing): {subs.data[0].id}")
        return subs.data[0].id
    items = [{"price": pid} for pid in price_ids]
    sub = client.subscriptions.create(params={
        "customer": customer_id,
        "items": items,
    })
    print(f"  Created subscription: {sub.id}")
    return sub.id


def main():
    if not settings.stripe_secret_key:
        print("ERROR: STRIPE_SECRET_KEY not set")
        sys.exit(1)

    client = stripe_for("B")  # Same key for both hats in hackathon
    db = SessionLocal()

    try:
        # Generate a unique epoch for this nuke session so Stripe meter event
        # identifiers never collide across nukes (Stripe IDs are globally unique).
        import hashlib
        nuke_epoch = hashlib.sha256(str(time.time_ns()).encode()).hexdigest()[:6]
        save_setting(db, "nuke_epoch", nuke_epoch)
        print(f"  Nuke epoch: {nuke_epoch}")

        print("\n=== Hat B: AgentNow billing ===")

        # Product
        product_an = find_or_create_product(client, "AgentNow AI", "product_an")
        save_setting(db, "product_an", product_an)

        # Meter
        meter_an = find_or_create_meter(client, "AgentNow token units", "agent_tokens")
        save_setting(db, "meter_an", meter_an)
        save_setting(db, "meter_an_event_name", "agent_tokens")

        # Prices
        price_an_standard = find_or_create_price(client, product_an, "an_standard", {
            "currency": "usd",
            "unit_amount": 10,
            "nickname": "Standard $0.10/1K tokens",
            "recurring": {"interval": "month", "usage_type": "metered", "meter": meter_an},
        })
        save_setting(db, "price_an_standard", price_an_standard)

        price_an_volume = find_or_create_price(client, product_an, "an_volume", {
            "currency": "usd",
            "unit_amount": 8,
            "nickname": "Volume $0.08/1K tokens",
            "recurring": {"interval": "month", "usage_type": "metered", "meter": meter_an},
        })
        save_setting(db, "price_an_volume", price_an_volume)

        # Test clock for Acme
        clock_id = get_setting(db, "clock_acme")
        if clock_id:
            # Validate it still exists in Stripe
            try:
                client.test_helpers.test_clocks.retrieve(clock_id)
                print(f"  Found test clock: {clock_id}")
            except Exception:
                print(f"  Stale test clock {clock_id} — creating new one")
                clock_id = None
        if not clock_id:
            now_ts = int(datetime.now(timezone.utc).timestamp())
            # Round down to the hour
            now_ts = now_ts - (now_ts % 3600)
            clock = client.test_helpers.test_clocks.create(params={
                "frozen_time": now_ts,
                "name": f"{settings.team_prefix}AN_demo",
            })
            clock_id = clock.id
            print(f"  Created test clock: {clock_id}")
        save_setting(db, "clock_acme", clock_id)

        # Customer Acme (on test clock)
        cus_acme = find_or_create_customer(client, "Acme Corp", "cus_acme", {
            "email": "billing@acme.example",
            "test_clock": clock_id,
            "address": {"line1": "100 Main St", "city": "San Francisco", "state": "CA", "postal_code": "94105", "country": "US"},
            "metadata": {"pou_key": "cus_acme", "pou_hat": "B", "pou_tenant": "agentnow", "pou_buyer_ref": "acme"},
        })
        save_setting(db, "cus_acme", cus_acme)
        ensure_payment_method(client, cus_acme)

        # Customer Globex (no clock)
        cus_globex = find_or_create_customer(client, "Globex Ltd", "cus_globex", {
            "email": "billing@globex.example",
            "address": {"line1": "200 Oak Ave", "city": "New York", "state": "NY", "postal_code": "10001", "country": "US"},
            "metadata": {"pou_key": "cus_globex", "pou_hat": "B", "pou_tenant": "agentnow", "pou_buyer_ref": "globex"},
        })
        save_setting(db, "cus_globex", cus_globex)
        ensure_payment_method(client, cus_globex)

        # Customer Initech (no clock)
        cus_initech = find_or_create_customer(client, "Initech Inc", "cus_initech", {
            "email": "billing@initech.example",
            "address": {"line1": "300 Elm St", "city": "Austin", "state": "TX", "postal_code": "73301", "country": "US"},
            "metadata": {"pou_key": "cus_initech", "pou_hat": "B", "pou_tenant": "agentnow", "pou_buyer_ref": "initech"},
        })
        save_setting(db, "cus_initech", cus_initech)
        ensure_payment_method(client, cus_initech)

        # Subscriptions
        sub_acme = find_or_create_subscription(client, cus_acme, [price_an_standard])
        save_setting(db, "sub_acme", sub_acme)

        sub_globex = find_or_create_subscription(client, cus_globex, [price_an_standard])
        save_setting(db, "sub_globex", sub_globex)

        sub_initech = find_or_create_subscription(client, cus_initech, [price_an_volume])
        save_setting(db, "sub_initech", sub_initech)

        # Billing alert for Acme
        try:
            alert_id = get_setting(db, "alert_acme")
            if not alert_id:
                alert = client.billing.alerts.create(params={
                    "title": f"{settings.team_prefix}Acme usage spike",
                    "alert_type": "usage_threshold",
                    "usage_threshold": {
                        "gte": 11000,
                        "meter": meter_an,
                        "recurrence": "one_time",
                        "filters": [{"type": "customer", "customer": cus_acme}],
                    },
                })
                alert_id = alert.id
                print(f"  Created billing alert: {alert_id}")
                save_setting(db, "alert_acme", alert_id)
        except Exception as e:
            print(f"  Billing alert skipped (may not be supported): {e}")

        print("\n=== Hat A: ProofOfUse billing ===")

        # Product
        product_pou = find_or_create_product(client, "ProofOfUse", "product_pou")
        save_setting(db, "product_pou", product_pou)

        # Meters
        meter_pou_seals = find_or_create_meter(client, "POU sealed events", "pou_sealed_events")
        save_setting(db, "meter_pou_seals", meter_pou_seals)

        meter_pou_packs = find_or_create_meter(client, "POU evidence packs", "pou_evidence_packs")
        save_setting(db, "meter_pou_packs", meter_pou_packs)

        # Prices
        price_pou_monthly = find_or_create_price(client, product_pou, "pou_platform_monthly", {
            "currency": "usd",
            "unit_amount": 4900,
            "nickname": "ProofOfUse Platform $49/mo",
            "recurring": {"interval": "month"},
        })
        save_setting(db, "price_pou_monthly", price_pou_monthly)

        price_pou_pilot = find_or_create_price(client, product_pou, "pou_platform_pilot", {
            "currency": "usd",
            "unit_amount": 0,
            "nickname": "ProofOfUse Pilot $0/mo",
            "recurring": {"interval": "month"},
        })
        save_setting(db, "price_pou_pilot", price_pou_pilot)

        price_pou_seals = find_or_create_price(client, product_pou, "pou_sealed_event", {
            "currency": "usd",
            "unit_amount_decimal": "0.005",
            "nickname": "Sealed events $0.50/10k",
            "recurring": {"interval": "month", "usage_type": "metered", "meter": meter_pou_seals},
        })
        save_setting(db, "price_pou_seals", price_pou_seals)

        price_pou_packs = find_or_create_price(client, product_pou, "pou_evidence_pack", {
            "currency": "usd",
            "unit_amount": 2500,
            "nickname": "Evidence pack $25/ea",
            "recurring": {"interval": "month", "usage_type": "metered", "meter": meter_pou_packs},
        })
        save_setting(db, "price_pou_packs", price_pou_packs)

        # Customer AgentNow (Hat A — no subscription yet, signs up via Checkout)
        cus_agentnow = find_or_create_customer(client, "AgentNow Inc", "cus_agentnow", {
            "email": "billing@agentnow.example",
            "metadata": {"pou_key": "cus_agentnow", "pou_hat": "A", "pou_tenant": "agentnow"},
        })
        save_setting(db, "cus_agentnow", cus_agentnow)

        # Customer LinguaAPI with subscription schedule
        cus_linguaapi = find_or_create_customer(client, "LinguaAPI GmbH", "cus_linguaapi", {
            "email": "billing@linguaapi.example",
            "metadata": {"pou_key": "cus_linguaapi", "pou_hat": "A", "pou_tenant": "linguaapi"},
        })
        save_setting(db, "cus_linguaapi", cus_linguaapi)
        ensure_payment_method(client, cus_linguaapi)

        # LinguaAPI subscription schedule: pilot → $49/mo
        schedule_linguaapi = get_setting(db, "schedule_linguaapi")
        if not schedule_linguaapi:
            try:
                now_ts = int(datetime.now(timezone.utc).timestamp())
                one_month = 30 * 24 * 3600
                schedule = client.subscription_schedules.create(params={
                    "customer": cus_linguaapi,
                    "start_date": "now",
                    "end_behavior": "release",
                    "phases": [
                        {
                            "items": [
                                {"price": price_pou_pilot, "quantity": 1},
                                {"price": price_pou_seals},
                                {"price": price_pou_packs},
                            ],
                            "iterations": 1,
                        },
                        {
                            "items": [
                                {"price": price_pou_monthly, "quantity": 1},
                                {"price": price_pou_seals},
                                {"price": price_pou_packs},
                            ],
                            "iterations": 1,
                        },
                    ],
                })
                schedule_linguaapi = schedule.id
                print(f"  Created subscription schedule: {schedule_linguaapi}")
            except Exception as e:
                print(f"  Schedule creation note: {e}")
                # Fallback: direct subscription
                sub_lingua = find_or_create_subscription(client, cus_linguaapi, [price_pou_pilot, price_pou_seals, price_pou_packs])
                schedule_linguaapi = f"sub_{sub_lingua}"
            save_setting(db, "schedule_linguaapi", schedule_linguaapi)

        # Customer ScribeAI with direct subscription
        cus_scribeai = find_or_create_customer(client, "ScribeAI Inc", "cus_scribeai", {
            "email": "billing@scribeai.example",
            "metadata": {"pou_key": "cus_scribeai", "pou_hat": "A", "pou_tenant": "scribeai"},
        })
        save_setting(db, "cus_scribeai", cus_scribeai)
        ensure_payment_method(client, cus_scribeai)
        sub_scribeai = find_or_create_subscription(client, cus_scribeai, [price_pou_monthly, price_pou_seals, price_pou_packs])
        save_setting(db, "sub_scribeai", sub_scribeai)

        # Credit grants for LinguaAPI and ScribeAI
        for tenant_key, cus_id in [("linguaapi", cus_linguaapi), ("scribeai", cus_scribeai)]:
            grant_key = f"credit_grant_{tenant_key}"
            if not get_setting(db, grant_key):
                try:
                    grant = client.billing.credit_grants.create(params={
                        "customer": cus_id,
                        "name": f"{settings.team_prefix}3 free evidence packs",
                        "category": "promotional",
                        "amount": {"type": "monetary", "monetary": {"currency": "usd", "value": 7500}},
                        "applicability_config": {
                            "scope": {"price_type": "metered"},
                        },
                    })
                    save_setting(db, grant_key, grant.id)
                    print(f"  Created credit grant for {tenant_key}: {grant.id}")
                except Exception as e:
                    print(f"  Credit grant for {tenant_key} note: {e}")

        db.commit()
        print("\n=== Setup complete ===")
        print(f"\nStripe listen command (snapshot events; do not add --all-thin):")
        print(
            "  stripe listen "
            "--events invoice.created,invoice.finalized,invoice.paid," \
            "checkout.session.completed,customer.subscription.created," \
            "charge.dispute.created,charge.dispute.updated,charge.dispute.closed," \
            "billing.alert.triggered,test_helpers.test_clock.ready " \
            "--forward-to http://localhost:8000/api/webhooks/stripe"
        )
        print(f"\nCheckout URL will be generated at: POST /api/billing/agentnow/checkout")

    except Exception as e:
        db.rollback()
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
