"""Smoke tests for the running UI without modifying the user's cards."""

from pathlib import Path

from playwright.sync_api import sync_playwright

SCREENSHOTS = Path(__file__).resolve().parents[1] / "artifacts" / "screenshots"


def check_offer_dates(page):
    page.get_by_role("button", name="新增優惠").click()
    dialog = page.get_by_role("dialog")
    state = dialog.get_by_label("審核狀態")
    start = dialog.get_by_label("開始日期")
    end = dialog.get_by_label("截止日期")
    warning = dialog.get_by_role("alert")
    save = dialog.get_by_role("button", name="儲存")
    start.fill("")
    end.fill("")
    assert not warning.count() and save.is_enabled()
    state.select_option(label="已確認")
    assert "開始日期和截止日期" in warning.inner_text()
    save.click()
    assert start.evaluate("e => e === document.activeElement")
    start.fill("2026-07-01")
    assert "截止日期" in warning.inner_text() and "開始日期" not in warning.inner_text()
    save.click()
    assert end.evaluate("e => e === document.activeElement")
    end.fill("2026-06-30")
    assert "截止日期不能早於開始日期" in warning.inner_text()
    end.fill("2026-07-01")
    assert not warning.count()
    start.fill("")
    assert "開始日期" in warning.inner_text() and "截止日期" not in warning.inner_text()
    state.select_option(label="待確認")
    assert not warning.count() and save.is_enabled()
    page.keyboard.press("Escape")


