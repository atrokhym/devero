"""OASIS finishes copying by setting LBM to the target visit date before Save."""

from unittest.mock import Mock

import pytest
from playwright.sync_api import TimeoutError, sync_playwright

import devero_copier_oasis as copier
import writer.fix_visit_note as writer


def prepare_copy(monkeypatch):
    monkeypatch.setattr(copier, "wait_for_form_inputs", lambda *args, **kwargs: 200)
    monkeypatch.setattr(copier, "sync_oasis_diagnoses", lambda *args: None)
    monkeypatch.setattr(copier, "inject_composite_linked_forms", lambda *args, **kwargs: None)
    monkeypatch.setattr(copier, "_reopen_saved_target", lambda page, context: page)
    monkeypatch.setattr(copier, "_verify_persisted_linked_sections", lambda *args: None)


@pytest.mark.parametrize("lbm_page", [1, 2, 3])
@pytest.mark.parametrize("current", ["", "10/01/2026"])
def test_final_lbm_uses_visit_date_on_any_page(monkeypatch, lbm_page, current):
    prepare_copy(monkeypatch)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        navigated = []

        def load_page(number):
            content = '<input name="unrelated" value="Preserved"><input name="blank">'
            if number == lbm_page:
                content += (
                    f'<input name="lbd_LastBm_Chk" value="{current}" '
                    'onchange="window.accepted = this.value">'
                )
            page.set_content(content)

        def next_page(target, number):
            if number == 3:
                return False
            load_page(number + 1)
            return True

        def navigate(target, number):
            navigated.append(number)
            load_page(number)

        def linked_forms(target, fields, linked_state):
            if linked_state["current_page_num"] == lbm_page:
                target.locator('[name="lbd_LastBm_Chk"]').fill("10/02/2026")

        def save(target, number):
            assert number == lbm_page
            assert target.locator('[name="lbd_LastBm_Chk"]').input_value() == "10/11/2026"
            assert target.evaluate("window.accepted") == "10/11/2026"
            assert target.locator('[name="unrelated"]').input_value() == "Preserved"

        save_mock = Mock(side_effect=save)
        monkeypatch.setattr(copier, "go_to_next_page", next_page)
        monkeypatch.setattr(copier, "inject_composite_linked_forms", linked_forms)
        monkeypatch.setattr(writer, "_navigate_to_page", navigate)
        monkeypatch.setattr(copier, "_click_target_save", save_mock)
        load_page(1)
        copier.inject_all_pages_target(page, {
            "blank": {"kind": "text", "value": "Copied"},
            "unrelated": {"kind": "text", "value": "Source"},
            "lbd_LastBm_Chk": {"kind": "text", "value": "10/02/2026"},
        }, save_context={"note_date": "10/11/2026"})
        save_mock.assert_called_once()
        assert navigated == ([lbm_page] if lbm_page != 3 else [])
        browser.close()


def test_invalid_missing_or_rejected_lbm_blocks_save(monkeypatch):
    prepare_copy(monkeypatch)
    monkeypatch.setattr(copier, "go_to_next_page", lambda *args: False)
    save = Mock()
    monkeypatch.setattr(copier, "_click_target_save", save)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content('<input name="unrelated">')
        fields = {"unrelated": {"kind": "text", "value": "Source"}}
        for date in ("", "02/30/2026"):
            with pytest.raises(RuntimeError, match="visit date is invalid"):
                copier.inject_all_pages_target(page, fields, save_context={"note_date": date})
            assert page.locator("input").input_value() == ""
        with pytest.raises(RuntimeError, match="LBM control was not found"):
            copier.inject_all_pages_target(page, fields, save_context={"note_date": "10/11/2026"})
        page.set_content('<input name="unrelated"><input name="lbd_LastBm_Chk" onchange="this.value = \'\'">')
        with pytest.raises(TimeoutError):
            copier.inject_all_pages_target(page, fields, save_context={"note_date": "10/11/2026"})
        save.assert_not_called()
        browser.close()


@pytest.mark.parametrize("doc_type", ["OASIS-E2 Discharge", "OASIS-E2 Transfer", "OASIS-E2 Death"])
def test_discharge_transfer_death_save_without_lbm_control(monkeypatch, doc_type):
    prepare_copy(monkeypatch)
    monkeypatch.setattr(copier, "go_to_next_page", lambda *args: False)
    save = Mock()
    monkeypatch.setattr(copier, "_click_target_save", save)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content('<input name="unrelated">')
        fields = {"unrelated": {"kind": "text", "value": "Source"}}
        copier.inject_all_pages_target(
            page,
            fields,
            save_context={"note_date": "11/16/2026", "doc_type": doc_type},
        )
        save.assert_called_once_with(page, 1)
        browser.close()
