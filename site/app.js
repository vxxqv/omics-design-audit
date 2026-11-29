"use strict";

const RECEIPT_FORMAT = "omics-design-audit/v1";
const COUNTS_FORMAT = "omics-design-audit/counts-v1";
const MAX_BYTES = 16 * 1024 * 1024;
const INLINE_VALUE_LENGTH = 24;
const fraction = /^-?(?:0|[1-9][0-9]{0,2466})(?:\/[1-9][0-9]{0,2466})?$/;
const examples = {
  confounded: {
    title: "Condition and batch",
    path: "./examples/confounded.json",
    context: "Condition B occurs in exactly the same samples as batch 2. The combined contrast is estimable. The condition-only contrast has a null-space witness.",
  },
  paired: {
    title: "Paired samples",
    path: "./examples/paired.json",
    context: "Each pair includes a sample in condition A and condition B. The condition contrast is estimable with the pair effect in the design.",
  },
  counts: {
    title: "Condition and batch · counts only",
    path: "./examples/confounded-counts.json",
    context: "This report summarizes the condition and batch example for sharing.",
  },
};
const alignments = {
  aligned: "Sample IDs and order agree.",
  reordered: "Same sample IDs in a different order.",
  mismatch: "Sample IDs differ between inputs.",
};
const id = (value) => document.getElementById(value);
const text = (name, value) => { id(name).textContent = value; };
const sampleButtons = [...document.querySelectorAll("[data-example]")];
const fileInput = id("file-input");
let revision = 0;

function node(tag, content, className) {
  const el = document.createElement(tag);
  if (content !== undefined) el.textContent = content;
  if (className) el.className = className;
  return el;
}

function textList(value, length) {
  return Array.isArray(value) && value.length <= length
    && value.every((item) => typeof item === "string" && item.length > 0
      && item.length <= 512 && Array.from(item).length <= 256);
}

function exact(value) {
  return typeof value === "string" && value.trim() === value && fraction.test(value);
}

function vector(value, length) {
  return Array.isArray(value) && value.length === length && value.every(exact);
}

function positions(value, limit, expected) {
  return Array.isArray(value) && value.length === expected
    && value.every((item) => Number.isInteger(item) && item >= 1 && item <= limit)
    && new Set(value).size === value.length;
}

function hasFields(value, fields) {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    && Object.keys(value).length === fields.length && fields.every((field) => Object.hasOwn(value, field));
}

function boundedInteger(value, minimum, maximum) {
  return Number.isInteger(value) && value >= minimum && value <= maximum;
}

function parseCounts(receipt) {
  if (!hasFields(receipt, ["format", "status", "design", "alignment", "contrasts"])) {
    throw new Error("A counts-only report must contain only the aggregate fields.");
  }
  const { design, contrasts, alignment } = receipt;
  if (!hasFields(design, ["samples", "columns", "rank", "residual_df"])
    || !boundedInteger(design.samples, 1, 512) || !boundedInteger(design.columns, 1, 64)
    || !boundedInteger(design.rank, 0, Math.min(design.samples, design.columns))
    || design.residual_df !== design.samples - design.rank) {
    throw new Error("The counts-only report has invalid design dimensions.");
  }
  if (!hasFields(contrasts, ["total", "estimable", "non_estimable"])
    || !boundedInteger(contrasts.total, 1, 32) || !boundedInteger(contrasts.estimable, 0, contrasts.total)
    || contrasts.non_estimable !== contrasts.total - contrasts.estimable) {
    throw new Error("The counts-only report has invalid contrast totals.");
  }
  if (alignment !== null) {
    if (!hasFields(alignment, ["status", "absent_from_model", "missing_from_header"])
      || typeof alignment.status !== "string" || !Object.hasOwn(alignments, alignment.status)
      || !boundedInteger(alignment.absent_from_model, 0, 512)
      || !boundedInteger(alignment.missing_from_header, 0, design.samples)) {
      throw new Error("The counts-only report has invalid sample alignment totals.");
    }
    const headerSize = design.samples - alignment.missing_from_header + alignment.absent_from_model;
    const differs = alignment.absent_from_model > 0 || alignment.missing_from_header > 0;
    if (!boundedInteger(headerSize, 1, 512) || (alignment.status === "mismatch") !== differs) {
      throw new Error("The counts-only report has inconsistent sample alignment totals.");
    }
  }
  const blocked = contrasts.non_estimable > 0 || alignment?.status === "mismatch";
  if (receipt.status !== (blocked ? "blocked" : "pass")) {
    throw new Error("The counts-only report status disagrees with its totals.");
  }
  return receipt;
}

