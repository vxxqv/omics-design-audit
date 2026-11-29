from fractions import Fraction
from itertools import combinations
from random import Random
import unittest

from omics_design_audit.estimability import MAX_COLUMNS, MAX_ROWS, MAX_VALUE_BITS, analyze_design


def _determinant(matrix):
    if not matrix:
        return Fraction(1)
    return sum(
        (-1) ** column * value * _determinant([row[:column] + row[column + 1:] for row in matrix[1:]])
        for column, value in enumerate(matrix[0]) if value
    )


def _minor_rank(matrix):
    for size in range(min(len(matrix), len(matrix[0])), 0, -1):
        for rows in combinations(matrix, size):
            for columns in combinations(range(len(matrix[0])), size):
                if _determinant([[row[column] for column in columns] for row in rows]):
                    return size
    return 0


class EstimabilityTests(unittest.TestCase):
    def assert_certificate(self, matrix, contrast, result):
        if result.estimable:
            self.assertIsNone(result.witness)
            self.assertIsNone(result.witness_dot)
            self.assertEqual(len(result.row_weights), len(matrix))
            weighted_columns = [
                sum(weight * row[column] for weight, row in zip(result.row_weights, matrix, strict=True))
                for column in range(len(contrast))
            ]
            self.assertEqual(weighted_columns, list(contrast))
        else:
            self.assertIsNone(result.row_weights)
            self.assertEqual(len(result.witness), len(contrast))
            for row in matrix:
                self.assertEqual(sum(a * b for a, b in zip(row, result.witness, strict=True)), 0)
            dot = sum(a * b for a, b in zip(contrast, result.witness, strict=True))
            self.assertNotEqual(dot, 0)
            self.assertEqual(dot, result.witness_dot)

    def test_identical_batch_and_condition_flags_only_blocked_contrasts(self):
        matrix = [[1, 0, 0], [1, 0, 0], [1, 1, 1], [1, 1, 1]]
        design = analyze_design(matrix)
        self.assertEqual((design.row_count, design.column_count, design.rank, design.residual_df), (4, 3, 2, 2))
        self.assertEqual(design.pivot_columns, (0, 1))
        self.assertEqual(design.nullspace, ((0, -1, 1),))

        condition = design.check_contrast([0, 0, 1])
        self.assertFalse(condition.estimable)
        self.assertEqual(condition.nullspace_dots, (1,))
        self.assert_certificate(matrix, [0, 0, 1], condition)

        combined = design.check_contrast([0, 1, 1])
        self.assertTrue(combined.estimable)
        self.assertEqual(combined.nullspace_dots, (0,))
        self.assertEqual(combined.row_weights, (-1, 0, 1, 0))
        self.assert_certificate(matrix, [0, 1, 1], combined)

    def test_nested_batch_allows_within_batch_but_blocks_cross_batch(self):
        matrix = [
            [1, 0, 0, 0, 0], [1, 0, 0, 0, 0],
            [0, 1, 0, 0, 0], [0, 0, 1, 0, 1],
            [0, 0, 1, 0, 1], [0, 0, 0, 1, 1],
        ]
        design = analyze_design(matrix)
        self.assertEqual((design.rank, design.residual_df), (4, 2))
        within_batch = [-1, 1, 0, 0, 0]
        cross_batch = [-1, 0, 1, 0, 0]
        self.assertTrue(design.check_contrast(within_batch).estimable)
        self.assertFalse(design.check_contrast(cross_batch).estimable)
        for contrast in [within_batch, cross_batch]:
            self.assert_certificate(matrix, contrast, design.check_contrast(contrast))

    def test_empty_interaction_level_is_non_estimable(self):
        matrix = [[1, 0, 0, 0], [1, 1, 0, 0], [1, 0, 1, 0], [1, 0, 1, 0]]
        design = analyze_design(matrix)
        self.assertEqual(design.nullspace, ((0, 0, 0, 1),))
        interaction = [0, 0, 0, 1]
        result = design.check_contrast(interaction)
        self.assertFalse(result.estimable)
        self.assert_certificate(matrix, interaction, result)

    def test_saturated_design_estimates_contrast_without_residual_df(self):
        matrix = [[1, 0], [1, 1]]
        design = analyze_design(matrix)
        self.assertEqual((design.rank, design.residual_df), (2, 0))
        self.assertEqual(design.nullspace, ())
        result = design.check_contrast([0, Fraction(1, 4)])
        self.assertTrue(result.estimable)
        self.assert_certificate(matrix, [0, Fraction(1, 4)], result)

    def test_fractional_certificates_preserve_input_row_order(self):
        matrix = [[0, Fraction(1, 3), Fraction(1, 3)], [Fraction(2, 3), 0, Fraction(2, 3)], [1, 1, 2]]
        contrast = [1, 2, 3]
        first = analyze_design(matrix)
        permuted = [matrix[2], matrix[1], matrix[0]]
        second = analyze_design(permuted)
        self.assertEqual(first.nullspace, second.nullspace)
        self.assertEqual(first.pivot_columns, second.pivot_columns)
        self.assertEqual(first.check_contrast(contrast).row_weights, (6, Fraction(3, 2), 0))
        self.assert_certificate(matrix, contrast, first.check_contrast(contrast))
        self.assert_certificate(permuted, contrast, second.check_contrast(contrast))

    def test_rank_zero_handles_zero_and_nonzero_contrasts(self):
        matrix = [[0, 0, 0], [0, 0, 0]]
        design = analyze_design(matrix)
        self.assertEqual((design.rank, design.residual_df), (0, 2))
        self.assertEqual(design.pivot_columns, ())
        self.assertEqual(len(design.nullspace), 3)
        self.assertTrue(design.check_contrast([0, 0, 0]).estimable)
        self.assertFalse(design.check_contrast([0, 4, 0]).estimable)
        for contrast in [[0, 0, 0], [0, 4, 0]]:
            self.assert_certificate(matrix, contrast, design.check_contrast(contrast))

    def test_limits_apply_to_input_without_restricting_derived_weights(self):
        for bad in ([], [[]], [[1, 2], [3]], [[1.0]], [[True]], [[1 << MAX_VALUE_BITS]],
                    [[1]] * (MAX_ROWS + 1), [[1] * (MAX_COLUMNS + 1)]):
            with self.assertRaises(ValueError):
                analyze_design(bad)

        large = 1 << (MAX_VALUE_BITS - 1)
        matrix = [[1, large], [0, 1]]
        design = analyze_design(matrix)
        for contrast in [[], [0, 0, 0], [0, Fraction(1, (1 << MAX_VALUE_BITS) + 1)]]:
            with self.assertRaises(ValueError):
                design.check_contrast(contrast)
        result = design.check_contrast([large, 0])
        self.assertEqual(result.row_weights, (large, -(large ** 2)))
        self.assert_certificate(matrix, [large, 0], result)

    def test_large_nearly_equal_integers_keep_their_exact_rank(self):
        large = 1 << (MAX_VALUE_BITS - 1)
        matrix = [[large, large - 1], [large - 1, large - 2]]
        self.assertEqual(_determinant(matrix), -1)
        design = analyze_design(matrix)
        self.assertEqual((design.rank, design.residual_df, design.pivot_columns), (2, 0, (0, 1)))
        result = design.check_contrast([1, 0])
        self.assertEqual(result.row_weights, (2 - large, large - 1))
        self.assert_certificate(matrix, [1, 0], result)

    def test_difficult_valid_inputs_stop_at_intermediate_limit(self):
        large, width = 1 << (MAX_VALUE_BITS - 1), 34
        matrix = [
            [Fraction(1, large) if i == j else large if j == i + 1 else 0 for j in range(width)]
            for i in range(width)
        ]
        with self.assertRaisesRegex(ValueError, "intermediate fraction limit"):
            analyze_design(matrix)

    def test_matches_independent_exact_minors_on_small_matrices(self):
        generator = Random(248)

        def draw():
            return Fraction(generator.randint(-2, 2), generator.randint(1, 3))

        for _ in range(64):
            row_count, column_count = generator.randint(1, 5), generator.randint(1, 4)
            matrix = [[draw() for _ in range(column_count)] for _ in range(row_count)]
            contrast = [draw() for _ in range(column_count)]
            with self.subTest(matrix=matrix, contrast=contrast):
                design = analyze_design(matrix)
                rank = _minor_rank(matrix)
                self.assertEqual(design.rank, rank)
                self.assertEqual(len(design.nullspace), column_count - rank)
                for witness in design.nullspace:
                    self.assertTrue(all(sum(a * b for a, b in zip(row, witness, strict=True)) == 0 for row in matrix))
                result = design.check_contrast(contrast)
                self.assertEqual(result.estimable, _minor_rank(matrix + [contrast]) == rank)
                self.assert_certificate(matrix, contrast, result)


if __name__ == "__main__":
    unittest.main()
