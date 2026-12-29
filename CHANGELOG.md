# Changelog

## 0.3.0

- Compare two model exports against a single contrast table and flag losses even when rank and total estimable counts stay constant.
- Verify both sets of certificates before reporting named transitions or counts only.
- Add a reproducible example with all four outcomes and a CI replay. Existing audit and verify formats are unchanged.

## 0.2.1

- Open counts-only receipts in the browser viewer. The view reports rank and contrast totals without displaying sample names or individual proofs.
- Run the shared, pinned counts-only example in GitHub Actions.

## 0.2.0

- Added `audit --counts-only` for sharing rank, residual degrees of freedom, contrast counts, and optional sample alignment counts. The JSON omits individual names, inputs, and proofs. Use the full receipt for `verify`.
- Added an aggregate upload example that retains passing and blocked results while preserving the CI gate's exit code.
- Included the Nextflow and Galaxy examples and their fixtures in the source distribution. The integrations retain their verified 0.1.0 pins.
- Improved the browser viewer for keyboard use, forced colors, and long exact fractions on small screens.
- Added a hash-pinned offline installation and receipt replay example for the published 0.1.0 wheel.

## 0.1.0

- Released exact rank and contrast certificates for exported designs, optional sample-header reconciliation, independent receipt verification, and synthetic worked examples.
