"""Regression tests for linked/composite form handling in devero_copier_note.py."""

import os
from playwright.sync_api import sync_playwright

os.environ.setdefault("DEVERO_LOG_FILE", "/tmp/devero-note-linked-test.log")
import devero_copier_note as copier


def test_note_generic_injector_skips_linked_displays():
    html = """
    <cmwf-section>
      <cmwf-cop id="mental_status"><a class="cop-title">Mental Status</a><div class="cop-items"></div></cmwf-cop>
      <cmwf-text-display id="cp_interventions"></cmwf-text-display>
      <input name="ordinary_field">
    </cmwf-section>
    """
    fields = {
        "mental_status": {"kind": "text", "value": "Fake injected text"},
        "cp_interventions": {"kind": "text", "value": "Fake injected intervention"},
        "ordinary_field": {"kind": "text", "value": "Copied value"},
    }
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(html)
        stats = page.evaluate(copier.JS_INJECT_FIELDS, fields)
        result = page.evaluate("""() => ({
            mental: document.querySelector('#mental_status .cop-items').innerText,
            interventions: document.querySelector('#cp_interventions').innerText,
            ordinary: document.querySelector('input[name="ordinary_field"]').value,
        })""")
        browser.close()

    assert result == {"mental": "", "interventions": "", "ordinary": "Copied value"}
    assert stats["updated"] == 1


