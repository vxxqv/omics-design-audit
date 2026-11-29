"""Integration tests for the installed program's input and receipt contracts."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CliTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def call(self, mode, *args, example="confounded", model=None, contrasts=None, feature_table=None):
        source = ROOT / "examples" / example
        command = [
            sys.executable, "-m", "omics_design_audit", mode, *map(str, args),
            "--model", str(model or source / "model.csv"),
            "--contrasts", str(contrasts or source / "contrasts.csv"),
        ]
        if feature_table is not False:
            command += ["--feature-table", str(feature_table or source / "feature-table.tsv")]
        return subprocess.run(command, capture_output=True, text=True, timeout=15, check=False)

    def write(self, name, content):
        path = self.work / name
        path.write_bytes(content.encode("utf-8"))
        return path

    def test_blocked_and_estimable_in_same_receipt(self):
        result = self.call("audit")
        self.assertEqual(result.returncode, 1, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual((receipt["design"]["rank"], receipt["design"]["residual_df"]), (2, 2))
        self.assertEqual(receipt["alignment"]["status"], "reordered")
        self.assertEqual(receipt["alignment"]["header_positions_in_model_order"], [3, 4, 1, 2])
        self.assertEqual([row["estimable"] for row in receipt["contrasts"]], [False, True])
        self.assertEqual([row["certificate"]["kind"] for row in receipt["contrasts"]], ["null_space", "row_space"])
        path = self.write("proof.json", result.stdout)
        verified = self.call("verify", path)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertIn("Verified rank and 2 contrast certificates", verified.stdout)

    def test_paired_with_reordered_contrast_columns(self):
        result = self.call("audit", example="paired")
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["alignment"]["status"], "aligned")
        self.assertEqual(receipt["design"]["rank"], 3)
        self.assertEqual(receipt["contrasts"][0]["coefficients"], ["0", "0", "1"])
        verify = self.call("verify", self.write("proof.json", result.stdout), example="paired")
        self.assertEqual(verify.returncode, 0, verify.stderr)

    def test_proofs_are_checked_against_the_actual_matrix(self):
        original = json.loads(self.call("audit").stdout)
        for row, field, value in (
            (0, "dot", "1"),
            (0, "vector", ["1", "0", "0"]),
            (1, "weights", ["0", "0", "0", "0"]),
            (1, "weights", ["1e-99999999999", "0", "0", "0"]),
        ):
            with self.subTest(row=row, field=field, value=value):
                receipt = deepcopy(original)
                receipt["contrasts"][row]["certificate"][field] = value
                result = self.call("verify", self.write("forged.json", json.dumps(receipt)))
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn("certificate", result.stderr)

    def test_receipt_refuses_edits_to_model_bytes(self):
        result = self.call("audit")
        proof = self.write("proof.json", result.stdout)
        model = self.write("edited.csv", (ROOT / "examples/confounded/model.csv").read_text().replace("0,0", "0.0,0"))
        result = self.call("verify", proof, model=model)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("input hashes", result.stderr)

    def test_rank_certificate_rejects_invalid_bounds(self):
        original = json.loads(self.call("audit").stdout)
        for field, modified in (
            ("minor_rows", [1, 2]),
            ("minor_columns", [1, 1]),
            ("minor_transpose_inverse", [["0", "0"], ["0", "0"]]),
            ("nullspace", [["1", "0", "1"]]),
        ):
            with self.subTest(field=field):
                receipt = deepcopy(original)
                receipt["design"]["certificate"][field] = modified
                result = self.call("verify", self.write("forged.json", json.dumps(receipt)))
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn("rank certificate", result.stderr)

    def test_feature_header_mismatch_has_actionable_ids_and_still_audits(self):
        feature_table = self.write("table.tsv", "feature\tP01-A\tP01-B\tP02-a\tP02-B\n")
        result = self.call("audit", feature_table=feature_table, example="paired")
        self.assertEqual(result.returncode, 1, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["alignment"]["missing_from_header"], ["P02-A"])
        self.assertEqual(receipt["alignment"]["absent_from_model"], ["P02-a"])
        self.assertIsNone(receipt["alignment"]["header_positions_in_model_order"])
        self.assertTrue(receipt["contrasts"][0]["estimable"])

    def test_feature_rows_are_neither_decoded_nor_consumed(self):
        feature_table = self.work / "table.tsv"
        source = ROOT / "examples/paired/feature-table.tsv"
        feature_table.write_bytes(source.read_bytes().splitlines(keepends=True)[0] + b"\xFF")
        result = self.call("audit", feature_table=feature_table, example="paired")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["alignment"]["status"], "aligned")

    def test_no_input_is_inferred_from_normalized_labels(self):
        invalid = [
            ("sample_id,A\nP01,1\nP01,1\n", "duplicate label"),
            ("sample_id,A,A\nP01,1,1\n", "duplicate label"),
            ("sample_id,A\nP01 ,1\n", "invalid or empty label"),
            ("sample_id,A\nP01,1e12\n", "integer, decimal or fraction"),
            ("sample_id,A\nP01,1/0\n", "denominator is zero"),
            ("sample_id,A\nP01,340282366920938463463374607431768211456\n", "128-bit"),
        ]
        for content, expected in invalid:
            with self.subTest(content=content):
                result = self.call("audit", model=self.write("invalid.csv", content))
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn(expected, result.stderr)

    def test_contrast_names_and_weight_validation(self):
        wrong = self.write("contrasts.csv", "contrast,intercept,condition_B,batCH_2\nexample,0,1,0\n")
        result = self.call("audit", contrasts=wrong)
        self.assertEqual(result.returncode, 2)
        self.assertIn("missing ['batch_2']", result.stderr)
        zero = self.write("contrasts.csv", "contrast,intercept,condition_B,batch_2\nexample,0,0,0\n")
        result = self.call("audit", contrasts=zero)
        self.assertEqual(result.returncode, 2)
        self.assertIn("all contrast coefficients are zero", result.stderr)

    def test_output_path_is_not_replaced(self):
        path = self.write("record.json", "original")
        result = self.call("audit", "--output", path)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertEqual(path.read_bytes(), b"original")

    def test_example_receipts_match_checked_in_inputs(self):
        for name in ("confounded", "paired"):
            with self.subTest(name=name):
                generated = self.call("audit", example=name)
                snapshot = ROOT / "site" / "examples" / f"{name}.json"
                self.assertEqual(json.loads(generated.stdout), json.loads(snapshot.read_bytes()))
                result = self.call("verify", snapshot, example=name)
                self.assertEqual(result.returncode, 0, result.stderr)
