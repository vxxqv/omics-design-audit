# Export synthetic model.matrix cases and an independent base R QR reference.

write_csv <- function(table, path) {
  csv_row <- function(fields) {
    escaped <- gsub('"', '""', enc2utf8(fields), fixed = TRUE, useBytes = TRUE)
    paste0('"', escaped, '"', collapse = ",")
  }
  # Binary output avoids native-locale substitution and platform line endings.
  connection <- file(path, open = "wb")
  on.exit(close(connection))
  writeLines(csv_row(names(table)), connection, useBytes = TRUE)
  for (i in seq_len(nrow(table))) {
    fields <- vapply(table, function(column) as.character(column[[i]]), character(1))
    writeLines(csv_row(fields), connection, useBytes = TRUE)
  }
}

export_case <- function(root, name, sample_ids, design, weights,
                        expected_rank, expected_estimable) {
  coefficients <- matrix(
    0, nrow = length(weights), ncol = ncol(design),
    dimnames = list(names(weights), colnames(design))
  )
  for (contrast in names(weights)) {
    terms <- weights[[contrast]]
    stopifnot(all(names(terms) %in% colnames(design)))
    coefficients[contrast, names(terms)] <- terms
  }

  rank <- qr(design, LAPACK = FALSE)$rank
  estimable <- vapply(seq_len(nrow(coefficients)), function(i) {
    qr(rbind(design, coefficients[i, ]), LAPACK = FALSE)$rank == rank
  }, logical(1))
  stopifnot(rank == expected_rank, identical(estimable, expected_estimable))

  directory <- file.path(root, name)
  if (!dir.create(directory)) stop("Cannot create case directory: ", directory)
  model_table <- data.frame(sample_id = sample_ids, design, check.names = FALSE)
  contrast_table <- data.frame(
    contrast = rownames(coefficients), coefficients, check.names = FALSE
  )
  reference <- data.frame(
    contrast = rownames(coefficients), rank = rank,
    residual_df = nrow(design) - rank, estimable = estimable
  )
  write_csv(model_table, file.path(directory, "model.csv"))
  write_csv(contrast_table, file.path(directory, "contrasts.csv"))
  write_csv(reference, file.path(directory, "r-reference.csv"))
}

args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 1L || !nzchar(args[[1L]])) {
  stop("Usage: Rscript --vanilla integrations/r/export_cases.R OUTPUT_DIRECTORY")
}
root <- args[[1L]]
if (file.exists(root) || !dir.create(root, recursive = TRUE)) {
  stop("Choose a new output directory: ", root)
}
options(contrasts = c("contr.treatment", "contr.poly"), OutDec = ".")

paired <- data.frame(
  pair = factor(rep(c("P1", "P2", "P3"), each = 2L), levels = c("P1", "P2", "P3")),
  condition = factor(rep(c("control", "treated"), 3L), levels = c("control", "treated"))
)
export_case(
  root, "paired", c("001", "002", "003", "004", "unit-05,control", "unit-06-\u00e9"),
  stats::model.matrix(~ pair + condition, paired),
  list(treatment = c(conditiontreated = 1), half_treatment = c(conditiontreated = 0.5)),
  4L, c(TRUE, TRUE)
)

aliased <- data.frame(
  batch = factor(rep(c("A", "B"), each = 3L), levels = c("A", "B")),
  condition = factor(rep(c("control", "treated"), each = 3L), levels = c("control", "treated"))
)
export_case(
  root, "aliased", paste0("sample-", seq_len(nrow(aliased))),
  stats::model.matrix(~ batch + condition, aliased),
  list(condition_only = c(conditiontreated = 1), batch_only = c(batchB = 1),
       combined = c(batchB = 1, conditiontreated = 1)),
  2L, c(FALSE, FALSE, TRUE)
)

missing_interaction <- data.frame(
  group = factor(rep(c("base", "base", "other"), each = 2L), levels = c("base", "other")),
  condition = factor(rep(c("control", "treated", "control"), each = 2L),
                     levels = c("control", "treated"))
)
export_case(
  root, "missing-interaction", paste0("sample-", seq_len(nrow(missing_interaction))),
  stats::model.matrix(~ group * condition, missing_interaction),
  list(base_treatment = c(conditiontreated = 1),
       interaction = c("groupother:conditiontreated" = 1)),
  3L, c(TRUE, FALSE)
)
