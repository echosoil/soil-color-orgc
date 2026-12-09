#!/usr/bin/env python3
"""Local Chromium runtime diagnostic; no service, credentials or uploads."""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright


def classify(exc):
    msg=str(exc).lower()
    if "executable doesn't exist" in msg or "playwright install" in msg:
        return "browser_installation_missing"
    if "missing dependencies" in msg or "shared libraries" in msg or "error while loading shared libraries" in msg:
        return "browser_system_dependencies"
    if "sandbox" in msg:
        return "browser_sandbox_or_permissions"
    if "sigkill" in msg or "oom" in msg or "out of memory" in msg:
        return "browser_killed_possible_resource_issue"
    return "browser_runtime_failure"


def main():
    report={"scope":"local about:blank; no service requests","stage":"playwright_start"}
    try:
        with sync_playwright() as p:
            report["stage"]="chromium_launch"
            report["executable_exists"]=Path(p.chromium.executable_path).is_file()
            browser=p.chromium.launch(headless=True)
            try:
                report["stage"]="new_context"
                ctx=browser.new_context()
                report["stage"]="new_page"
                page=ctx.new_page()
                report["stage"]="local_render"
                page.goto("about:blank")
                page.set_content("<h1>SoilVision browser runtime</h1>")
                assert page.locator("h1").inner_text()=="SoilVision browser runtime"
                report["stage"]="context_close"
                ctx.close()
            finally:
                browser.close()
        report.update(status="PASS",stage="completed")
    except Exception as exc:
        report.update(status="FAIL",error_type=type(exc).__name__,category=classify(exc))
    print(json.dumps(report,indent=2))
    return int(report["status"]!="PASS")


if __name__=="__main__":
    sys.exit(main())
