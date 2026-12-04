"""Copy distinct printed visit times and fill requested pedal-pulse defaults."""

import pytest
from playwright.sync_api import sync_playwright

import devero_copier_note as copier


def test_printed_visit_times_have_separate_keys_and_round_trip():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        source = browser.new_page()
        source.set_content("""
            <span><div><label>Time In:</label></div>
              <div class="timeDropdown"><span class="print-text">9:15 AM</span></div></span>
            <span><div><label>Time Out:</label></div>
              <div class="timeDropdown"><span class="print-text">10:00 AM</span></div></span>
            <span><label>Time In:</label><div class="timeDropdown"><input ng-model="outputModel.label"></div></span>
        """)
        fields = source.evaluate(copier.JS_EXTRACT_FIELDS)
        assert fields["TimeIn"]["value"] == "9:15 AM"
        assert fields["TimeOut"]["value"] == "10:00 AM"
        assert "outputModel.label" not in fields
        target = browser.new_page()
        target.set_content('<input name="TimeIn" type="time"><input name="TimeOut" type="time">')
        target.evaluate(copier.JS_INJECT_FIELDS, fields)
        assert target.locator('[name="TimeIn"]').input_value() == "09:15"
        assert target.locator('[name="TimeOut"]').input_value() == "10:00"
        browser.close()


@pytest.mark.parametrize("right", ["", "++"])
@pytest.mark.parametrize("layout", ["wrapped_hidden", "label_overlay", "plain"])
def test_pedal_pulses_use_native_checkmark_and_preserve_populated_values(right, layout):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content("""
            <cmwf-checkbox id="crd_PedalPulse_Chk"><label>Pedal pulses:
              <input hidden type="checkbox" name="crd_PedalPulse_Chk"
                onchange="window.pedalAccepted = this.checked">
            </label></cmwf-checkbox>
            <input name="crd_PulsesR_Txt">
            <input name="crd_PulsesL_Txt" onchange="window.leftAccepted = this.value">
        """)
        if layout != "wrapped_hidden":
            page.locator('cmwf-checkbox').evaluate("""(el, layout) => {
                el.innerHTML = `<input type="checkbox" id="crd_PedalPulse_Chk_key"
                    name="crd_PedalPulse_Chk" onchange="window.pedalAccepted = this.checked">`
                    + (layout === 'label_overlay' ? `<label class="checkbox_label color"
                        for="crd_PedalPulse_Chk_key">Pedal pulses:</label>` : '');
                if (layout === 'label_overlay') {
                    el.style.cssText = 'display:block;position:relative;width:140px;height:30px';
                    el.querySelector('input').style.cssText = 'position:absolute;left:0;top:0';
                    el.querySelector('label').style.cssText = 'position:absolute;inset:0;z-index:1';
                }
            }""", layout)
        if layout == "label_overlay":
            checkbox = page.locator('[name="crd_PedalPulse_Chk"]')
            assert checkbox.is_visible()
            assert checkbox.evaluate("""el => {
                const box = el.getBoundingClientRect();
                return document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2).tagName;
            }""") == "LABEL"
        page.locator('[name="crd_PulsesR_Txt"]').fill(right)
        assert copier._fill_pedal_pulses(page) == (2 if right else 3)
        assert page.locator('[name="crd_PedalPulse_Chk"]').is_checked()
        assert page.evaluate('window.pedalAccepted') is True
        assert page.locator('[name="crd_PulsesR_Txt"]').input_value() == (right or "+")
        assert page.locator('[name="crd_PulsesL_Txt"]').input_value() == "+"
        assert page.evaluate('window.leftAccepted') == "+"
        page.evaluate(copier.JS_INJECT_FIELDS, {
            "crd_PulsesL_Txt": {"kind": "text", "value": "-"},
            "crd_PedalPulse_Chk": {"kind": "checkbox", "checked": False, "value": "on"},
        })
        assert page.locator('[name="crd_PulsesL_Txt"]').input_value() == "+"
        assert copier._fill_pedal_pulses(page) == 0
        browser.close()


