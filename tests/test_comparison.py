"""Check regression decisions on two rank-preserving matrix revisions."""

from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from omics_design_audit.comparison import compare_models
from omics_design_audit.receipt import build_receipt

CASE = Path(__file__).resolve().parents[1] / "examples" / "revision"


class ComparisonTests(TestCase):
    def compare(self, first="baseline", second="candidate", **options):
        return compare_models(CASE / f"{first}.csv", CASE / f"{second}.csv", CASE / "contrasts.csv", **options)

    def test_rank_and_total_can_hide_an_exchange(self):
        report = self.compare()
        self.assertEqual(report["status"], "loss")
        self.assertEqual(report["baseline"], report["candidate"])
        self.assertEqual(report["samples"], {"shared": 1, "removed": 1, "added": 1})
        self.assertEqual(report["outcomes"], {"retained": 1, "lost": 1, "gained": 1, "still_blocked": 1})
        self.assertEqual({r["name"]: r["outcome"] for r in report["contrasts"]},
                         {"A": "lost", "B": "retained", "C": "gained", "A minus C": "still_blocked"})

    def test_reverse_changes_direction(self):
        rows = self.compare("candidate", "baseline")["contrasts"]
        self.assertEqual([row["outcome"] for row in rows], ["gained", "retained", "lost", "still_blocked"])

    def test_no_loss_does_not_require_all_contrasts_to_pass(self):
        report = self.compare("candidate", "candidate")
        self.assertEqual(report["status"], "no_loss")
        self.assertEqual(report["outcomes"]["still_blocked"], 2)

    def test_corrupted_proof_cannot_reach_a_comparison(self):
        def damage(*args):
            receipt = build_receipt(*args)
            receipt["contrasts"][0]["estimable"] = False
            return receipt

        with patch("omics_design_audit.comparison.build_receipt", side_effect=damage):
            with self.assertRaisesRegex(ValueError, "disagree"):
                self.compare()

    def test_both_receipts_checked_in_counts_only_mode(self):
        with patch("omics_design_audit.comparison.MAX_RECEIPT_BYTES", 5):
            with self.assertRaisesRegex(ValueError, "size limit"):
                self.compare(counts_only=True)
