from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab import DeliveryLab, SimulatedCrash


class DeliveryLabTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.lab = DeliveryLab(self.directory)

    def test_rollback_and_retry(self):
        with self.assertRaises(SimulatedCrash):
            self.lab.receive("sample-a", crash=True)
        self.assertEqual(self.lab.status("sample-a"), "missing")
        self.assertEqual(self.lab.receive("sample-a"), "pending")
        self.assertEqual(self.lab.receive("sample-a"), "duplicate")
        self.assertEqual(self.lab.deliver("sample-a"), "delivered")
        self.assertEqual(self.lab.receipt_count("sample-a"), 1)

    def test_known_failure_can_retry(self):
        self.lab.receive("sample-a")
        self.assertEqual(self.lab.deliver("sample-a", "before_write"), "pending")
        self.assertEqual(self.lab.receipt_count("sample-a"), 0)
        self.assertEqual(self.lab.deliver("sample-a"), "delivered")

    def test_lost_ack_reconciles_after_restart(self):
        self.lab.receive("sample-a")
        self.assertEqual(self.lab.deliver("sample-a", "lost_ack"), "awaiting_confirmation")
        restarted = DeliveryLab(self.directory)
        self.assertEqual(restarted.deliver("sample-a"), "awaiting_confirmation")
        self.assertEqual(restarted.reconcile("sample-a"), "delivered")
        self.assertEqual(restarted.receipt_count("sample-a"), 1)

    def test_missing_lookup_holds_the_record(self):
        self.lab.receive("sample-a")
        self.lab.deliver("sample-a", "lost_ack")
        self.assertEqual(self.lab.reconcile("sample-a", lookup_available=False), "manual_review")
        self.assertEqual(self.lab.deliver("sample-a"), "manual_review")
        self.assertEqual(self.lab.receipt_count("sample-a"), 1)

    def test_unknown_references_cannot_create_receipts(self):
        self.assertEqual(self.lab.deliver("sample-a"), "missing")
        self.assertEqual(self.lab.reconcile("sample-a"), "missing")
        self.assertEqual(self.lab.receipt_count("sample-a"), 0)

    def test_invalid_reference_and_response(self):
        for reference in ("", "a b", "a" * 65):
            with self.subTest(reference=reference), self.assertRaises(ValueError):
                self.lab.receive(reference)
        with self.assertRaises(ValueError):
            self.lab.deliver("sample-a", "bad")