TIME_WIDGETS = """
<script>
window.committed = {};
function choose(anchor, name, event) {
    if (!event.isTrusted) throw Error('Trusted interaction required');
    const picker = anchor.closest('[time-picker]');
    picker.querySelector('input').value = anchor.innerText;
    picker.querySelector('ul').hidden = true;
    window.committed[name] = anchor.innerText;
}
function acceptInput(input, name, event) {
    if (!event.isTrusted) throw Error('Trusted input required');
    if (event.relatedTarget?.tagName === 'A') return;
    window.committed[name] = input.value;
    input.nextElementSibling.hidden = true;
}
</script>
""" + "".join(f"""
<span><label>Time {'In' if name == 'TimeIn' else 'Out'}:</label><div class="timeDropdown">
  <div time-picker output-model="dynamicFormController.timeObj['{name}']">
    <input ng-model="outputModel.label" onfocus="this.nextElementSibling.hidden=false"
      oninput="acceptInput(this, '{name}', event)"
      onblur="acceptInput(this, '{name}', event)">
    <ul hidden>
      <li class="list-of-options"><a href="#" onclick="choose(this, '{name}', event);return false">9:15 AM</a></li>
      <li class="list-of-options"><a href="#" onclick="choose(this, '{name}', event);return false">10:00 AM</a></li>
      <li class="list-of-options"><a href="#" onclick="choose(this, '{name}', event);return false">12:00 AM</a></li>
      <li class="list-of-options"><a href="#" onclick="choose(this, '{name}', event);return false">12:00 PM</a></li>
    </ul>
  </div>
</div></span>
""" for name in ("TimeIn", "TimeOut"))


@pytest.mark.parametrize("source_in,source_out,expected_in,expected_out", [
    ("09:15 AM", "10:00 AM", "9:15 AM", "10:00 AM"),
    ("09:17", "10:03", "9:17 AM", "10:03 AM"),
    ("00:00", "12:00", "12:00 AM", "12:00 PM"),
])
def test_visit_time_selection_commits_distinct_values(source_in, source_out, expected_in, expected_out):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(TIME_WIDGETS)
        fields = {"TimeIn": {"kind": "text", "value": source_in},
                  "TimeOut": {"kind": "text", "value": source_out},
                  "outputModel.label": {"kind": "text", "value": "wrong shared value"}}
        assert copier._copy_visit_times(page, fields) == 2
        page.evaluate(copier.JS_INJECT_FIELDS, fields)
        assert page.evaluate('window.committed') == {"TimeIn": expected_in, "TimeOut": expected_out}
        assert copier._copy_visit_times(page, fields) == 0  # Preserve existing target times.
        browser.close()


def test_missing_pedal_controls_and_invalid_source_time_stop_before_save():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(TIME_WIDGETS)
        with pytest.raises(RuntimeError, match="invalid format"):
            copier._copy_visit_times(page, {"TimeIn": {"value": "25:00"}})
        with pytest.raises(RuntimeError, match="Pedal-pulse controls were not found"):
            copier._fill_pedal_pulses(page)
        page.set_content('<input name="unrelated">')
        with pytest.raises(RuntimeError, match="Target TimeIn control was not found"):
            copier._copy_visit_times(page, {"TimeIn": {"value": "9:15 AM"}})
        browser.close()


BILLING_CODE_SELECT = """
<script>
window.billingChanges = [];
function onBillingChange(select) {
    window.billingChanges.push(select.value);
}
</script>
<label for="BillingCode">Billing Code:</label>
<select id="BillingCode" name="BillingCode" onchange="onBillingChange(this)">
  <option value="">(Select a Code)</option>
  <option value="LPNC">LPNC - LPN Courtesy Visit Non-Billable</option>
  <option value="MASSSNVT">MASSSNVT - Mass RN After 30 Days</option>
  <option value="SNVT-AARP">SNVT-AARP - SN Visit AARP</option>
  <option value="SNVT">SNVT - SN Visit</option>
  <option value="T1502">T1502 - Admin Meds</option>
</select>
"""