function parseReceipt(value) {
  let receipt;
  try {
    receipt = JSON.parse(value);
  } catch {
    throw new Error("Open a complete JSON receipt from Omics Design Audit.");
  }
  if (receipt?.format === COUNTS_FORMAT) return parseCounts(receipt);
  if (receipt?.format !== RECEIPT_FORMAT) {
    throw new Error("Open an Omics Design Audit proof receipt or counts-only report.");
  }
  const { design, contrasts, alignment } = receipt;
  if (!design || !textList(design.columns, 64) || !design.columns.length
    || !Number.isInteger(design.samples) || design.samples < 1 || design.samples > 512
    || !Number.isInteger(design.rank) || design.rank < 0
    || design.rank > Math.min(design.samples, design.columns.length)
    || design.residual_df !== design.samples - design.rank) {
    throw new Error("The receipt has invalid design dimensions.");
  }
  if (!Array.isArray(contrasts) || !contrasts.length || contrasts.length > 32) {
    throw new Error("The receipt must contain between 1 and 32 contrasts.");
  }
  for (const contrast of contrasts) {
    const proof = contrast?.certificate;
    if (!textList([contrast?.name], 1) || !vector(contrast.coefficients, design.columns.length)
      || typeof contrast.estimable !== "boolean" || !proof) {
      throw new Error("A contrast is missing a viewable certificate.");
    }
    const viewable = contrast.estimable
      ? proof.kind === "row_space" && vector(proof.weights, design.samples)
      : proof.kind === "null_space" && vector(proof.vector, design.columns.length) && exact(proof.dot);
    if (!viewable) throw new Error("A certificate has an invalid shape for this design.");
  }
  if (alignment != null && (typeof alignment.status !== "string"
    || !Object.hasOwn(alignments, alignment.status)
    || !textList(alignment.missing_from_header, 512) || !textList(alignment.absent_from_model, 512)
    || (alignment.status !== "mismatch"
      && !positions(alignment.header_positions_in_model_order, design.samples, design.samples)))) {
    throw new Error("The receipt has invalid sample header information.");
  }
  return receipt;
}

function addPair(list, name, value) {
  list.append(node("dt", name), node("dd", value));
}

function showAlignment(alignment, countsOnly) {
  const details = id("alignment-details");
  const evidence = id("alignment-evidence");
  const counts = id("alignment-counts");
  text("alignment-status", alignment ? alignments[alignment.status] : "Header unchecked.");
  details.open = false;
  evidence.replaceChildren();
  counts.replaceChildren();
  if (countsOnly && alignment) {
    addPair(counts, "Missing from the feature header", alignment.missing_from_header);
    addPair(counts, "Header IDs absent from the model", alignment.absent_from_model);
  } else if (alignment?.status === "mismatch") {
    addPair(evidence, "Missing from the feature header", alignment.missing_from_header.join(", ") || "None");
    addPair(evidence, "Header IDs absent from the model", alignment.absent_from_model.join(", ") || "None");
  } else if (alignment) {
    addPair(evidence, "Header positions in model order (1-based)", alignment.header_positions_in_model_order.join(", "));
  }
  details.hidden = !evidence.children.length;
  counts.hidden = !counts.children.length;
}

function showRank(design) {
  const details = id("rank-details");
  const evidence = id("rank-evidence");
  const proof = design?.certificate;
  evidence.replaceChildren();
  details.open = false;
  const width = design?.columns.length;
  const valid = proof && positions(proof.minor_rows, design.samples, design.rank)
    && positions(proof.minor_columns, width, design.rank)
    && Array.isArray(proof.nullspace) && proof.nullspace.length === width - design.rank;
  details.hidden = !valid;
  if (valid) {
    addPair(evidence, "Minor rows and columns (1-based)",
      "[" + proof.minor_rows.join(", ") + "] × [" + proof.minor_columns.join(", ") + "]");
    addPair(evidence, "Recorded kernel basis vectors", proof.nullspace.length);
  }
}

function exactValue(value, context) {
  if (value.length <= INLINE_VALUE_LENGTH) return document.createTextNode(value);
  const details = node("details", undefined, "exact-disclosure");
  const summary = node("summary", "Full value");
  summary.setAttribute("aria-label", `Full value for ${context}`);
  details.append(summary, node("code", value));
  return details;
}

function proofTable(caption, headings, rows) {
  const table = node("table", undefined, "vector-table");
  table.createCaption().textContent = caption;
  const header = table.createTHead().insertRow();
  for (const name of headings) {
    const field = node("th", name);
    field.scope = "col";
    header.append(field);
  }
  const body = table.createTBody();
  for (const [label, ...values] of rows) {
    const row = body.insertRow();
    const labelCell = node("th", label);
    labelCell.scope = "row";
    row.append(labelCell);
    for (const [index, value] of values.entries()) {
      const cell = row.insertCell();
      cell.append(exactValue(value, `${headings[index + 1]}, ${headings[0]} ${label}`));
    }
  }
  return table;
}

