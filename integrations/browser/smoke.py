"""Check the proof viewer in Chromium with Playwright installed."""

import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


SITE = Path(__file__).resolve().parents[2] / "site"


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


def check_local(page, receipt):
    page.goto((SITE / "index.html").as_uri())
    opener = page.get_by_role("button", name="Open local receipt")
    with page.expect_file_chooser() as chooser:
        opener.press("Enter")
    chooser.value.set_files(receipt)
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


def check_deployed(page, url):
    page.goto(url, wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Condition and batch")).to_be_visible()
    expect(page.locator("#proof-title")).to_have_text("Null-space witness")
    expect(page.locator("#proof-equation")).to_have_text("Xv = 0, cᵀv = -1")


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
                check_local(page, make_receipt(Path(directory)))
        browser.close()
    print("Proof viewer smoke passed at 320px.")


if __name__ == "__main__":
    main()
