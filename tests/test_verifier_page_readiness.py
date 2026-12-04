from unittest.mock import Mock

import pytest

from verifier import verify_oasis as verifier


@pytest.mark.parametrize("visible,loading,ready", [
    (True, False, True), (False, False, False), (True, True, False),
])
def test_stable_blank_summary_waits_full_timeout(monkeypatch, visible, loading, ready):
    state = {
        "control_count": 304, "visible_control_count": 236,
        "pager_found": True, "pager_active": True, "pager_loading": loading,
        "summary_present": True, "summary_visible": visible, "summary_length": 0,
        "signature": "stable blank",
    }
    page = Mock()
    page.evaluate.return_value = state
    monkeypatch.setattr(verifier.time, "time", Mock(side_effect=[0, 0, 0.5, 1, 1.5, 2]))
    result = verifier.wait_for_page_extraction_ready(page, 6, timeout_sec=2)
    assert result["ready"] is ready
    assert page.evaluate.call_count == 4


def test_delayed_summary_is_captured_before_returning(monkeypatch):
    base = {
        "control_count": 304, "visible_control_count": 236,
        "pager_found": True, "pager_active": True, "pager_loading": False,
        "summary_present": True, "summary_visible": True,
    }
    blank = {**base, "summary_length": 0, "signature": "blank"}
    loaded = {**base, "summary_length": 100, "signature": "loaded"}
    page = Mock()
    page.evaluate.side_effect = [blank, blank, blank, loaded, loaded, loaded]
    monkeypatch.setattr(verifier.time, "time", Mock(side_effect=[0, 0, 0.5, 1, 1.5, 2, 2.5]))
    result = verifier.wait_for_page_extraction_ready(page, 6, timeout_sec=3)
    assert result["ready"]
    assert result["summary_length"] == 100
    assert page.evaluate.call_count == 6
