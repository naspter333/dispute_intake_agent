"""Regression checks for interrupted approvals and ledger consistency."""
import sqlite3
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent import open_intake
from sandbox import Sandbox


class IntakeTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = workspace.name

    def test_review_survives_reopen_and_double_approval_writes_once(self):
        with open_intake(self.directory) as session:
            session.start("bank", "HP-B101")
            self.assertEqual(session.sandbox.audit(), [])
        with open_intake(self.directory) as session:
            self.assertEqual(session.status("bank")["pending"]["kind"], "review")
            receipt = session.review("bank", "approve")["receipt"]
        with open_intake(self.directory) as session:
            self.assertEqual(receipt, session.review("bank", "approve")["receipt"])
            self.assertEqual(len(session.sandbox.audit()), 1)

    def test_clarification_reopens_and_edit_never_approves(self):
        with open_intake(self.directory) as session:
            state = session.start("transfer", "HP-P103")
            self.assertEqual(state["pending"]["kind"], "clarify")
            with self.assertRaises(ValueError):
                session.review("transfer", "approve")
        with open_intake(self.directory) as session:
            self.assertEqual(session.clarify("transfer", "no")["pending"]["kind"], "review")
            state = session.review("transfer", "edit", "Customer confirmed no authorization.")
            self.assertEqual(state["pending"]["note"], "Customer confirmed no authorization.")
            self.assertEqual(session.sandbox.audit(), [])
        with open_intake(self.directory) as session:
            session.review("transfer", "approve")
            self.assertEqual(session.sandbox.audit()[0]["note"], "Customer confirmed no authorization.")

    def test_stale_approval_after_duplicate_transaction_draft(self):
        with open_intake(self.directory) as session:
            session.start("first", "HP-B101")
            session.start("second", "HP-B101")
            session.review("first", "approve")
            result = session.review("second", "approve")
            self.assertEqual(result["status"], "manual")
            self.assertIn("changed", result["reason"])
            self.assertEqual(len(session.sandbox.audit()), 1)

    def test_sensitive_edit_is_rejected_without_releasing_pause(self):
        with open_intake(self.directory) as session:
            session.start("bank", "HP-B101")
            with self.assertRaises(ValueError):
                session.review("bank", "edit", "otp: 123456")
            self.assertEqual(session.status("bank")["pending"]["note"], "")
            self.assertEqual(session.sandbox.audit(), [])

    def test_resume_if_ledger_committed_before_checkpoint_failed(self):
        real_commit = Sandbox.commit

        def fail_after_write(sandbox, *args):
            real_commit(sandbox, *args)
            raise sqlite3.OperationalError("Simulated interruption after durable write")

        with open_intake(self.directory) as session:
            session.start("bank", "HP-B101")
            with patch.object(Sandbox, "commit", fail_after_write):
                with self.assertRaises(sqlite3.OperationalError):
                    session.review("bank", "approve")
            self.assertEqual(len(session.sandbox.audit()), 1)
        with open_intake(self.directory) as session:
            self.assertEqual(session.status("bank")["status"], "approved")
            self.assertEqual(session.review("bank", "approve")["status"], "committed")
            self.assertEqual(len(session.sandbox.audit()), 1)


if __name__ == "__main__":
    unittest.main()