@pytest.mark.parametrize("initial_value,expected_updated", [
    ("", 1),
    ("LPNC", 1),
    ("SNVT-AARP", 1),
    ("SNVT", 0),
])
def test_billing_code_always_selects_snvt_sn_visit(initial_value, expected_updated):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(BILLING_CODE_SELECT)
        if initial_value:
            page.locator("#BillingCode").select_option(value=initial_value)
            page.evaluate("window.billingChanges = []")
        assert copier._set_billing_code(page) == expected_updated
        assert page.locator("#BillingCode").input_value() == "SNVT"
        if expected_updated:
            assert page.evaluate("window.billingChanges") == ["SNVT"]
        else:
            assert page.evaluate("window.billingChanges") == []
        # Generic injection must never overwrite BillingCode.
        page.evaluate(copier.JS_INJECT_FIELDS, {
            "BillingCode": {"kind": "select", "value": "LPNC"},
        })
        assert page.locator("#BillingCode").input_value() == "SNVT"
        browser.close()


def test_billing_code_handles_angular_prefixed_values_and_iframe():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content("""
            <iframe srcdoc='
                <select id="BillingCode" name="BillingCode">
                    <option value="">(Select a Code)</option>
                    <option value="string:LPNC" selected>LPNC - LPN Courtesy Visit Non-Billable</option>
                    <option value="string:SNVT-AARP">SNVT-AARP - SN Visit AARP</option>
                    <option value="string:SNVT">SNVT - SN Visit</option>
                </select>
            '></iframe>
        """)
        frame = page.frames[1]
        frame.wait_for_selector("#BillingCode")
        assert copier._set_billing_code(page) == 1
        assert frame.locator("#BillingCode").input_value() == "string:SNVT"
        browser.close()


def test_billing_code_errors_stop_before_save():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content('<input name="unrelated">')
        with pytest.raises(RuntimeError, match="Target BillingCode dropdown was not found"):
            copier._set_billing_code(page)

        page.set_content("""
            <select id="BillingCode" name="BillingCode">
              <option value="">(Select a Code)</option>
              <option value="SNVT-AARP">SNVT-AARP - SN Visit AARP</option>
            </select>
        """)
        with pytest.raises(RuntimeError, match="Billing Code option 'SNVT - SN Visit' was not found"):
            copier._set_billing_code(page)

        page.set_content("""
            <select id="BillingCode" name="BillingCode" onchange="this.value = ''">
              <option value="">(Select a Code)</option>
              <option value="SNVT">SNVT - SN Visit</option>
            </select>
        """)
        with pytest.raises(RuntimeError, match="Devero did not accept Billing Code"):
            copier._set_billing_code(page)
        browser.close()


def test_extract_visit_times_handles_shared_parent_and_readonly_header_text():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        # Shared parent with both Time In and Time Out sibling dropdowns
        page.set_content("""
            <div>
              <label>Time In:</label><div class="timeDropdown"><span class="print-text">5:15 PM</span></div>
              <label>Time Out:</label><div class="timeDropdown"><span class="print-text">5:45 PM</span></div>
            </div>
        """)
        fields = page.evaluate(copier.JS_EXTRACT_FIELDS)
        assert fields["TimeIn"]["value"] == "5:15 PM"
        assert fields["TimeOut"]["value"] == "5:45 PM"

        # Completed read-only note rendered as plain header text without .timeDropdown
        page.set_content("""
            <div>Caregiver: Nurse (RN) Billing Code: SNVT-SN Visit</div>
            <div>Time In: 4:00 PM Time Out: 4:30 PM</div>
        """)
        fields = page.evaluate(copier.JS_EXTRACT_FIELDS)
        assert fields["TimeIn"]["value"] == "4:00 PM"
        assert fields["TimeOut"]["value"] == "4:30 PM"

        # Blank Time In followed by Time Out on the next line must NOT steal Time Out
        page.set_content("""
            <div>Time In: </div>
            <div>Time Out: 4:30 PM</div>
        """)
        fields = page.evaluate(copier.JS_EXTRACT_FIELDS)
        assert "TimeIn" not in fields
        assert fields["TimeOut"]["value"] == "4:30 PM"
        browser.close()


