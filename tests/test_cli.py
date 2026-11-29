"""Integration tests for the installed program's input and receipt contracts."""

from copy import deepcopy
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from omics_design_audit import __version__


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

    def test_cli_version_matches_the_package_version(self):
        result = subprocess.run(
            [sys.executable, "-m", "omics_design_audit", "--version"],
            capture_output=True, text=True, timeout=15, check=False,
        )
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(result.stdout, f"omics-design-audit {__version__}\n")
        try:
            distribution_version = version("omics-design-audit")
        except PackageNotFoundError:
            return  # Running tests with PYTHONPATH=src before installing.
        self.assertEqual(distribution_version, __version__)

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

    def test_counts_only_pass_has_a_distinct_aggregate_schema(self):
        output = self.work / "counts.json"
        result = self.call("audit", "--counts-only", "--output", output, example="paired")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(json.loads(output.read_bytes()), {
            "format": "omics-design-audit/counts-v1",
            "status": "pass",
            "design": {"samples": 4, "columns": 3, "rank": 3, "residual_df": 1},
            "alignment": {"status": "aligned", "absent_from_model": 0, "missing_from_header": 0},
            "contrasts": {"total": 1, "estimable": 1, "non_estimable": 0},
        })
        verified = self.call("verify", output, example="paired")
        self.assertEqual(verified.returncode, 2, verified.stdout)
        self.assertIn("expected receipt format omics-design-audit/v1", verified.stderr)
        unaligned = self.call("audit", "--counts-only", example="paired", feature_table=False)
        self.assertEqual(unaligned.returncode, 0, unaligned.stderr)
        self.assertIsNone(json.loads(unaligned.stdout)["alignment"])

    def test_counts_only_reports_a_blocked_contrast_without_names(self):
        result = self.call("audit", "--counts-only")
        self.assertEqual((result.returncode, result.stderr), (1, ""))
        self.assertEqual(json.loads(result.stdout), {
            "format": "omics-design-audit/counts-v1",
            "status": "blocked",
            "design": {"samples": 4, "columns": 3, "rank": 2, "residual_df": 2},
            "alignment": {"status": "reordered", "absent_from_model": 0, "missing_from_header": 0},
            "contrasts": {"total": 2, "estimable": 1, "non_estimable": 1},
        })

    def test_counts_only_blocks_header_drift_without_sample_ids(self):
        model = self.write("matrix-private.csv", "sample_id,synthetic-coefficient\nrow-alpha,13/17\nrow-beta,17/29\n")
        contrasts = self.write("comparison-private.csv", "contrast,synthetic-coefficient\nsynthetic-contrast,31/37\n")
        feature_table = self.write("source-private.tsv", "feature\trow-alpha\trow-extra\n")
        result = self.call("audit", "--counts-only", model=model, contrasts=contrasts, feature_table=feature_table)
        self.assertEqual((result.returncode, result.stderr), (1, ""))
        summary = json.loads(result.stdout)
        self.assertEqual(summary["status"], "blocked")
        self.assertEqual(summary["alignment"], {"status": "mismatch", "absent_from_model": 1, "missing_from_header": 1})
        self.assertEqual(summary["contrasts"], {"total": 1, "estimable": 1, "non_estimable": 0})
        for token in ("synthetic-coefficient", "synthetic-contrast", "row-alpha", "row-beta",
                      "row-extra", "13/17", "17/29", "31/37", "private.", "sha256",
                      "certificate", "weights", "header_positions"):
            self.assertNotIn(token, result.stdout)

    def test_counts_only_errors_dont_expose_detailed_diagnostics(self):
        model = self.write("path-marker.csv", "sample_id,a\nlabel-marker,1\nlabel-marker,1\n")
        result = self.call("audit", "--counts-only", model=model)
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertIn("reading the model matrix", result.stderr)
        self.assertNotIn("path-marker", result.stderr)
        self.assertNotIn("label-marker", result.stderr)

        output = self.write("output-marker.json", "original")
        result = self.call("audit", "--counts-only", "--output", output, example="paired")
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertIn("writing the report", result.stderr)
        self.assertNotIn("output-marker", result.stderr)
        self.assertEqual(output.read_bytes(), b"original")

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

    def test_counts_only_example_matches_checked_in_inputs(self):
        output = self.work / "confounded-counts.json"
        result = self.call("audit", "--counts-only", "--output", output)
        self.assertEqual(result.returncode, 1, result.stderr)
        snapshot = ROOT / "site" / "examples" / "confounded-counts.json"
        self.assertEqual(output.read_bytes(), snapshot.read_bytes())
