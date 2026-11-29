"""Check the proof viewer in Chromium with Playwright installed."""

import argparse
from contextlib import contextmanager
import csv
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright


SITE = Path(__file__).resolve().parents[2] / "site"


@contextmanager
def serve_site():
    handler = partial(SimpleHTTPRequestHandler, directory=SITE)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            worker.join()


def make_receipt(directory):
    model = directory / "model.csv"
    columns = [f"axis_{index}" for index in range(6)]
    with model.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["sample_id", *columns])
        for row in range(5):
            coefficients = [0] * len(columns)
            coefficients[row] = 1
            coefficients[row + 1] = -(10**12 + 1)
            writer.writerow([f"sample_{row}", *coefficients])
    contrasts = directory / "contrasts.csv"
    with contrasts.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["contrast", *columns])
        writer.writerow(["First axis", 1, 0, 0, 0, 0, 0])

    receipt = directory / "receipt.json"
    cli = [sys.executable, "-m", "omics_design_audit"]
    inputs = ["--model", str(model), "--contrasts", str(contrasts)]
    audit = subprocess.run(
        [*cli, "audit", *inputs, "--output", str(receipt)],
        capture_output=True, text=True,
    )
    if audit.returncode != 1:
        raise RuntimeError(f"Expected a blocked contrast, got exit {audit.returncode}: {audit.stderr}")
    subprocess.run([*cli, "verify", str(receipt), *inputs], check=True)
    return receipt


def make_counts_report(directory):
    source = SITE.parent / "examples/paired"
    output = directory / "paired-counts.json"
    subprocess.run(
        [sys.executable, "-m", "omics_design_audit", "audit", "--counts-only",
         "--model", str(source / "model.csv"), "--contrasts", str(source / "contrasts.csv"),
         "--output", str(output)],
        check=True, capture_output=True, text=True,
    )
    return output


def open_local(page, report):
    opener = page.get_by_role("button", name="Open local receipt")
    with page.expect_file_chooser() as chooser:
        opener.press("Enter")
    chooser.value.set_files(report)


def check_local(page, receipt):
    page.goto((SITE / "index.html").as_uri())
    open_local(page, receipt)
    expect(page.get_by_role("heading", name="Saved proof receipt")).to_be_focused()
    expect(page.locator("#proof-title")).to_have_text("Null-space witness")

    dot = json.loads(receipt.read_text(encoding="utf-8"))["contrasts"][0]["certificate"]["dot"]
    assert len(dot) > 50
    disclosure = page.locator("#proof-equation details")
    summary = disclosure.get_by_label("Full value for the dot product")
    value = disclosure.locator("code")
    assert not disclosure.evaluate("(el) => el.open")
    assert not value.evaluate("(el) => el.checkVisibility()")
    page.get_by_role("button", name="First axis Blocked").focus()
    page.keyboard.press("Tab")
    expect(summary).to_be_focused()
    assert summary.evaluate("(el) => getComputedStyle(el).outlineStyle") == "solid"
    page.keyboard.press("Enter")
    assert disclosure.evaluate("(el) => el.open")
    expect(value).to_be_visible()
    assert value.text_content() == dot
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.keyboard.press("Space")
    assert not disclosure.evaluate("(el) => el.open")
    expect(summary).to_be_focused()


