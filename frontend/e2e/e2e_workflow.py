"""Browser end-to-end check: built frontend + real API (Starlette) over localhost.

Starts both servers itself on a throw-away SQLite file with synthetic seed data.
Needs: built frontend/dist, the backend packages, and Python Playwright with Chromium.
Usage, from the project root:  python frontend/e2e/e2e_workflow.py [screenshot_dir]
"""

import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
PASSWORD = "e2e-only-password"
APP = "http://localhost:5173"
results: list[str] = []


def wait(url):
    for _ in range(100):
        try:
            urllib.request.urlopen(url, timeout=1).close()
            return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"{url} did not start")


def step(name):
    results.append(name)
    print("PASS", name, flush=True)


def shot(page, name):
    if SHOTS:
        page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)


def login(page, who):
    page.goto(APP)
    page.get_by_label("Email").fill(f"{who}@supportflow.example")
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()


def nav(page, name):
    page.get_by_role("navigation", name="Main").get_by_role("link", name=name).click()
    expect(page.get_by_role("heading", level=1, name=name)).to_be_visible()


def run(page, errors):
    page.goto(APP)
    page.get_by_label("Email").fill("alex@supportflow.example")
    page.get_by_label("Password").fill("wrong-password")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("alert")).to_contain_text("Invalid email or password")
    errors.clear()  # the browser logs the expected 401
    step("login rejects a wrong password")

    login(page, "alex")
    expect(page.get_by_text("Total tickets")).to_be_visible()
    shot(page, "01_dashboard")
    step("agent logs in and sees dashboard")

    nav(page, "Support Inbox")
    page.get_by_label("Search").fill("Charged twice")
    expect(page.get_by_role("link", name="Great service")).to_have_count(0)
    page.get_by_role("link", name="Charged twice for my order").click()
    expect(page.get_by_role("heading", name="Conversation history")).to_be_visible()
    expect(page.get_by_role("list", name="Related and duplicate tickets")).to_contain_text(
        "ORD-10482"
    )
    shot(page, "02_ticket")
    step("1. open a ticket (search, conversation, duplicate indicator)")

    page.get_by_role("tab", name="Analysis").click()
    expect(page.get_by_text("Mock AI · deterministic").first).to_be_visible()
    expect(page.get_by_role("cell", name="Matched billing terms")).to_be_visible()
    page.get_by_role("button", name="Run dry run").click()
    expect(page.get_by_text("Would propose")).to_be_visible()
    shot(page, "03_analysis")
    step("2. view analysis and rules preview")

    page.get_by_role("tab", name="AI Reply Assistant").click()
    expect(page.get_by_role("heading", name="Retrieved from knowledge base")).to_be_visible()
    page.get_by_role("link", name="Duplicate or unexpected charges").first.click()
    expect(page.get_by_role("heading", name="Duplicate or unexpected charges")).to_be_visible()
    step("3. inspect a relevant knowledge-base article")

    page.go_back()
    page.get_by_role("tab", name="AI Reply Assistant").click()
    page.get_by_role("button", name="Generate suggestion").click()
    box = page.get_by_label("Reply text (suggestion #")
    expect(box).to_be_editable()
    expect(page.get_by_text("Draft: not sent")).to_be_visible()
    step("4. generate a suggested reply")

    edited = box.input_value() + "\n\nEdited during the end-to-end check."
    box.fill(edited)
    expect(page.get_by_role("button", name="Submit for approval")).to_be_disabled()
    page.get_by_role("button", name="Save draft").click()
    expect(page.get_by_text("Draft saved. Not sent.")).to_be_visible()
    expect(page.get_by_text("edited by alex@supportflow.example")).to_be_visible()
    page.reload()
    page.get_by_role("tab", name="AI Reply Assistant").click()
    expect(page.get_by_label("Reply text (suggestion #")).to_have_value(edited)
    shot(page, "04_reply")
    step("5. edit and save the draft (persists across reload)")

    page.get_by_role("button", name="Submit for approval").click()
    expect(page.get_by_text("Awaiting approval or sending: not sent")).to_be_visible()
    page.get_by_role("tab", name="Actions & approvals").click()
    # a rule already proposed a refund for this ticket, so request an account change
    page.get_by_label("Action type").select_option("account_change")
    page.get_by_label("Requested change").fill("Update billing contact (e2e)")
    page.get_by_role("button", name="Submit account change for approval").click()
    mine = page.locator("article.approval", has_text="Account change")
    expect(mine).to_be_visible()
    expect(mine.get_by_role("button", name="Approve")).to_be_disabled()
    step("6. submit reply and sensitive action; agent cannot approve the sensitive one")

    page.get_by_role("button", name="Submit account change for approval").click()
    expect(page.get_by_role("alert")).to_contain_text("already exists")
    errors.clear()  # expected 409
    step("duplicate request shows the server conflict message")

    reply = page.locator("article.approval", has_text="Send reply")
    reply.get_by_role("button", name="Approve", exact=True).click()
    expect(reply.get_by_text("Approved, not sent.")).to_be_visible()
    reply.get_by_role("button", name="Send reply (simulated)").click()
    reply.get_by_role("button", name="Confirm").click()
    expect(reply.get_by_text("executed by alex@supportflow.example")).to_be_visible()
    page.get_by_role("tab", name="Conversation").click()
    expect(page.get_by_text("Simulated delivery: not sent to anyone")).to_be_visible()
    step("approve, then separately send the reply via the mock channel")

    page.get_by_role("button", name="Sign out").click()
    login(page, "sam")
    nav(page, "Approval Center")
    refund = page.locator("article.approval", has_text=re.compile(r"Refund · Ticket 1(?!\d)"))
    refund.get_by_role("button", name="Approve", exact=True).click()
    expect(refund.get_by_role("alert")).to_contain_text("Amount is required")
    refund.get_by_label("Amount").fill("59.99")
    refund.get_by_label("Currency").fill("USD")
    shot(page, "05_approvals")
    refund.get_by_role("button", name="Approve with changes").click()
    expect(refund).to_have_count(0)  # left the pending list: the server has saved it
    page.get_by_label("Status").select_option("approved")
    refund.get_by_role("button", name="Mark completed").click()
    refund.get_by_role("button", name="Confirm").click()
    expect(refund.get_by_role("alert")).to_contain_text("Say where")
    refund.get_by_label("Completion note").fill("Recorded in test ledger (e2e)")
    refund.get_by_role("button", name="Confirm").click()
    expect(refund).to_have_count(0)
    page.get_by_label("Status").select_option("executed")
    expect(refund).to_be_visible()
    refund.get_by_role("button", name="Show audit history").click()
    expect(refund.get_by_text("Approval executed")).to_be_visible()
    expect(refund.get_by_text("Approval modified")).to_be_visible()
    step("supervisor modifies, approves and records a refund with required fields")

    page.get_by_label("Status").select_option("pending")
    change = page.locator("article.approval", has_text="Account change")
    change.get_by_label("Decision note").fill("Not verified (e2e)")
    change.get_by_role("button", name="Reject").click()
    expect(change).to_have_count(0)
    step("supervisor rejects a proposal")

    page.goto(f"{APP}/#/inbox/1")
    page.get_by_role("tab", name="Audit").click()
    for text in (
        "Suggestion edited",
        "Approval approved",
        "Approval executed",
        "Approval rejected",
    ):
        expect(page.get_by_text(text).first).to_be_visible()
    shot(page, "06_audit")
    step("7. review the ticket audit history")

    nav(page, "Support Inbox")
    page.get_by_role("button", name="New ticket").click()
    page.get_by_role("button", name="Submit").click()
    expect(page.get_by_role("alert")).to_contain_text("Customer name is required")
    page.get_by_label("Customer name").fill("Test Person")
    page.get_by_label("Customer email").fill("test.person@example.com")
    page.get_by_label("Subject").fill("Cannot log in to my account")
    page.get_by_label("Message").fill("I am locked out and need a password reset urgently.")
    page.get_by_role("button", name="Submit").click()
    expect(page.get_by_role("heading", level=2, name="Cannot log in to my account")).to_be_visible()
    detail = page.locator(".ticket-detail")
    detail.get_by_label("Status").select_option("in_progress")
    expect(detail.get_by_text("Ticket updated.")).to_be_visible()
    step("validation, ticket creation and status change")

    page.locator(".filters").get_by_label("Category").select_option("shipping")
    expect(page.locator(".ticket-list li").first).to_contain_text("Shipping")
    page.locator(".filters").get_by_label("Search").fill("zzzz-no-match")
    expect(page.get_by_text("No tickets match")).to_be_visible()
    step("inbox filters and empty state")

    nav(page, "Knowledge Base")
    page.get_by_role("button", name="New article").click()
    page.get_by_label("Title").fill("E2E warranty article")
    page.get_by_label("Body").fill("Warranty claims need the order number.")
    page.get_by_role("button", name="Save article").click()
    expect(page.get_by_role("heading", name="E2E warranty article")).to_be_visible()
    page.get_by_role("button", name="Edit").click()
    page.locator(".ticket-detail").get_by_label("Status", exact=True).select_option("published")
    page.get_by_role("button", name="Save article").click()
    page.get_by_label("Search published articles").fill("warranty claims")
    page.get_by_role("button", name="Search", exact=True).click()
    expect(page.locator(".hits")).to_contain_text("E2E warranty article")
    step("knowledge create, publish and search")

    nav(page, "Automation Rules")
    card = page.locator("section.card", has_text="Route billing")
    card.get_by_role("button", name="Disable").click()
    expect(card.get_by_text("Disabled")).to_be_visible()
    card.get_by_role("button", name="Enable").click()
    expect(card.get_by_text("Enabled")).to_be_visible()
    page.get_by_role("button", name="New rule").click()
    page.get_by_label("Name").fill("E2E warranty routing")
    page.get_by_label("Keywords").fill("warranty")
    page.get_by_label("Assign team").select_option("returns")
    page.get_by_role("button", name="Save rule").click()
    expect(page.get_by_role("heading", name="E2E warranty routing")).to_be_visible()
    shot(page, "07_rules")
    step("rules disable, enable and create")

    nav(page, "Analytics")
    expect(page.get_by_role("heading", name="Resolution time")).to_be_visible()
    expect(page.get_by_text("nothing to measure").first).to_be_visible()
    shot(page, "08_analytics")
    nav(page, "Settings")
    expect(page.get_by_text("Mock only").first).to_be_visible()
    step("analytics (no invented resolution metrics) and settings")

    page.get_by_role("button", name="Sign out").click()
    login(page, "admin")
    nav(page, "Settings")
    page.get_by_label("Name").fill("Temp Agent")
    page.get_by_label("Email").fill("temp@supportflow.example")
    page.get_by_label("Initial password").fill("temporary-pass-1")
    page.get_by_role("button", name="Create agent").click()
    row = page.get_by_role("row", name="Temp Agent")
    row.get_by_role("button", name="Deactivate").click()
    expect(row.get_by_text("Inactive")).to_be_visible()
    step("admin creates and deactivates an agent")

    page.set_viewport_size({"width": 390, "height": 844})
    for path in (
        "dashboard",
        "inbox",
        "inbox/1",
        "approvals",
        "knowledge",
        "rules",
        "analytics",
        "settings",
    ):
        page.goto(f"{APP}/#/{path}")
        page.wait_for_load_state("networkidle")
        wide = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        assert wide <= 1, f"{path} overflows by {wide}px"
        if path in ("dashboard", "inbox/1"):
            shot(page, f"09_mobile_{path.replace('/', '_')}")
    step("no page-level horizontal overflow at 390px")

    page.get_by_role("button", name="Sign out").click()
    errors_before = len(errors)
    page.get_by_role("button", name="Open read-only demo").click()
    expect(page.get_by_text("DEMO DATA")).to_be_visible()
    page.goto(f"{APP}/#/inbox/2")
    page.get_by_role("tab", name="AI Reply Assistant").click()
    page.get_by_role("button", name="Generate suggestion").click()
    expect(page.get_by_role("alert").first).to_contain_text("read-only")
    shot(page, "10_demo")
    assert len(errors) == errors_before
    step("demo fallback is labelled and refuses writes")


