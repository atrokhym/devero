"""LBM uses the target visit date after copying and before Save."""

from unittest.mock import Mock

import pytest
from playwright.sync_api import TimeoutError, sync_playwright

import devero_copier_note as copier


@pytest.mark.parametrize("current", ["", "Clear", "10/01/2026"])
@pytest.mark.parametrize("lbm_page", [1, 2])
def test_lbm_replaces_copied_and_existing_dates_before_save(monkeypatch, current, lbm_page):
    monkeypatch.setattr(copier, "wait_for_form_inputs", lambda *args, **kwargs: 200)
    monkeypatch.setattr(copier, "wait_for_page_extraction_ready", lambda *args, **kwargs: {"ready": True})
    monkeypatch.setattr(copier, "_set_billing_code", lambda *args, **kwargs: 0)
    monkeypatch.setattr(copier, "_fill_pedal_pulses", lambda *args: 0)
    def copy_linked_forms(target):
        # A later form update must not leave LBM at the copied source date.
        target.locator('[name="lbd_LastBm_Chk"]').fill("10/02/2026")

    monkeypatch.setattr(copier, "inject_composite_linked_forms", copy_linked_forms)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        content = '''
            <input name="lbd_LastBm_Chk" onchange="window.accepted = this.value">
            <input name="unrelated" value="Preserved">
        '''
        def load_lbm():
            page.set_content(content)
            page.locator('[name="lbd_LastBm_Chk"]').fill(current)

        def next_page(target, page_num):
            if lbm_page == 2 and page_num == 1:
                load_lbm()
                return True
            return False

        monkeypatch.setattr(copier, "go_to_next_page", next_page)
        if lbm_page == 1:
            load_lbm()
        else:
            page.set_content('<input name="page_one">')
        saved = []

        def save(target):
            assert target.locator('[name="lbd_LastBm_Chk"]').input_value() == "10/11/2026"
            assert target.evaluate("window.accepted") == "10/11/2026"
            assert target.locator('[name="unrelated"]').input_value() == "Preserved"
            saved.append(True)

        monkeypatch.setattr(copier, "_save_target_note", save)
        copier.inject_all_pages_target(page, {
            "lbd_LastBm_Chk": {"kind": "text", "value": "10/02/2026"},
        }, target_date="10/11/2026")
        assert saved == [True]
        browser.close()


def test_lbm_native_date_in_frame():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content('<iframe srcdoc=\'<cmwf-date id="lbd_LastBm_Chk"><input type="date"></cmwf-date>\'></iframe>')
        frame = page.frames[1]
        frame.wait_for_selector("input")
        assert copier._set_lbm_visit_date(page, copier.parse_date_safe("10/11/2026")) == 1
        assert frame.locator("input").input_value() == "2026-10-11"
        browser.close()


def test_missing_or_invalid_lbm_stops_before_save(monkeypatch):
    monkeypatch.setattr(copier, "wait_for_form_inputs", lambda *args, **kwargs: 200)
    monkeypatch.setattr(copier, "wait_for_page_extraction_ready", lambda *args, **kwargs: {"ready": True})
    monkeypatch.setattr(copier, "_set_billing_code", lambda *args, **kwargs: 0)
    monkeypatch.setattr(copier, "go_to_next_page", lambda *args: False)
    save = Mock()
    monkeypatch.setattr(copier, "_save_target_note", save)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content('<input name="unrelated">')
        with pytest.raises(RuntimeError, match="visit date is invalid"):
            copier.inject_all_pages_target(page, {}, target_date="02/30/2026")
        with pytest.raises(RuntimeError, match="LBM control was not found"):
            copier.inject_all_pages_target(page, {}, target_date="10/11/2026")
        page.set_content('''<input name="lbd_LastBm_Chk" onchange="this.value = ''">''')
        with pytest.raises(TimeoutError):
            copier.inject_all_pages_target(page, {}, target_date="10/11/2026")
        save.assert_not_called()
        browser.close()