def test_visit_times_lazy_ng_if_options_and_preserve_existing_time_in():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content("""
            <script>
            window.committed = {};
            function openLazy(input, name) {
                const picker = input.closest('.timeDropdown');
                if (picker.querySelector('ul')) return;
                const ul = document.createElement('ul');
                ul.innerHTML = ['4:00 PM', '4:30 PM'].map(t =>
                    `<li class="list-of-options"><a href="#" onclick="pickLazy(this, '${name}', event);return false">${t}</a></li>`
                ).join('');
                picker.appendChild(ul);
            }
            function pickLazy(anchor, name, event) {
                if (!event.isTrusted) throw Error('Trusted click required');
                const picker = anchor.closest('.timeDropdown');
                picker.querySelector('input').value = anchor.innerText;
                picker.querySelector('ul').remove();
                window.committed[name] = anchor.innerText;
            }
            </script>
            <div>
              <label>Time In:</label>
              <div class="timeDropdown">
                <input ng-model="outputModel.label" value="2:28 PM" onclick="openLazy(this, 'TimeIn')">
              </div>
              <label>Time Out:</label>
              <div class="timeDropdown">
                <input ng-model="outputModel.label" value="" onclick="openLazy(this, 'TimeOut')">
              </div>
              <div class="timeDropdown" style="display:none">
                <input ng-model="outputModel.label" value="">
              </div>
            </div>
        """)
        fields = {
            "TimeIn": {"kind": "text", "value": "4:00 PM"},
            "TimeOut": {"kind": "text", "value": "4:30 PM"},
        }
        # Existing Time In ('2:28 PM') is preserved; blank Time Out gets '4:30 PM' via lazy option click.
        assert copier._copy_visit_times(page, fields) == 1
        assert page.evaluate("window.committed") == {"TimeOut": "4:30 PM"}
        assert page.locator(".timeDropdown input").nth(0).input_value() == "2:28 PM"
        assert page.locator(".timeDropdown input").nth(1).input_value() == "4:30 PM"
        browser.close()


def test_inject_all_pages_sets_billing_code_and_copies_times_before_save(monkeypatch):
    monkeypatch.setattr(copier, "wait_for_form_inputs", lambda *args, **kwargs: 200)
    monkeypatch.setattr(copier, "wait_for_page_extraction_ready", lambda *args, **kwargs: {"ready": True})
    monkeypatch.setattr(copier, "_fill_pedal_pulses", lambda *args: 0)
    monkeypatch.setattr(copier, "inject_composite_linked_forms", lambda *args, **kwargs: {})

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page_html = BILLING_CODE_SELECT + TIME_WIDGETS + '<input name="note_field">'
        page.set_content(page_html)
        page.locator("#BillingCode").select_option(value="LPNC")

        def next_page(target, page_num):
            if page_num == 1:
                # Verify Page 1 had BillingCode set to SNVT and both times filled before navigating.
                assert target.locator("#BillingCode").input_value() == "SNVT"
                assert target.evaluate("window.committed") == {"TimeIn": "9:15 AM", "TimeOut": "10:00 AM"}
                # Simulate Page 2 reloading header with BillingCode reset to blank.
                target.set_content(BILLING_CODE_SELECT + '<input name="p2_field">')
                return True
            return False

        monkeypatch.setattr(copier, "go_to_next_page", next_page)
        saved = []

        def save(target):
            assert target.locator("#BillingCode").input_value() == "SNVT"
            saved.append(True)

        monkeypatch.setattr(copier, "_save_target_note", save)
        copier.inject_all_pages_target(page, {
            "TimeIn": {"kind": "text", "value": "9:15 AM"},
            "TimeOut": {"kind": "text", "value": "10:00 AM"},
            "note_field": {"kind": "text", "value": "Copied"},
        })
        assert saved == [True]
        browser.close()