def main():
    if not (ROOT / "frontend" / "dist" / "app.js").exists():
        raise SystemExit("Build the frontend first.")
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        env = {
            **os.environ,
            "PYTHONPATH": str(ROOT),
            "PYTHONDONTWRITEBYTECODE": "1",
            "DATABASE_URL": f"sqlite:///{tmp}/e2e.db",
            "SUPPORTFLOW_SECRET_KEY": "e2e-secret-key-" * 4,
            "SUPPORTFLOW_SEED_PASSWORD": PASSWORD,
            "SUPPORTFLOW_LOG_LEVEL": "WARNING",
        }
        subprocess.run(
            [sys.executable, "-m", "supportflow.cli", "seed"], cwd=tmp, env=env, check=True
        )
        api_log = open(f"{tmp}/api.log", "w+")
        servers = [
            subprocess.Popen(
                [sys.executable, "-m", "supportflow.api.server"],
                cwd=tmp,
                env=env,
                stdout=api_log,
                stderr=subprocess.STDOUT,
            ),
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "http.server",
                    "5173",
                    "--bind",
                    "127.0.0.1",
                    "-d",
                    str(ROOT / "frontend" / "dist"),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ),
        ]
        try:
            wait("http://127.0.0.1:8000/health")
            wait("http://127.0.0.1:5173/")
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport={"width": 1280, "height": 850})
                page.set_default_timeout(8000)
                errors: list[str] = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: m.type == "error" and errors.append(m.text))
                try:
                    run(page, errors)
                except Exception:
                    shot(page, "failure")
                    print("console:", errors)
                    raise
                assert not errors, errors
                browser.close()
            api_log.seek(0)
            log = api_log.read()
            assert "Traceback" not in log, log
        finally:
            for server in servers:
                server.terminate()
                server.wait(timeout=10)
            api_log.close()
    print(f"\n{len(results)} end-to-end steps passed")


if __name__ == "__main__":
    main()
