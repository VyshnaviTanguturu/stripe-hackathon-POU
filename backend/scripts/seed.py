"""Seed data script (S8.3 + S8.5)."""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "../../.env"))

from app.db import SessionLocal
from app.models import Tenant, Buyer, Setting


def get_setting(db, key):
    row = db.query(Setting).filter(Setting.key == key).first()
    return row.value if row else None


def main():
    db = SessionLocal()
    try:
        # S8.3: Insert tenants
        tenants = [
            {
                "id": "voicenow",
                "name": "VoiceNow",
                "tagline": "Speech-to-text API",
                "data_source": "live",
                "mode": "observe",
            },
            {
                "id": "linguaapi",
                "name": "LinguaAPI",
                "tagline": "Translation API",
                "data_source": "sample",
                "mode": "observe",
                "sample_stats": {"sealed": 1240310, "packs_used": 2, "credit_left_cents": 2500},
            },
            {
                "id": "scribeai",
                "name": "ScribeAI",
                "tagline": "Meeting notes API",
                "data_source": "sample",
                "mode": "observe",
                "sample_stats": {"sealed": 640002, "packs_used": 5, "credit_left_cents": 0},
            },
        ]

        for td in tenants:
            existing = db.query(Tenant).filter(Tenant.id == td["id"]).first()
            if existing:
                print(f"  Tenant {td['id']} already exists")
                continue
            # Attach Stripe IDs
            if td["id"] == "voicenow":
                td["stripe_customer_id"] = get_setting(db, "cus_voicenow")
            elif td["id"] == "linguaapi":
                td["stripe_customer_id"] = get_setting(db, "cus_linguaapi")
                td["stripe_schedule_id"] = get_setting(db, "schedule_linguaapi")
            elif td["id"] == "scribeai":
                td["stripe_customer_id"] = get_setting(db, "cus_scribeai")
                td["stripe_subscription_id"] = get_setting(db, "sub_scribeai")

            db.add(Tenant(**td))
            print(f"  Created tenant {td['id']}")

        db.flush()

        # S8.3: Insert buyers
        buyer_defs = [
            {
                "tenant_id": "voicenow",
                "external_ref": "acme",
                "name": "Acme Corp",
                "country": "US",
                "email": "billing@acme.example",
                "stripe_customer_id": get_setting(db, "cus_acme"),
                "stripe_subscription_id": get_setting(db, "sub_acme"),
                "stripe_price_id": get_setting(db, "price_vn_standard"),
                "price_label": "$0.10 / min",
                "unit_amount_cents": 10,
                "test_clock_id": get_setting(db, "clock_acme"),
            },
            {
                "tenant_id": "voicenow",
                "external_ref": "globex",
                "name": "Globex Ltd",
                "country": "GB",
                "email": "billing@globex.example",
                "stripe_customer_id": get_setting(db, "cus_globex"),
                "stripe_subscription_id": get_setting(db, "sub_globex"),
                "stripe_price_id": get_setting(db, "price_vn_standard"),
                "price_label": "$0.10 / min",
                "unit_amount_cents": 10,
            },
            {
                "tenant_id": "voicenow",
                "external_ref": "initech",
                "name": "Initech Inc",
                "country": "US",
                "email": "billing@initech.example",
                "stripe_customer_id": get_setting(db, "cus_initech"),
                "stripe_subscription_id": get_setting(db, "sub_initech"),
                "stripe_price_id": get_setting(db, "price_vn_volume"),
                "price_label": "$0.08 / min",
                "unit_amount_cents": 8,
            },
        ]

        for bd in buyer_defs:
            existing = db.query(Buyer).filter(
                Buyer.tenant_id == bd["tenant_id"],
                Buyer.external_ref == bd["external_ref"],
            ).first()
            if existing:
                print(f"  Buyer {bd['external_ref']} already exists")
                continue
            db.add(Buyer(**bd))
            print(f"  Created buyer {bd['external_ref']}")

        # Sample buyers for LinguaAPI and ScribeAI
        sample_buyers = [
            {"tenant_id": "linguaapi", "external_ref": "sample_1", "name": "TransCo", "country": "DE",
             "price_label": "$0.05/word", "unit_amount_cents": 5, "is_sample": True,
             "sample_row": {"sealed_minutes": 450000, "stripe_minutes": 450000, "status": "matched", "risk_score": 10}},
            {"tenant_id": "scribeai", "external_ref": "sample_1", "name": "MeetCorp", "country": "US",
             "price_label": "$0.12/min", "unit_amount_cents": 12, "is_sample": True,
             "sample_row": {"sealed_minutes": 320000, "stripe_minutes": 320000, "status": "matched", "risk_score": 5}},
        ]
        for sb in sample_buyers:
            existing = db.query(Buyer).filter(
                Buyer.tenant_id == sb["tenant_id"],
                Buyer.external_ref == sb["external_ref"],
            ).first()
            if not existing:
                db.add(Buyer(**sb))
                print(f"  Created sample buyer {sb['tenant_id']}/{sb['external_ref']}")

        # Documents (policy docs for disputes)
        from app.models import Document
        docs = [
            {"id": "doc_vn_terms", "tenant_id": "voicenow", "kind": "terms",
             "title": "VoiceNow Terms of Service",
             "body": "VoiceNow provides speech-to-text transcription services billed per audio minute. Usage is measured at job completion and reported to Stripe Billing. All charges are based on actual usage recorded by our systems."},
            {"id": "doc_vn_refund", "tenant_id": "voicenow", "kind": "refund_policy",
             "title": "VoiceNow Refund Policy",
             "body": "Billing errors identified before invoice finalization are corrected automatically. After finalization, credit notes are issued within 5 business days. Disputed charges are reviewed against sealed usage records."},
            {"id": "doc_vn_product", "tenant_id": "voicenow", "kind": "product_description",
             "title": "VoiceNow Product Description",
             "body": "VoiceNow is a speech-to-text API that converts audio recordings into text transcripts. Customers submit audio files via API; each completed transcription job is billed by the audio minute at the customer's contracted rate."},
        ]
        for d in docs:
            existing = db.query(Document).filter(Document.id == d["id"]).first()
            if not existing:
                db.add(Document(**d))
                print(f"  Created document {d['id']}")

        db.commit()
        print("\n=== Seed complete (tenants, buyers, docs) ===")
        print("Note: Run 'make seed-usage' to seed Acme's 1,997 jobs after setup_stripe completes.")

    except Exception as e:
        db.rollback()
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