def check_counts_local(page, proof, passing_counts):
    open_local(page, proof)
    expect(page.get_by_role("button", name="First axis Blocked")).to_be_visible()
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    snapshot = SITE / "examples/confounded-counts.json"
    open_local(page, snapshot)
    expect(page.get_by_role("heading", name="Counts-only report")).to_be_focused()
    expect(page.locator("#counts-status")).to_have_text("Audit blocked")
    expect(page.locator("#contrast-total")).to_have_text("2")
    expect(page.locator("#contrast-estimable")).to_have_text("1")
    expect(page.locator("#contrast-blocked")).to_have_text("1")
    expect(page.locator("#alignment-status")).to_have_text("Same sample IDs in a different order.")
    expect(page.locator("#alignment-counts dd")).to_have_text(["0", "0"])
    expect(page.locator("#rank-details")).to_be_hidden()
    expect(page.locator("#detailed-report")).to_be_hidden()
    expect(page.locator("#receipt-json")).to_be_hidden()
    assert page.locator("#receipt-json").get_attribute("href") is None
    assert "First axis" not in page.locator("#receipt").text_content()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")

    bad = json.loads(snapshot.read_bytes())
    bad["contrasts"]["names"] = ["PRIVATE_COEFFICIENT_MARKER"]
    open_local(page, {"name": "unexpected.json", "mimeType": "application/json",
                      "buffer": json.dumps(bad).encode("utf-8")})
    expect(page.get_by_role("alert")).to_have_text("The counts-only report has invalid contrast totals.")
    assert "PRIVATE_COEFFICIENT_MARKER" not in page.locator("body").text_content()
    bad["contrasts"].pop("names")
    bad["status"] = "pass"
    open_local(page, {"name": "inconsistent.json", "mimeType": "application/json",
                      "buffer": json.dumps(bad).encode("utf-8")})
    expect(page.get_by_role("alert")).to_have_text("The counts-only report status disagrees with its totals.")

    open_local(page, passing_counts)
    expect(page.get_by_role("heading", name="Counts-only report")).to_be_focused()
    expect(page.locator("#counts-status")).to_have_text("Audit passed")
    expect(page.locator("#contrast-total")).to_have_text("1")
    expect(page.locator("#alignment-status")).to_have_text("Header unchecked.")
    expect(page.locator("#alignment-counts")).to_be_hidden()

    open_local(page, proof)
    expect(page.get_by_role("heading", name="Saved proof receipt")).to_be_focused()
    expect(page.locator("#counts-report")).to_be_hidden()
    expect(page.locator("#rank-details")).to_be_visible()
    expect(page.locator("#proof-title")).to_have_text("Null-space witness")
    assert not requests, requests


def check_deployed(page, url):
    page.goto(url, wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Condition and batch")).to_be_visible()
    expect(page.locator("#proof-title")).to_have_text("Null-space witness")
    expect(page.locator("#proof-equation")).to_have_text("Xv = 0, cᵀv = -1")
    counts = page.get_by_role("button", name="Counts-only example")
    counts.press("Enter")
    expect(counts).to_have_attribute("aria-pressed", "true")
    expect(counts).to_be_focused()
    assert counts.evaluate("(element) => getComputedStyle(element).textDecorationLine") == "underline"
    expect(page.get_by_role("heading", name="Condition and batch · counts only")).to_be_visible()
    expect(page.locator("#counts-status")).to_have_text("Audit blocked")
    expect(page.locator("#receipt-json")).to_have_attribute("href", "./examples/confounded-counts.json")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.get_by_role("button", name="Paired samples").press("Enter")
    expect(page.get_by_role("heading", name="Paired samples")).to_be_visible()
    expect(page.locator("#proof-title")).to_have_text("Row-space weights")
    expect(page.locator("#counts-report")).to_be_hidden()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Check the shipped example at a deployed site URL")
    args = parser.parse_args()
    with sync_playwright() as runner:
        browser = runner.chromium.launch()
        page = browser.new_page(viewport={"width": 320, "height": 820}, forced_colors="active")
        if args.url:
            check_deployed(page, args.url)
        else:
            with TemporaryDirectory() as directory:
                proof = make_receipt(Path(directory))
                check_local(page, proof)
                with serve_site() as url:
                    check_deployed(page, url)
                    check_counts_local(page, proof, make_counts_report(Path(directory)))
        browser.close()
    print("Proof and counts-only viewer smoke passed at 320px.")


if __name__ == "__main__":
    main()
