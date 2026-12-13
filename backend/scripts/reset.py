"""Reset all transactional data — called by `make reset`."""
import sys
from app.db import SessionLocal
from app.models import (
    AgentNowRun, AgentNowLocalSeal, Seal, MeterForward, ReconRun, Finding,
    Approval, Receipt, ReceiptView, ReceiptQuestion, Dispute, EvidenceItem,
    ActivityLog, AiCache, WebhookEvent, PlatformUsage, Document, Setting,
)


def main():
    db = SessionLocal()
    try:
        # Order matters for foreign keys
        tables = [
            ReceiptQuestion, ReceiptView, EvidenceItem, Approval, Finding,
            ReconRun, Dispute, Receipt, PlatformUsage, MeterForward,
            AgentNowLocalSeal, Seal, AgentNowRun, AiCache, WebhookEvent,
            ActivityLog, Document,
        ]
        for model in tables:
            count = db.query(model).delete()
            if count:
                print(f"  Deleted {count} rows from {model.__tablename__}")

        # Increment nuke_epoch
        epoch_row = db.query(Setting).filter(Setting.key == "nuke_epoch").first()
        if epoch_row:
            try:
                new_val = int(epoch_row.value or "0") + 1
            except (ValueError, TypeError):
                new_val = 1
            epoch_row.value = str(new_val)
            print(f"  nuke_epoch → {epoch_row.value}")
        else:
            db.add(Setting(key="nuke_epoch", value="1"))
            print("  nuke_epoch → 1")

        db.commit()
        print("\nReset complete. Settings, tenants, and buyers preserved.")
    except Exception as e:
        db.rollback()
        print(f"Reset failed: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
