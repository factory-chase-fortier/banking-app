"""Known synthetic inputs for functional QA, never a replacement for the real app."""

import json
import os
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))


def seed():
    root = Path(os.environ["QA_RUNTIME_DIR"]).resolve()
    expected = f"sqlite:///{root / 'qa.db'}"
    if not root.name.startswith("banking-qa-") or os.environ["DATABASE_URL"] != expected:
        raise RuntimeError("Refusing to seed a database outside the QA runtime directory")
    from app.database import Base, SessionLocal, engine
    from app.models.transaction import RiskLevel, Transaction, TransactionStatus

    Base.metadata.create_all(bind=engine)
    if os.environ.get("QA_DATASET") == "empty":
        print(json.dumps({"total": 0, "dataset": "empty"}))
        return
    now = datetime.now().replace(microsecond=0)
    statuses = [
        TransactionStatus.HELD, TransactionStatus.CLEARED,
        TransactionStatus.APPROVED, TransactionStatus.REJECTED,
        TransactionStatus.ESCALATED,
    ]
    with SessionLocal() as db:
        for i in range(60):
            status = statuses[i % 5]
            risk = (
                RiskLevel.HIGH if status in (TransactionStatus.HELD, TransactionStatus.ESCALATED)
                else RiskLevel.MEDIUM if status == TransactionStatus.REJECTED else RiskLevel.LOW
            )
            reviewed = status in (
                TransactionStatus.APPROVED, TransactionStatus.REJECTED,
                TransactionStatus.ESCALATED,
            )
            # Each account has 12 rows, and every status, so filters intersect usefully.
            account = i // 12
            db.add(Transaction(
                id=f"TXN-QA-{i:03d}",
                account_number=f"QA-ACCOUNT-{account:04d}",
                account_holder_name=f"Synthetic QA Account {account}",
                amount=Decimal("100.00") + i,
                merchant_name=f"QA Merchant {i % 3}",
                merchant_category="Synthetic",
                transaction_type="CARD",
                location_city="QA City", location_country="US",
                timestamp=now - timedelta(minutes=i),
                status=status, risk_level=risk,
                risk_score=80 if risk == RiskLevel.HIGH else 50 if risk == RiskLevel.MEDIUM else 0,
                fraud_flags=["qa_fixture"] if risk == RiskLevel.HIGH else [],
                reviewed_by="Synthetic QA Analyst" if reviewed else None,
                reviewed_at=now if reviewed else None,
                review_notes="Synthetic fixture review" if reviewed else None,
                created_at=now - timedelta(hours=2),
            ))
        db.commit()
    print(json.dumps({
        "dataset": "populated", "total": 60,
        "status_counts": {s.value: 12 for s in statuses},
        "risk_counts": {"LOW": 24, "MEDIUM": 12, "HIGH": 24},
        "amount_rule": "100.00 + integer ID suffix",
        "note": "Fixture state bypasses fraud calculation; test creation separately through HTTP.",
    }))


if __name__ == "__main__":
    seed()
