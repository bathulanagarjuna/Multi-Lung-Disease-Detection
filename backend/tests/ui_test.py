"""End-to-end browser test of the real UI + real backend code (stub engine instead of the neural net).

    python backend/tests/run_test_server.py 5055      # terminal 1
    python backend/tests/ui_test.py http://127.0.0.1:5055   # terminal 2   (needs: pip install playwright)
"""
import os
import sys
import re

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5055"
CHROME = os.environ.get("CHROME_PATH")
SHOTS = os.environ.get("SHOTS", "/tmp/shots")
os.makedirs(SHOTS, exist_ok=True)
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS  " if cond else "FAIL  ") + name + (f"   [{extra}]" if extra and not cond else ""))


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]) if CHROME else p.chromium.launch(args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 1536, "height": 1024}, accept_downloads=True)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
        page.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" and "three" not in m.text.lower() and "ERR_" not in m.text and "Failed to load resource" not in m.text else None)
        failed_requests = []
        page.on("response", lambda r: failed_requests.append(f"{r.status} {r.url}") if r.status >= 400 and "/api/" in r.url else None)

        def visible_page():
            return page.evaluate("[...document.querySelectorAll('.page')].filter(p=>!p.hidden).map(p=>p.dataset.route)")

        # ---------------------------------------------------------------- empty state + navigation
        page.goto(BASE)
        page.wait_for_selector("#dashPrediction .empty")
        page.screenshot(path=f"{SHOTS}/01_dashboard_empty.png")
        check("dashboard opens directly (no login)", visible_page() == ["dashboard"] and page.locator("text=Login").count() == 0 and page.locator("text=Register").count() == 0)
        check("header stats start at 0", page.inner_text("#statTotal") == "0")
        check("test-stub banner visible", page.is_visible("#healthBanner"))
        routes = ["new-scan", "viewer", "results", "gradcam", "history", "reports", "about", "settings", "dashboard"]
        for r in routes:
            page.click(f'.nav-item[data-route="{r}"]')
            page.wait_for_timeout(250)
            ok = visible_page() == [r] and "active" in (page.get_attribute(f'.nav-item[data-route="{r}"]', "class") or "")
            txt = page.inner_text(f"#page-{r}").strip()
            check(f"nav → {r} opens, highlighted, not empty", ok and len(txt) > 20, f"{visible_page()} {len(txt)}")
        # direct hash navigation + reload keeps page
        page.goto(BASE + "/#history"); page.wait_for_timeout(300)
        check("hash deep-link opens History", visible_page() == ["history"])
        page.goto(BASE + "/#nonsense"); page.wait_for_timeout(300)
        check("unknown hash falls back to dashboard", visible_page() == ["dashboard"])

        # ---------------------------------------------------------------- upload validation
        page.click('.nav-item[data-route="new-scan"]')
        page.set_input_files("#fileInput", "/tmp/notimage.txt")
        page.wait_for_selector("#uploadError:not([hidden])")
        check("rejects .txt with message", "Unsupported" in page.inner_text("#uploadError") and page.is_disabled("#analyzeBtn"))
        page.set_input_files("#fileInput", "/tmp/fake.png")
        page.wait_for_function("document.querySelector('#uploadError').textContent.includes('could not be read')")
        check("rejects corrupt .png with message", page.is_disabled("#analyzeBtn"))
        page.set_input_files("#fileInput", "/tmp/ctA.png")
        page.wait_for_selector("#prevBox:not([hidden])")
        check("valid image shows preview + meta + enables Analyze", page.is_enabled("#analyzeBtn") and "512 × 512" in page.inner_text("#prevMeta") and not page.is_visible("#uploadError"))
        page.screenshot(path=f"{SHOTS}/02_upload_preview.png")
        page.click("#removeBtn")
        check("remove image resets form", page.is_disabled("#analyzeBtn") and page.is_visible("#prevEmpty"))
        # drag & drop
        page.evaluate("""() => { const dt = new DataTransfer();
            const f = new File([new Uint8Array(10)], 'x.dcm'); dt.items.add(f);
            document.querySelector('#dropzone').dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true})); }""")
        page.wait_for_selector("#uploadError:not([hidden])")
        check("drop of .dcm is rejected (DICOM unsupported)", "Unsupported" in page.inner_text("#uploadError"))

        # ---------------------------------------------------------------- analyze
        page.set_input_files("#fileInput", "/tmp/ctA.png")
        page.wait_for_selector("#prevBox:not([hidden])")
        page.fill("#patientId", "UI-TEST-1")
        page.click("#analyzeBtn")
        page.wait_for_function("location.hash === '#dashboard'", timeout=20000)
        page.wait_for_selector("#dashPrediction .pred-banner")
        page.wait_for_timeout(1500)
        check("analysis navigates to dashboard with prediction", page.is_visible("#dashPrediction .pred-banner"))
        check("header stats updated (1 total)", page.inner_text("#statTotal") == "1" and int(page.inner_text("#statNormal")) + int(page.inner_text("#statAbnormal")) == 1)
        pcts = page.eval_on_selector_all("#dashPrediction .bar-row .pct", "els => els.map(e => parseFloat(e.textContent))")
        check("five probability bars shown, sum ≈ 100", len(pcts) == 5 and abs(sum(pcts) - 100) < 0.6, str(pcts))
        check("five Grad-CAM cards", page.locator("#dashCams .cam-card").count() == 5)
        loaded = page.eval_on_selector_all("#dashCams img", "els => els.every(i => i.complete && i.naturalWidth > 0)")
        check("all Grad-CAM images loaded", loaded)
        srcs = page.eval_on_selector_all("#dashCams img.heat", "els => els.map(i => i.src)")
        check("each card uses its own class heatmap URL", len(set(srcs)) == 5)
        check("doughnut chart has 5 segments + legend", page.locator("#dashChart circle").count() == 5 and page.locator("#dashChart .legend div").count() == 5)
        check("key insights rendered", page.locator("#dashInsights li").count() >= 4)
        check("scan image + thumbnail displayed", page.eval_on_selector("#dashScan img", "i => i.naturalWidth > 0") and page.locator("#dashThumbs button").count() == 1)
        page.screenshot(path=f"{SHOTS}/03_dashboard_result.png", full_page=True)

        # ---------------------------------------------------------------- dashboard interactions
        card = page.locator("#dashCams .cam-card").first
        card.locator('[data-m="heatmap"]').click()
        check("cam card mode → heatmap", card.locator(".cam-view").get_attribute("data-mode") == "heatmap")
        card.locator('[data-m="original"]').click()
        check("cam card mode → original", card.locator(".cam-view").get_attribute("data-mode") == "original")
        card.locator("[data-big]").click()
        page.wait_for_selector("#lightbox:not([hidden])")
        check("View larger opens lightbox", page.locator("#lbBody img").count() >= 2)
        page.screenshot(path=f"{SHOTS}/04_lightbox.png")
        page.keyboard.press("Escape")
        check("Escape closes lightbox", page.is_hidden("#lightbox"))
        with page.expect_download() as d:
            card.locator("[data-dl]").click()
        dl = d.value
        path = dl.path()
        check("heatmap download is a real PNG", open(path, "rb").read(8) == b"\x89PNG\r\n\x1a\n" and dl.suggested_filename.endswith(".png"))
        with page.expect_download() as d:
            page.click("#dashSummary [data-dl]")
        check("Download Report gives a real PDF", open(d.value.path(), "rb").read(4) == b"%PDF")
        page.hover("#dashChart .legend div:nth-child(2)")
        check("legend hover updates doughnut center", "Pneumonia" in page.inner_text("#dashChart .donut-c"))
        check("CT views tabs disabled (2D image)", page.locator("#card3d .seg button:not([disabled])").count() == 0)
        check("3D card says illustrative / graceful without Three.js", "Illustrative" in page.inner_text("#card3d"))

        # second + third analysis, then dashboard recent navigation
        for f, pid in (("/tmp/ctB.png", "UI-TEST-2"), ("/tmp/ctD.jpg", "UI-TEST-3")):
            page.click('.nav-item[data-route="new-scan"]')
            page.set_input_files("#fileInput", f)
            page.wait_for_selector("#prevBox:not([hidden])")
            page.fill("#patientId", pid)
            page.click("#analyzeBtn")
            page.wait_for_function("location.hash === '#dashboard' && document.querySelector('#statTotal').textContent !== ''", timeout=20000)
            page.wait_for_timeout(600)
        check("stats count = 3", page.inner_text("#statTotal") == "3")
        check("three thumbnails shown", page.locator("#dashThumbs button").count() == 3)
        before = page.inner_text("#dashNav .lbl")
        page.click("#dnPrev"); page.wait_for_timeout(500)
        check("slice-style navigation moves to older scan", page.inner_text("#dashNav .lbl") != before and "Scan 2 / 3" in page.inner_text("#dashNav .lbl"), page.inner_text("#dashNav .lbl"))
        page.locator("#dashThumbs button").nth(2).click(); page.wait_for_timeout(400)
        check("clicking a thumbnail selects that scan", "on" in (page.locator("#dashThumbs button").nth(2).get_attribute("class") or ""))

        # ---------------------------------------------------------------- results page
        page.click('.nav-item[data-route="results"]'); page.wait_for_selector("#resPrediction .pred-banner")
        check("results page shows prediction, chart, insights, meta", page.locator("#resChart circle").count() == 5 and page.locator("#resInsights li").count() >= 4 and "Analyzed" in page.inner_text("#resMeta"))
        page.screenshot(path=f"{SHOTS}/05_results.png", full_page=True)

        # ---------------------------------------------------------------- grad-cam page
        page.click('.nav-item[data-route="gradcam"]'); page.wait_for_selector("#gcStage .cam-view")
        check("grad-cam page: 5 disease tabs", page.locator("#gcTabs button").count() == 5)
        check("compare mode shows two panels", page.locator("#gcStage figure").count() == 2)
        seen = set()
        for i in range(5):
            page.locator("#gcTabs button").nth(i).click(); page.wait_for_timeout(150)
            seen.add(page.eval_on_selector("#gcStage img.heat", "i => i.src"))
        check("each disease tab loads a different heatmap", len(seen) == 5)
        page.fill("#gcOp", "80"); page.dispatch_event("#gcOp", "input")
        check("opacity slider updates overlay live", "0.8" in (page.get_attribute("#gcStage .cam-view[data-mode='overlay']", "style") or "") and "80%" in page.inner_text("#gcOpOut"))
        page.click('#gcMode [data-mode="heatmap"]'); check("heatmap-only mode", page.locator("#gcStage figure").count() == 1 and page.is_disabled("#gcOp"))
        page.click('#gcMode [data-mode="overlay"]'); check("overlay mode", page.locator("#gcStage figure").count() == 1)
        page.click('#gcMode [data-mode="compare"]')
        page.screenshot(path=f"{SHOTS}/06_gradcam.png", full_page=True)
        with page.expect_download() as d:
            page.click("#gcDlOver")
        check("download overlay is a real JPEG (current opacity)", open(d.value.path(), "rb").read(2) == b"\xff\xd8")
        with page.expect_download() as d:
            page.click("#gcDlHeat")
        check("download heatmap is a PNG", open(d.value.path(), "rb").read(4) == b"\x89PNG")
        page.click("#gcBig"); page.wait_for_selector("#lightbox:not([hidden])"); page.keyboard.press("Escape")
        page.click("#gcOpReset"); check("opacity Default button restores 45%", "45%" in page.inner_text("#gcOpOut"))

        # ---------------------------------------------------------------- viewer
        page.click('.nav-item[data-route="viewer"]'); page.wait_for_selector("#vImg:not([hidden])")
        check("viewer shows current analysis as 2D image", "2D image" in page.inner_text("#vHud") and "Single 2D" in page.inner_text("#vNav"))
        page.click("#vZoomIn"); page.click("#vZoomIn")
        check("zoom in → 156%", page.inner_text("#vZoomLabel") == "156%", page.inner_text("#vZoomLabel"))
        page.click("#vZoomOut"); check("zoom out → 125%", page.inner_text("#vZoomLabel") == "125%")
        page.fill("#vBright", "150"); page.dispatch_event("#vBright", "input"); page.fill("#vContrast", "130"); page.dispatch_event("#vContrast", "input")
        check("brightness/contrast applied to image", "brightness(150%)" in page.get_attribute("#vImg", "style") and "contrast(130%)" in page.get_attribute("#vImg", "style"))
        page.click("#vReset")
        check("reset restores zoom/brightness/contrast", page.inner_text("#vZoomLabel") == "100%" and page.input_value("#vBright") == "100")
        page.click("#vFull"); page.wait_for_timeout(300)
        check("full screen enters on the viewer stage", page.evaluate("document.fullscreenElement && document.fullscreenElement.id") == "vStage")
        page.evaluate("document.exitFullscreen()"); page.wait_for_timeout(300)   # (a real user presses Esc; headless ignores synthetic Esc)
        check("full screen exits cleanly and toolbar is usable again", page.evaluate("!document.fullscreenElement") and page.is_enabled("#vZoomIn"))
        page.set_input_files("#vFiles", ["/tmp/ctC.png", "/tmp/ctA.png", "/tmp/ctB.png"])
        page.wait_for_selector("#vSlice")
        check("series of 3 images → slice slider", "1 / 3" in page.inner_text("#vNav") and page.is_visible("#vAnalyze"))
        page.click("#vNext"); page.click("#vNext")
        check("next slice twice → 3 / 3", "3 / 3" in page.inner_text("#vNav"), page.inner_text("#vNav"))
        page.click("#vPrev"); check("previous slice → 2 / 3", "2 / 3" in page.inner_text("#vNav"))
        page.fill("#vSlice", "1"); page.dispatch_event("#vSlice", "input"); check("slider → slice 1", "1 / 3" in page.inner_text("#vNav"))
        page.screenshot(path=f"{SHOTS}/07_viewer.png", full_page=True)
        page.click("#vCurrent"); check("Current analysis button restores single image", "Single 2D" in page.inner_text("#vNav"))

        # ---------------------------------------------------------------- history
        page.click('.nav-item[data-route="history"]'); page.wait_for_selector("#hBody tr")
        check("history lists 3 records", page.locator("#hBody tr").count() == 3)
        page.fill("#hSearch", "UI-TEST-2"); page.wait_for_timeout(700)
        check("search narrows to 1", page.locator("#hBody tr").count() == 1 and "1 record" in page.inner_text("#hCount"))
        page.fill("#hSearch", "zzzz-none"); page.wait_for_timeout(700)
        check("no-match empty state", page.locator("#hEmpty .empty").count() == 1 and page.locator("#hBody tr").count() == 0)
        page.click("#hClear"); page.wait_for_timeout(500)
        check("clear filters restores all", page.locator("#hBody tr").count() == 3)
        cls = page.inner_text("#hBody tr:first-child .pill")
        page.select_option("#hDisease", cls); page.wait_for_timeout(400)
        check("disease filter works", all(c == cls for c in page.eval_on_selector_all("#hBody .pill", "e => e.map(x => x.textContent)")))
        page.click("#hClear"); page.wait_for_timeout(400)
        page.fill("#hFrom", "2999-01-01"); page.dispatch_event("#hFrom", "change"); page.wait_for_timeout(400)
        check("date filter (future 'from') → none", page.locator("#hBody tr").count() == 0)
        page.fill("#hFrom", "2000-01-01"); page.dispatch_event("#hFrom", "change"); page.fill("#hTo", "2999-12-31"); page.dispatch_event("#hTo", "change"); page.wait_for_timeout(400)
        check("date range containing today → all", page.locator("#hBody tr").count() == 3)
        page.fill("#hFrom", "3000-01-01"); page.dispatch_event("#hFrom", "change"); page.wait_for_timeout(300)
        check("from > to shows message", "after" in page.inner_text("#hEmpty"))
        page.click("#hClear"); page.wait_for_timeout(400)
        page.locator("#hBody tr").first.locator('[data-act="view"]').first.click()
        page.wait_for_selector("#modal:not([hidden])")
        check("details dialog shows probabilities", page.locator("#modalBody .bar-row").count() == 5)
        page.screenshot(path=f"{SHOTS}/08_history_details.png")
        page.click("#modalCancel"); check("Close dismisses dialog", page.is_hidden("#modal"))
        page.screenshot(path=f"{SHOTS}/08b_history.png", full_page=True)
        with page.expect_download() as d:
            page.locator("#hBody tr").first.locator("[data-dl]").click()
        check("history row PDF download", open(d.value.path(), "rb").read(4) == b"%PDF")
        page.locator("#hBody tr").first.locator('[data-act="del"]').click()
        page.wait_for_selector("#modal:not([hidden])")
        page.click("#modalCancel"); page.wait_for_timeout(200)
        check("delete → cancel keeps record", page.locator("#hBody tr").count() == 3)
        page.locator("#hBody tr").first.locator('[data-act="del"]').click()
        page.wait_for_selector("#modal:not([hidden])"); page.click("#modalOk"); page.wait_for_timeout(700)
        check("delete → confirm removes record, stats update", page.locator("#hBody tr").count() == 2 and page.inner_text("#statTotal") == "2")
        # persistence across reload (SQLite)
        page.reload(); page.wait_for_timeout(800)
        check("data persists after reload", page.inner_text("#statTotal") == "2")

        # ---------------------------------------------------------------- reports
        page.click('.nav-item[data-route="reports"]'); page.wait_for_selector("#rpSelect option", state="attached")
        check("reports page lists analyses", page.locator("#rpSelect option").count() == 2 and page.is_visible("#rpPreview .meta"))
        page.fill("#rpPatient", "RP-777"); page.click("#rpSave"); page.wait_for_timeout(600)
        check("patient ID saved to record", "RP-777" in page.inner_text("#rpSelect option:checked"))
        with page.expect_download() as d:
            page.click("#rpDownload")
        pdf = open(d.value.path(), "rb").read()
        check("report PDF download is valid", pdf.startswith(b"%PDF") and d.value.suggested_filename.endswith(".pdf"))
        page.screenshot(path=f"{SHOTS}/09_reports.png", full_page=True)

        # ---------------------------------------------------------------- about
        page.click('.nav-item[data-route="about"]'); page.wait_for_selector("#aboutBody section")
        txt = page.inner_text("#aboutBody")
        check("about page has all sections", all(s in txt for s in ["Project overview", "Problem statement", "Proposed system", "EfficientNet-B0 architecture", "Dataset information", "CLAHE", "training methodology", "Grad-CAM explainability", "Evaluation metrics", "Project limitations"]))
        check("about shows real metrics (81.97% accuracy → 0.8197)", "0.8197" in txt)
        page.evaluate("document.querySelectorAll('#aboutBody img').forEach(i => i.scrollIntoView())"); page.wait_for_timeout(2500)
        imgs = page.eval_on_selector_all("#aboutBody img", "els => els.map(i => i.complete && i.naturalWidth > 0)")
        check("about figures load", len(imgs) >= 5 and all(imgs), str(imgs))
        page.screenshot(path=f"{SHOTS}/10_about.png", full_page=True)

        # ---------------------------------------------------------------- settings
        page.click('.nav-item[data-route="settings"]'); page.wait_for_selector("#setTheme button")
        check("save disabled until a change", page.is_disabled("#setSave"))
        page.click('#setTheme [data-theme-opt="light"]')
        check("theme previews immediately", page.get_attribute("html", "data-theme") == "light" and page.is_enabled("#setSave"))
        page.screenshot(path=f"{SHOTS}/11_settings_light.png", full_page=True)
        page.fill("#setOp", "70"); page.dispatch_event("#setOp", "input")
        page.select_option("#setScale", "shared")
        page.fill("#setInst", "Test Hospital")
        page.click("#setSave"); page.wait_for_timeout(500)
        page.reload(); page.wait_for_timeout(700)
        check("settings persist after reload (server-side)", page.get_attribute("html", "data-theme") == "light")
        page.click('.nav-item[data-route="gradcam"]'); page.wait_for_selector("#gcStage .cam-view")
        check("default opacity setting applied to Grad-CAM page", page.input_value("#gcOp") == "70" and "scaling=shared" in page.eval_on_selector("#gcStage img.heat", "i => i.src"))
        page.click('.nav-item[data-route="settings"]')
        page.click('#setTheme [data-theme-opt="carbon"]'); page.click('.nav-item[data-route="dashboard"]'); page.wait_for_timeout(400)
        check("unsaved theme preview is discarded on leaving", page.get_attribute("html", "data-theme") == "light")
        page.click('.nav-item[data-route="settings"]'); page.click("#setReset"); page.wait_for_selector("#modal:not([hidden])"); page.click("#modalOk"); page.wait_for_timeout(500)
        check("restore defaults → midnight theme", page.get_attribute("html", "data-theme") == "midnight")
        page.click("#setClear"); page.wait_for_selector("#modal:not([hidden])"); page.click("#modalCancel"); page.wait_for_timeout(200)
        check("clear history → cancel keeps data", page.inner_text("#statTotal") == "2")
        page.click("#setClear"); page.wait_for_selector("#modal:not([hidden])"); page.click("#modalOk"); page.wait_for_timeout(900)
        check("clear history → confirm empties everything", page.inner_text("#statTotal") == "0" and page.inner_text("#setCount") == "0")
        page.click('.nav-item[data-route="dashboard"]'); page.wait_for_timeout(300)
        check("dashboard returns to empty state after clear", page.locator("#dashPrediction .empty").count() == 1)
        page.click('.nav-item[data-route="results"]'); page.wait_for_timeout(400); check("results empty state", page.locator("#resultsEmpty .empty").count() == 1)
        page.click('.nav-item[data-route="reports"]'); page.wait_for_timeout(400); check("reports empty state", page.locator("#rpEmpty .empty").count() == 1)

        # ---------------------------------------------------------------- responsive / overflow
        page.click('.nav-item[data-route="new-scan"]'); page.set_input_files("#fileInput", "/tmp/ctA.png"); page.wait_for_selector("#prevBox:not([hidden])")
        page.click("#analyzeBtn"); page.wait_for_function("location.hash === '#dashboard'", timeout=20000); page.wait_for_timeout(1500)
        for w, h in ((1920, 1080), (1366, 768), (1024, 768), (768, 1024), (390, 844)):
            page.set_viewport_size({"width": w, "height": h})
            for r in routes:
                page.goto(f"{BASE}/#{r}"); page.wait_for_timeout(250)
                over = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                check(f"no horizontal overflow {w}px · {r}", over <= 1, f"overflow {over}px")
            page.goto(f"{BASE}/#dashboard"); page.wait_for_timeout(1200)
            page.screenshot(path=f"{SHOTS}/dash_{w}.png", full_page=True)
        page.set_viewport_size({"width": 390, "height": 844}); page.goto(f"{BASE}/#dashboard"); page.wait_for_timeout(400)
        check("mobile: sidebar hidden, menu button visible", page.is_visible("#menuBtn") and not page.is_visible("#sidebar") or page.evaluate("document.querySelector('#sidebar').getBoundingClientRect().right <= 0"))
        page.click("#menuBtn"); page.wait_for_timeout(350)
        check("mobile: menu opens drawer", page.evaluate("document.querySelector('#sidebar').getBoundingClientRect().left >= -1"))
        page.screenshot(path=f"{SHOTS}/mobile_menu.png")
        page.click('#sidebar .nav-item[data-route="history"]'); page.wait_for_timeout(400)
        check("mobile: nav item navigates + closes drawer", visible_page() == ["history"] and page.evaluate("document.querySelector('#sidebar').getBoundingClientRect().right <= 0"))

        check("no JS errors / console errors", not errors, "; ".join(errors[:5]))
        bad = [x for x in failed_requests if " 404 " not in x or "favicon" not in x]
        check("no failed API requests", not bad, "; ".join(bad[:5]))
        browser.close()

    failed = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} UI checks passed")
    if failed:
        print("FAILED:", *failed, sep="\n  - ")
        sys.exit(1)


if __name__ == "__main__":
    main()