def check():
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        for scheme, width in [("light", 1360), ("dark", 390)]:
            page = browser.new_page(
                viewport={"width": width, "height": 900}, color_scheme=scheme
            )
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(9000)
            page.goto("http://127.0.0.1:8765")
            page.get_by_text("快速試算").wait_for()
            page.screenshot(path=SCREENSHOTS / f"{scheme}.png")
            assert page.get_by_label("消費金額").input_value() == "3000"
            page.get_by_label("消費通路").fill("momo 12000")
            page.get_by_role("button", name="查詢推薦").click()
            page.get_by_text("一般優惠 · 前三名").first.wait_for()
            assert "360" in page.locator("main").inner_text()
            amount = page.get_by_label("消費金額")
            assert amount.input_value() == "12000"
            rows = page.locator(".rows button")
            assert rows.count() == 12
            assert page.locator(".rows [aria-current] b").inner_text() == "momo"
            momo = (
                page.locator(".rk details")
                .filter(has=page.locator("summary", has_text="富邦 momo"))
                .first
            )
            if momo.get_attribute("open") is None:
                momo.locator("summary").click()
            why = page.locator(".rk .reasons").filter(has_text="360 mo幣").first
            assert why.is_visible() and "360 mo幣" in why.inner_text()
            page.screenshot(path=SCREENSHOTS / f"quote-{scheme}.png")
            amount.fill("")
            rows.filter(has_text="Netflix").first.click()
            page.locator("td .reasons").first.wait_for()
            assert "%" in page.locator("td .reasons").first.inner_text()
            page.screenshot(path=SCREENSHOTS / f"reasons-{scheme}.png")
            amount.fill("390")
            rows.filter(has_text="Netflix").first.click()
            page.get_by_role("heading", name="Netflix 國內").wait_for()
            assert amount.input_value() == "390"
            page.locator("body").press("ArrowDown")
            page.get_by_role("heading", name="YouTube Premium 國內").wait_for()
            rows.filter(has_text="Google One").first.click()
            page.get_by_role("heading", name="Google One 國內").wait_for()
            assert page.get_by_label("付款方式").count() == 0
            for i in range(12):
                if width < 800:
                    page.locator(".mobile").click()
                page.locator("nav a").nth(i).click()
                page.wait_for_timeout(170)
                if i == 2:
                    page.locator("table").first.wait_for()
                    assert page.get_by_label("消費金額").input_value() == "3000"
                    page.locator("h3", has_text="一般優惠 · 各通路淨回饋率").wait_for()
                    page.locator(
                        "h3", has_text="需登錄優惠 · 各通路淨回饋率"
                    ).wait_for()
                    assert page.locator('select[aria-label="優惠類型"]').count() == 0
                    chips = page.locator("main .chips button")
                    assert chips.count() == 12
                    shopee = chips.filter(has_text="蝦皮").first
                    shopee.click()
                    page.locator(
                        "h3", has_text="切換方案後 · 各通路淨回饋率"
                    ).wait_for()
                    for k in ("一般優惠排名", "需登錄優惠排名", "切換方案後排名"):
                        h = page.locator("h3", has_text=k)
                        h.wait_for()
                        assert h.inner_text().startswith("蝦皮 · NT$ 3,000")
                    assert page.locator("th.hl").first.inner_text().startswith("蝦皮")
                    page.screenshot(path=SCREENSHOTS / f"compare-{scheme}.png")
                    shopee.click()
                    assert not page.locator("main .chips [aria-pressed=true]").count()
                    assert not page.locator("th.hl, td.hl").count()
                    assert not page.locator("h3", has_text="排名").count()
                    assert page.locator("h3", has_text="各通路淨回饋率").count() == 3
                    assert page.get_by_label("付款方式").count() == 0
                    assert chips.count() == 12
                if i == 3:
                    page.locator("h3", has_text="一般優惠 · 各消費區間").wait_for()
                    assert page.get_by_label("消費金額").input_value() == "10000"
                    assert "NT$ 10,000" in page.locator("main h2").first.inner_text()
                    page.locator("h3", has_text="需登錄優惠 · 各消費區間").wait_for()
                    assert page.locator('select[aria-label="優惠類型"]').count() == 0
                    assert page.get_by_label("付款方式").count() == 0
                    assert "分析上限" not in page.locator("main").inner_text()
                    assert page.locator("canvas").count() == 0
                    page.screenshot(path=SCREENSHOTS / f"analysis-{scheme}.png")
                    chips = page.locator("main .chips button")
                    assert chips.count() == 12
                    chips.filter(has_text="Netflix").first.click()
                    page.get_by_role("heading", name="Netflix 國內").first.wait_for()
                    page.locator(
                        "h3", has_text="各消費區間的推薦信用卡"
                    ).first.wait_for()
                    assert (
                        page.locator("main .chips [aria-pressed=true]").inner_text()
                        == "Netflix"
                    )
                    if width < 800:
                        page.locator(".mobile").click()
                    page.locator("nav a").nth(1).click()
                    # 各頁的金額分開：刷卡推薦還是剛才填的 390。
                    page.get_by_role("heading", name="Google One 國內").wait_for()
                    assert page.get_by_label("消費金額").input_value() == "390"
                    assert "NT$ 390" in page.locator(".dh p").first.inner_text()
                if i == 4:
                    travel = page.locator("tbody tr", has_text="玉山公務國旅")
                    if travel.count() and "一般消費 1%" in travel.first.inner_text():
                        assert "無上限" in travel.first.inner_text()
                        travel.first.get_by_role("button", name="編輯").click()
                        dialog = page.get_by_role("dialog")
                        assert "1% 無上限" in dialog.inner_text()
                        page.keyboard.press("Escape")
                    page.get_by_role("button", name="編輯").first.click()
                    page.get_by_role("dialog").wait_for()
                    page.keyboard.press("Escape")
                    # 按卡片的「N 筆優惠」，優惠頁的信用卡選單會選好這張卡。
                    cube = page.locator("tbody tr", has_text="國泰 CUBE").first
                    cube.locator(".discovery button").first.click()
                    pick = page.get_by_label("信用卡")
                    pick.wait_for()
                    assert (
                        pick.evaluate("e => e.selectedOptions[0].text") == "國泰 CUBE"
                    )
                    assert page.get_by_label("搜尋").input_value() == ""
                    listed = page.locator("tbody tr").all_inner_texts()
                    assert listed and all("國泰 CUBE" in r for r in listed), listed
                    page.go_back()
                    page.get_by_role("button", name="編輯").first.wait_for()
                if i == 9:
                    page.get_by_role("button", name="整頁確認").first.click()
                    dialog = page.get_by_role("dialog")
                    count = dialog.locator("tbody tr").count()
                    assert count
                    # 只看內容，不送出，以免更動使用者的核對日期。
                    dialog.get_by_role("button", name=f"確認 {count} 筆").wait_for()
                    page.screenshot(path=SCREENSHOTS / f"confirm-{scheme}.png")
                    assert dialog.locator(".fields").evaluate(
                        "e => e.scrollWidth <= e.clientWidth"
                    )
                    page.keyboard.press("Escape")
                if i == 5:
                    rows = page.locator("tbody tr")
                    total = rows.count()
                    page.get_by_label("信用卡").select_option(label="國泰 CUBE")
                    page.wait_for_function(
                        f"document.querySelectorAll('tbody tr').length<{total}"
                    )
                    cube = rows.all_inner_texts()
                    assert cube and all("國泰 CUBE" in r for r in cube), cube
                    page.get_by_label("信用卡").select_option(label="全部信用卡")
                    assert rows.count() == total
                    check_offer_dates(page)
                    page.get_by_role("button", name="檢視").first.click()
                    page.get_by_role("dialog").wait_for()
                    page.keyboard.press("Escape")
                if page.evaluate(
                    "document.documentElement.scrollWidth>window.innerWidth+1"
                ):
                    errors.append((scheme, i, "overflow"))
            page.close()
        browser.close()
    assert not errors, errors


if __name__ == "__main__":
    check()
