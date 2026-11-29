"""Exercise the exported dashboard against a separate live companion."""

import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


BASE = Path(__file__).resolve().parents[1]


def inspect(screenshots=None):
    with TemporaryDirectory(prefix="autopilot-ui-") as folder:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        state = Path(folder)
        child = subprocess.Popen([sys.executable, "-m", "autopilot.launcher", "--serve", "--port", str(port)],
                                 cwd=BASE, env={**os.environ, "AUTOPILOT_DATA_DIR": folder},
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(65):
                try:
                    with urlopen(origin + "/health", timeout=1) as response:
                        if json.load(response)["ready"]:
                            break
                except OSError:
                    time.sleep(0.2)
            else:
                raise RuntimeError("Browser smoke companion did not start.")

            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="msedge", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]) if os.name == "nt" else pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                page = browser.new_page(viewport={"width": 1440, "height": 1030}, device_scale_factor=1)
                errors = []
                sockets = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("websocket", lambda conn: sockets.append(conn.url))
                ticket = (state / "bootstrap.key").read_text(encoding="ascii").strip()
                page.goto(origin + "/#ticket=" + ticket, wait_until="domcontentloaded")
                expect(page.get_by_text("Connected", exact=True)).to_be_visible(timeout=15000)
                assert not page.evaluate("location.hash"), "Launcher ticket should be removed from the address"
                expect(page.get_by_text("LIVE", exact=True)).to_be_visible()
                page.get_by_role("textbox", name="Task request").fill("Check my computer and run the subnet exercise")
                page.get_by_role("button", name="Build plan").click()
                expect(page.get_by_role("button", name="Approve and run")).to_be_visible()
                page.get_by_role("button", name="Approve and run").click()
                expect(page.get_by_text("Completed", exact=True)).to_be_visible(timeout=20000)
                assert any("/stream/" in url for url in sockets), "Execution must connect to the live event stream"
                expect(page.get_by_text("Ran a built-in Python program and verified its output.")).to_be_visible()
                program = page.locator(".timeline li").filter(has_text="Ran a built-in Python program")
                program.get_by_text("View evidence", exact=True).click()
                expect(program.get_by_text("192.168.10.0/24", exact=False)).to_be_visible()
                if screenshots:
                    dest = Path(screenshots)
                    dest.mkdir(parents=True, exist_ok=True)
                    page.evaluate("window.scrollTo(0, 0)")
                    page.screenshot(path=dest / "control-room.png", full_page=True, animations="disabled")
                page.get_by_role("textbox", name="Workflow name").fill("Diagnostic replay")
                page.get_by_role("button", name="Save workflow").click()
                expect(page.get_by_text("Saved to Workflows")).to_be_visible()
                page.keyboard.press("Control+k")
                expect(page.get_by_role("dialog")).to_be_visible()
                page.get_by_role("textbox", name="Search commands").fill("Workflows")
                page.get_by_role("dialog").get_by_role("button", name="Workflows").click()
                page.get_by_role("button", name="Diagnostic replay").click()
                expect(page.get_by_role("button", name="Run workflow")).to_be_visible()
                expect(page.get_by_text("0" + str(1), exact=True)).to_be_visible()
                if screenshots:
                    page.screenshot(path=Path(screenshots) / "workflows.png", animations="disabled")

                page.get_by_role("button", name="Control room").click()
                page.get_by_role("button", name="Fill practice form").click()
                page.get_by_role("button", name="Build plan").click()
                page.get_by_role("button", name="Approve and run").click()
                expect(page.get_by_text("Completed", exact=True)).to_be_visible(timeout=30000)
                page.get_by_text("Browser screenshot", exact=True).click()
                image = page.get_by_role("img", name="The completed fields in the isolated practice form")
                expect(image).to_be_visible()
                expect(image).to_have_js_property("complete", True)
                expect(image).not_to_have_js_property("naturalWidth", 0)
                if screenshots:
                    src = image.get_attribute("src")
                    assert src
                    response = page.context.request.get(origin + src)
                    assert response.ok
                    (Path(screenshots) / "browser-evidence.png").write_bytes(response.body())

                page.set_viewport_size({"width": 390, "height": 844})
                page.emulate_media(reduced_motion="reduce")
                page.get_by_role("button", name="Toggle navigation").click()
                expect(page.get_by_role("button", name="Permissions")).to_be_visible()
                page.get_by_role("button", name="Permissions").click()
                expect(page.get_by_role("heading", name="Permissions.")).to_be_visible()
                page.get_by_label("Use static graphics").check()
                page.get_by_role("button", name="Toggle navigation").click()
                page.get_by_role("button", name="Control room").click()
                expect(page.locator(".core-fallback")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth") <= 390
                if screenshots:
                    page.screenshot(path=Path(screenshots) / "mobile.png", animations="disabled")

                page.set_viewport_size({"width": 1440, "height": 950})
                page.emulate_media(reduced_motion="no-preference")
                page.goto(origin + "/welcome/", wait_until="domcontentloaded")
                expect(page.get_by_role("heading", name="Stop clicking. Start commanding.")).to_be_visible()
                if screenshots:
                    expect(page.locator(".welcome-art canvas")).to_be_visible()
                    page.screenshot(path=Path(screenshots) / "welcome.png", animations="disabled")
                page.evaluate("window.scrollTo(0, 185)")
                expect(page.locator(".welcome-art")).to_have_attribute("style", re.compile(r"scale\("))
                page.get_by_role("button", name="Fill a browser form").click()
                expect(page.get_by_text("Fill and read back each field")).to_be_visible()
                assert not errors, errors
                browser.close()
        finally:
            child.terminate()
            child.wait(timeout=10)


if __name__ == "__main__":
    inspect(sys.argv[1] if len(sys.argv) > 1 else None)
    print("Browser smoke test passed.")
