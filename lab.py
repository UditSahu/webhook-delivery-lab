"""Exercise inbound retries and uncertain delivery with disposable local databases."""

from contextlib import closing, contextmanager
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory


class SimulatedCrash(Exception):
    """The worker stopped before committing the input."""


class DeliveryLab:
    def __init__(self, directory: Path):
        self.intake = directory / "intake.sqlite3"
        self.destination = directory / "destination.sqlite3"
        with self.transaction(self.intake) as db:
            db.execute("CREATE TABLE IF NOT EXISTS inbox (ref TEXT PRIMARY KEY)")
            db.execute(
                """CREATE TABLE IF NOT EXISTS outbox (
                    ref TEXT PRIMARY KEY REFERENCES inbox(ref),
                    state TEXT NOT NULL DEFAULT 'pending'
                )"""
            )
        with self.transaction(self.destination) as db:
            db.execute("CREATE TABLE IF NOT EXISTS receipts (ref TEXT PRIMARY KEY)")

    @staticmethod
    @contextmanager
    def transaction(path: Path):
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    @staticmethod
    def validate_reference(reference: str) -> None:
        if not isinstance(reference, str) or re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", reference) is None:
            raise ValueError("Use a synthetic reference of 1 to 64 letters, digits, hyphens or underscores.")

    def receive(self, reference: str, *, crash=False) -> str:
        self.validate_reference(reference)
        with self.transaction(self.intake) as db:
            inserted = db.execute(
                "INSERT INTO inbox VALUES (?) ON CONFLICT DO NOTHING",
                (reference,),
            ).rowcount
            if not inserted:
                return "duplicate"
            if crash:
                raise SimulatedCrash()
            db.execute("INSERT INTO outbox(ref) VALUES (?)", (reference,))
        return "pending"

    def status(self, reference: str) -> str:
        with self.transaction(self.intake) as db:
            row = db.execute("SELECT state FROM outbox WHERE ref=?", (reference,)).fetchone()
        return row[0] if row else "missing"

    def deliver(self, reference: str, response: str = "success") -> str:
        if response not in {"success", "before_write", "lost_ack"}:
            raise ValueError("Unknown simulated response.")
        with self.transaction(self.intake) as db:
            claimed = db.execute(
                """UPDATE outbox SET state='awaiting_confirmation'
                   WHERE ref=? AND state='pending'""",
                (reference,),
            ).rowcount
        if not claimed:
            return self.status(reference)
        # A real network failure often cannot prove that nothing was written.
        # This branch deliberately models a known failure before any write.
        if response == "before_write":
            return self._finish(reference, "pending")
        with self.transaction(self.destination) as db:
            db.execute("INSERT INTO receipts VALUES (?) ON CONFLICT DO NOTHING", (reference,))
        if response == "lost_ack":
            return "awaiting_confirmation"
        return self._finish(reference, "delivered")

    def reconcile(self, reference: str, *, lookup_available=True) -> str:
        if self.status(reference) != "awaiting_confirmation":
            return self.status(reference)
        receipt = None
        if lookup_available:
            with self.transaction(self.destination) as db:
                receipt = db.execute("SELECT 1 FROM receipts WHERE ref=?", (reference,)).fetchone()
        return self._finish(reference, "delivered" if receipt else "manual_review")

    def receipt_count(self, reference: str) -> int:
        with self.transaction(self.destination) as db:
            return db.execute("SELECT COUNT(*) FROM receipts WHERE ref=?", (reference,)).fetchone()[0]

    def _finish(self, reference: str, state: str) -> str:
        with self.transaction(self.intake) as db:
            db.execute(
                "UPDATE outbox SET state=? WHERE ref=? AND state='awaiting_confirmation'",
                (state, reference),
            )
        return self.status(reference)


def main() -> None:
    with TemporaryDirectory(prefix="webhook-delivery-lab-") as temp:
        directory = Path(temp)
        lab = DeliveryLab(directory)
        try:
            lab.receive("sample-a", crash=True)
        except SimulatedCrash:
            print("Rollback:", lab.status("sample-a"))

        print("Intake:", lab.receive("sample-a"), lab.receive("sample-a"))
        print("Known failure before write:", lab.deliver("sample-a", "before_write"))
        print("Lost acknowledgement:", lab.deliver("sample-a", "lost_ack"))
        restarted = DeliveryLab(directory)
        print("After restart:", restarted.reconcile("sample-a"))
        print("Destination receipts:", restarted.receipt_count("sample-a"))

        restarted.receive("sample-b")
        restarted.deliver("sample-b", "lost_ack")
        print("No lookup available:", restarted.reconcile("sample-b", lookup_available=False))


if __name__ == "__main__":
    main()