function showContrast(design, contrast, buttons, index) {
  for (const [position, button] of buttons.entries()) {
    button.setAttribute("aria-pressed", String(position === index));
  }
  const proof = contrast.certificate;
  text("proof-title", contrast.estimable ? "Row-space weights" : "Null-space witness");
  text("proof-summary", contrast.estimable
    ? "The certificate gives sample-row weights that reconstruct the selected contrast."
    : "The recorded direction changes the selected contrast while leaving fitted values unchanged.");
  const equation = id("proof-equation");
  if (contrast.estimable) {
    equation.textContent = "Xᵀw = c";
  } else {
    equation.replaceChildren("Xv = 0, cᵀv = ", exactValue(proof.dot, "the dot product"));
  }
  const rows = design.columns.map((name, index) => contrast.estimable
    ? [name, contrast.coefficients[index]]
    : [name, contrast.coefficients[index], proof.vector[index]]);
  const headings = contrast.estimable ? ["Coefficient", "Contrast c"] : ["Coefficient", "Contrast c", "Witness v"];
  const data = id("proof-data");
  data.replaceChildren(proofTable("Contrast in model column order", headings, rows));
  if (contrast.estimable) {
    const weights = proof.weights.map((value, index) => [index + 1, value]).filter((row) => row[1] !== "0");
    data.append(proofTable("Nonzero sample-row weights", ["Model row (1-based)", "Weight w"], weights));
  }
}

function showDetailed(design, contrasts) {
  const buttons = contrasts.map((contrast) => {
    const button = node("button", undefined, "contrast-button");
    button.type = "button";
    const badge = node("span", contrast.estimable ? "Estimable" : "Blocked", "badge");
    badge.dataset.outcome = contrast.estimable ? "estimable" : "blocked";
    button.append(node("span", contrast.name), badge);
    return button;
  });
  for (const [index, button] of buttons.entries()) {
    button.addEventListener("click", () => showContrast(design, contrasts[index], buttons, index));
  }
  id("contrast-choices").replaceChildren(...buttons);
  showContrast(design, contrasts[0], buttons, 0);
}

function showCounts(receipt) {
  for (const name of ["contrast-choices", "proof-title", "proof-summary", "proof-equation", "proof-data"]) {
    id(name).replaceChildren();
  }
  const status = id("counts-status");
  status.dataset.outcome = receipt.status === "pass" ? "estimable" : "blocked";
  status.textContent = receipt.status === "pass" ? "Audit passed" : "Audit blocked";
  text("contrast-total", receipt.contrasts.total);
  text("contrast-estimable", receipt.contrasts.estimable);
  text("contrast-blocked", receipt.contrasts.non_estimable);
}

function showReceipt(receipt, example, focus = false) {
  const sample = examples[example];
  const { design, contrasts } = receipt;
  const countsOnly = receipt.format === COUNTS_FORMAT;
  for (const button of sampleButtons) {
    button.setAttribute("aria-pressed", String(button.dataset.example === example));
  }
  text("receipt-source", sample ? "Synthetic example" : "Local file");
  text("receipt-title", sample?.title ?? (countsOnly ? "Counts-only report" : "Saved proof receipt"));
  const context = countsOnly
    ? "This report contains aggregate totals. Open a full proof receipt to inspect individual certificates."
    : "Values below are read from your receipt. Use the CLI to verify them against the original inputs.";
  text("receipt-context", sample?.context ?? context);
  text("sample-count", design.samples);
  text("column-count", countsOnly ? design.columns : design.columns.length);
  text("design-rank", design.rank);
  text("residual-df", design.residual_df);
  showRank(countsOnly ? null : design);
  showAlignment(receipt.alignment, countsOnly);
  const download = id("receipt-json");
  download.hidden = !sample;
  if (sample) download.href = sample.path;
  else download.removeAttribute("href");
  id("detailed-report").hidden = countsOnly;
  id("counts-report").hidden = !countsOnly;
  if (countsOnly) showCounts(receipt);
  else showDetailed(design, contrasts);
  id("receipt").hidden = false;
  if (focus) id("receipt-title").focus();
}

function error(message = "") {
  text("viewer-error", message);
  id("viewer-error").hidden = !message;
}

async function loadExample(example) {
  const request = ++revision;
  error();
  if (location.protocol === "file:") {
    text("viewer-status", "Open a saved receipt, or serve this folder locally to explore the bundled examples.");
    return;
  }
  text("viewer-status", "Loading the synthetic example…");
  try {
    const response = await fetch(examples[example].path, { redirect: "error" });
    if (!response.ok) throw new Error("The sample receipt is unavailable.");
    const receipt = parseReceipt(await response.text());
    if (request === revision) {
      text("viewer-status", "");
      showReceipt(receipt, example);
    }
  } catch {
    if (request === revision) {
      text("viewer-status", "");
      error("The bundled example could not be loaded. Open a saved receipt to keep exploring.");
    }
  }
}

for (const button of sampleButtons) {
  button.addEventListener("click", () => loadExample(button.dataset.example));
}
id("open-file").addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", async () => {
  const file = fileInput.files[0];
  fileInput.value = "";
  if (!file) return;
  const request = ++revision;
  text("viewer-status", "");
  error();
  if (file.size > MAX_BYTES) {
    error("The receipt exceeds the 16 MiB viewing limit.");
    return;
  }
  let raw;
  try {
    raw = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
  } catch {
    if (request === revision) error("The file could not be read as UTF-8 JSON.");
    return;
  }
  if (request !== revision) return;
  try {
    showReceipt(parseReceipt(raw), "", true);
  } catch (exception) {
    error(exception.message);
  }
});

loadExample("confounded");