def test_note_copier_extracts_and_commits_slow_accordion_linked_forms():
    source_html = """
    <html><body>
      <cmwf-section>
        <cmwf-cop id="mental_status">
          <a class="cop-title" data-section="mental_status">Mental Status</a>
          <div class="cop-items"><div class="copElement">Anxious Start Effective Date: 04/09/2026</div></div>
        </cmwf-cop>
        <cmwf-cop id="medications">
          <a class="cop-title" data-section="medications">Update Medications</a>
          <div class="cop-items"><div class="copElement">Active
Aspirin (Example) 81 MG Tab(s) Oral 81 mg Daily Existing Start Effective Date: 04/09/2026</div></div>
        </cmwf-cop>
      </cmwf-section>
      <cmwf-section>
        <cmwf-integrated-action id="combinedInterventionsGoalsRequest"><span>Interventions/Goals</span></cmwf-integrated-action>
        <cmwf-text-display id="combinedInterventionsGoalsLabel">Vital Sign Parameters INTERVENTIONS:</cmwf-text-display>
        <cmwf-text-display id="combinedDescription">VITAL SIGN PARAMETERS Notify Physician if:
Pulse is greater than 100 or less than 50 Start Effective Date: 04/09/2026</cmwf-text-display>
      </cmwf-section>
    </body></html>
    """
    target_html = """
    <html><head><style>
      #formFramePopup { display:none; position:fixed; inset:0; background:white; }
      #formFramePopup.in { display:block; }
      .panel-body { display:none; }
      .panel-body.open { display:block; }
    </style></head><body>
      <cmwf-section>
        <cmwf-cop id="mental_status">
          <a href="#" class="cop-title" data-section="mental_status" onclick="event.preventDefault(); openSlow('mental_status')">Mental Status</a>
          <div class="cop-items"></div>
        </cmwf-cop>
        <cmwf-cop id="medications">
          <a href="#" class="cop-title" data-section="medications" onclick="event.preventDefault(); openSlow('medications')">Update Medications</a>
          <div class="cop-items"></div>
        </cmwf-cop>
      </cmwf-section>
      <cmwf-section>
        <cmwf-integrated-action id="combinedInterventionsGoalsRequest"><span>Interventions/Goals</span></cmwf-integrated-action>
        <div id="igOutput"></div>
      </cmwf-section>
      <div id="formFramePopup" class="popup-modal">
        <div id="modalBody"></div>
        <button data-automation-id="button-insert-to-form" onmousedown="commit()">Insert to form</button>
        <button onclick="closePopup()">Cancel</button>
      </div>
      <script>
        window.active = '';
        function closePopup() { document.getElementById('formFramePopup').classList.remove('in'); }
        function togglePanel(event, id, header) {
          if (!event || !event.isTrusted) return;
          document.querySelectorAll('#modalBody .panel-body').forEach(b => b.classList.remove('open'));
          document.querySelectorAll('#modalBody .accordion-toggle').forEach(a => a.setAttribute('aria-expanded', 'false'));
          document.getElementById(id).classList.add('open');
          header.setAttribute('aria-expanded', 'true');
        }
        function openSlow(sec) {
          window.active = sec;
          setTimeout(() => {
            if (sec === 'mental_status') {
              document.getElementById('modalBody').innerHTML = `
                <div class="panel">
                  <a class="accordion-toggle" aria-expanded="false" onclick="togglePanel(event, 'ms-body', this)">MENTAL STATUS</a>
                  <div id="ms-body" class="panel-body">
                    <div class="ui-grid">
                      <div class="ui-grid-render-container-left"><div class="ui-grid-row"><input type="checkbox" ng-model="row.isSelected"></div></div>
                      <div class="ui-grid-render-container-body"><div class="ui-grid-row"><input type="checkbox" ng-model="row.isSelected">Anxious 09/21/2026 Delete</div></div>
                    </div>
                  </div>
                </div>`;
            } else if (sec === 'medications') {
              document.getElementById('modalBody').innerHTML = `
                <div class="panel">
                  <a class="accordion-toggle" aria-expanded="true" onclick="togglePanel(event, 'med-body', this)">Active</a>
                  <div id="med-body" class="panel-body open">
                    <div class="ui-grid">
                      <div class="ui-grid-render-container-left"><div class="ui-grid-row"><input type="checkbox" ng-model="row.isSelected"></div></div>
                      <div class="ui-grid-render-container-body"><div class="ui-grid-row"><input type="checkbox" ng-model="row.isSelected">09/21/2026 Existing Aspirin (Example) 81 MG Tab(s) Oral 81 mg Daily Salicylates</div></div>
                    </div>
                  </div>
                </div>`;
            } else {
              document.getElementById('modalBody').innerHTML = `
                <div class="panel">
                  <a class="accordion-toggle" aria-expanded="false" onclick="togglePanel(event, 'ig-body', this)">Vital Sign Parameters</a>
                  <div id="ig-body" class="panel-body">
                    <div class="ui-grid">
                      <div class="ui-grid-render-container-body"><div class="ui-grid-row"><input type="checkbox" ng-model="row.isSelected">Pulse is greater than 100 or less than 50 09/21/2026 Delete</div></div>
                    </div>
                  </div>
                </div>`;
            }
            document.getElementById('formFramePopup').classList.add('in');
          }, 950);
        }
        document.getElementById('combinedInterventionsGoalsRequest').addEventListener('click', () => openSlow('interventions_goals'));
        function commit() {
          const picked = Array.from(document.querySelectorAll('#modalBody .ui-grid-render-container-body input:checked'))
            .map(cb => cb.closest('.ui-grid-row').innerText.trim());
          if (window.active === 'interventions_goals') {
            document.getElementById('igOutput').innerHTML =
              '<cmwf-text-display id="combinedDescription">' + picked.join('\\n') + '</cmwf-text-display>';
          } else {
            document.querySelector('#' + window.active + ' .cop-items').innerHTML =
              picked.map(t => '<div class="copElement">' + t + '</div>').join('');
          }
          closePopup();
        }
      </script>
    </body></html>
    """
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        source_page = browser.new_page()
        source_page.set_content(source_html)
        extracted = source_page.evaluate(copier.JS_EXTRACT_FIELDS)

        target_page = browser.new_page()
        target_page.set_content(target_html)
        copier.inject_composite_linked_forms(target_page, extracted)

        result = target_page.evaluate("""() => ({
            mental: document.querySelector('#mental_status .cop-items').innerText,
            meds: document.querySelector('#medications .cop-items').innerText,
            ig: document.querySelector('#combinedDescription')?.innerText || '',
        })""")
        browser.close()

    assert "Anxious" in result["mental"]
    assert "Aspirin (Example) 81 MG" in result["meds"]
    assert "Pulse is greater than 100" in result["ig"]
