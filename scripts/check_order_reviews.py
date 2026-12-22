"""Exercise order reviews using two Chrome sessions and a temporary demo database."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


project = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as directory, socket.socket() as listener:
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    listener.close()
    base = f"http://127.0.0.1:{port}"
    environment = dict(os.environ, DATABASE_URL="sqlite:///" + (Path(directory) / "qa.db").as_posix(),
                       ENGINE_MODE="demo", SEED_DEMO="true", APP_ENV="development")
    python = sys.executable
    if os.name == "nt" and sys.prefix != sys.base_prefix:
        # Launch the interpreter directly so terminate() closes SQLite before cleanup.
        # The Windows virtual environment launcher otherwise leaves a child behind.
        python = sys._base_executable
        environment["PYTHONPATH"] = str(Path(sys.prefix) / "Lib" / "site-packages")
    server = subprocess.Popen([python, "-m", "uvicorn", "app.main:app",
                               "--port", str(port)], cwd=project, env=environment)
    try:
        for _ in range(90):
            if server.poll() is not None:
                raise RuntimeError("Test server stopped during startup")
            try:
                with urlopen(base + "/ready", timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(.5)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            customer, agent = browser.new_page(), browser.new_page()
            errors = []
            for page, persona in [(customer, "customer"), (agent, "agent")]:
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base)
                page.locator(f"[data-persona={persona}]").click()
                page.locator("#login-submit").click()
                expect(page.locator("#workspace")).to_be_visible()
            agent.locator("[data-view=tickets]").click()
            customer.locator("#message").fill("Track ORD-1002")
            customer.locator("#send").click()
            customer.get_by_text("Refund or cancel an order", exact=True).click()
            for action, number, decision, expected in [
                ("refund", "ORD-1003", "declined", "Delivered"),
                ("refund", "ORD-1003", "approved", "Refunded"),
                ("cancellation", "ORD-1002", "approved", "Cancelled")
            ]:
                order = customer.locator("#orders-list tr").filter(has_text=number)
                order.get_by_text("Request " + action).click()
                customer.locator("#review-note").fill("Ordered the wrong size")
                customer.locator("#submit-review").click()
                expect(customer.locator("#order-review")).to_contain_text("pending")
                expect(customer.locator("#order-review button")).to_have_count(0)
                ticket = agent.locator(".ticket-card").filter(has_text=number).filter(has_text="pending")
                expect(ticket).to_be_visible(timeout=15000)
                ticket.get_by_text("Open conversation").click()
                agent.locator("#order-review button").click()
                expect(agent.locator("#review-reason")).to_have_text("Ordered the wrong size")
                agent.locator("#review-decision").select_option(decision)
                if action == "refund" and decision == "approved":
                    agent.locator("#inspection").check()
                agent.locator("#review-note").fill("Checked the return" if action == "refund" else "Cancelled before shipping")
                if decision == "approved" and action == "refund":
                    expect(agent.locator("#submit-review")).to_be_in_viewport(ratio=1)
                    agent.screenshot(path=str(project / "evaluation" / "decision.png"))
                agent.locator("#submit-review").click()
                expect(agent.locator("#order-review")).to_contain_text(decision)
                expect(customer.locator("#order-review")).to_contain_text(decision,timeout=15000)
                expect(customer.locator("#support-transcript .staff")).to_have_count(1)
                for page in (agent,customer):
                    page.locator("#close-support").click()
                customer.locator("[data-view=orders]").click()
                expect(order.locator(".status")).to_have_text(expected)
                customer.set_viewport_size({"width":390,"height":844})
            customer.screenshot(path=str(project / "evaluation" / "orders-mobile.png"))
            assert not errors, errors
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=15)
print("PASS: decline, reapply, approve refund, cancel, mobile order state and customer notification")
