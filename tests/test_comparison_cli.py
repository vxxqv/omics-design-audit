import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from omics_design_audit.cli import main

CASE = Path(__file__).resolve().parents[1] / "examples" / "revision"


class CompareCliTests(TestCase):
    def invoke(self, *options, candidate=CASE / "candidate.csv"):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = main(["compare", "--baseline", str(CASE / "baseline.csv"), "--candidate", str(candidate),
                           "--contrasts", str(CASE / "contrasts.csv"), *map(str, options)])
        return status, out.getvalue(), err.getvalue()

    def test_counts_only_projection_matches_reference(self):
        status, output, err = self.invoke("--counts-only")
        self.assertEqual((status, err), (1, ""))
        self.assertEqual(json.loads(output), json.loads((CASE / "counts.json").read_bytes()))
        self.assertNotIn("A minus C", output)
        self.assertNotIn("sha256", output)
        self.assertNotIn("before1", output)

    def test_file_creation_and_overwrite_refusal(self):
        with TemporaryDirectory() as root:
            target = Path(root) / "report.json"
            self.assertEqual(self.invoke("--output", target), (1, "", ""))
            saved = target.read_bytes()
            self.assertEqual(len(json.loads(saved)["contrasts"]), 4)
            self.assertEqual(self.invoke("--output", target, "--counts-only")[0], 2)
            self.assertEqual(target.read_bytes(), saved)

    def test_incompatible_columns_rejected_without_leaking_file_or_labels(self):
        candidate = CASE.parent / "paired" / "model.csv"
        status, output, err = self.invoke("--counts-only", candidate=candidate)
        self.assertEqual((status, output), (2, ""))
        self.assertIn("counts-only", err)
        self.assertNotIn(str(candidate), err)
        self.assertNotIn("condition", err)
        self.assertIn("coefficient names", self.invoke(candidate=candidate)[2])

    def test_replay_of_same_matrix_exits_zero(self):
        status, output, err = self.invoke(candidate=CASE / "baseline.csv")
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(json.loads(output)["status"], "no_loss")
