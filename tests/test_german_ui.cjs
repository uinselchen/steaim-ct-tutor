// Browser regression: run with Playwright installed, or set TUTOR_PLAYWRIGHT_PATH.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(process.env.TUTOR_PLAYWRIGHT_PATH || 'playwright');
const root = path.resolve(__dirname, '..', 'app', 'frontend');
const meta = {filename: 'beispiel.docx', country: 'Austria', subjects: ['Physics'], gradeFrom: '4', gradeTo: '4', ageFrom: '9', ageTo: '10'};
const categoryIds = ['time_scope', 'goals_competencies', 'adaptability', 'detail_level', 'target_group', 'curriculum_alignment'];
const analysis = {
  lesson_plan_summary: {short_summary: 'Die Lernenden untersuchen Licht und Farben.', detected_subjects: ['Physics'], detected_grade_range: {from: 4, to: 4}, detected_age_range: {from: 9, to: 10}, match_score: 7, confidence: {level: 'high', note: 'Die Aktivitäten passen zur Zielgruppe.'}, personal_data_detected: false, is_lesson_plan: true},
  analysis_focus: Object.fromEntries(categoryIds.map((id, index) => [id, {status: ['tight', 'clear', 'good', 'balanced', 'mostly fitting', 'plausible'][index], match_score: 7, confidence: 'high', note: 'Begründung anhand der geplanten Aktivitäten.', suggestion: 'Beobachtungen gemeinsam besprechen.'}])),
  categories: categoryIds.map(id => ({id, title: 'Fachlicher Schwerpunkt', description: 'Hinweise zu den geplanten Aktivitäten.', items: [{id: id + '-1', title: 'Beobachtungen besprechen', short_explanation: 'Die Lernenden vergleichen ihre Ergebnisse.', why_it_matters: 'Der Vergleich macht Unterschiede sichtbar.', match_score: 7, confidence: 'high', citation: {label: 'Textausschnitt', cited_text: 'Goals'}}]})),
  computational_thinking: [{practice: 'Decomposition', status: 'Present', activity: 'Aktivität 1', evidence: 'Die Lernenden zerlegen die Aufgabe.'}],
  patterns_across_lesson: []
};
const draft = {title: 'Licht und Farben', summary: 'Die Lernenden untersuchen Licht und Farben.', meta: {subjects: ['Physics'], country: 'Austria', gradeRange: '4', ageRange: '9 bis 10'}, goals: ['Farben vergleichen'], skills: ['Beobachten'], steps: [{title: 'Introduction', duration: '10 min', description: 'Introduce the topic and activate prior knowledge.', status: 'No major changes'}], materials: ['Papier'], assessment: ['Beobachtungen vergleichen'], reflection: 'Was haben wir gelernt?', changes: []};
const status = {mistral: {configured: true, model: 'test-model', apiUrl: 'https://example.test/v1', apiKeyFile: 'app/server/mistral_api_key.txt'}, runtime: {ready: true, python: '3.12', requiredFolders: true, exportDependencies: true}, paths: {curriculaRoot: 'app/data/curricula', outputRoot: 'app/data/outputs'}, prompts: [{relativePath: 'analysis_system_prompt.txt', exists: true}]};

(async () => {
  const options = {headless: true};
  if (process.env.TUTOR_BROWSER_EXE) options.executablePath = process.env.TUTOR_BROWSER_EXE;
  const browser = await chromium.launch(options);
  try {
    const context = await browser.newContext();
    let setupMissing = false;
    let allowHello;
    const helloGate = new Promise(resolve => { allowHello = resolve; });
    await context.route('**/*', async route => {
      const url = new URL(route.request().url());
      if (url.hostname !== 'tutor.test') return route.abort();
      if (url.pathname === '/mistral-test') {
        await helloGate;
        return route.fulfill({json: {hello: 'hello'}});
      }
      if (url.pathname === '/analyze') return route.fulfill({status: 500, json: {error: 'Analysis failed'}});
      if (url.pathname === '/analysis-discuss') return route.fulfill({json: {assistant_message: 'Danke für den Hinweis.', adaptation_proposal: 'Die Beobachtungen gemeinsam vergleichen.', decision: 'Change'}});
      const startupStatus = setupMissing ? {...status, mistral: {...status.mistral, configured: false}} : status;
      const api = {'/config': {countries: ['Austria', 'Slovakia', 'Spain', 'Czech Republic', 'Portugal'], subjects: ['Physics', 'Arts']}, '/settings-status': startupStatus, '/settings': {status}};
      if (api[url.pathname]) return route.fulfill({json: api[url.pathname]});
      if (url.pathname.startsWith('/export')) return route.fulfill({body: 'test document', contentType: 'application/octet-stream'});
      const target = path.resolve(root, '.' + url.pathname);
      if (!target.startsWith(root + path.sep) || !fs.existsSync(target) || !fs.statSync(target).isFile()) return route.fulfill({json: {}});
      const contentType = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.jpg': 'image/jpeg'}[path.extname(target)] || 'application/octet-stream';
      return route.fulfill({body: fs.readFileSync(target), contentType});
    });
    await context.addInitScript(({meta, analysis, draft}) => {
      localStorage.setItem('preferredLanguage', 'German');
      localStorage.setItem('preferredLanguageCountry', 'Austria');
      localStorage.setItem('step2Analysis', JSON.stringify(analysis));
      localStorage.setItem('step2UploadMeta', JSON.stringify(meta));
      localStorage.setItem('step3Draft', JSON.stringify(draft));
      sessionStorage.setItem('tutorSessionInitialized', '1');
    }, {meta, analysis, draft});
    const errors = [];
    for (const filename of ['start.html', 'lesson-info.html', 'first-analysis-and-suggestions.html', 'refining-and-improving.html', 'download-result.html', 'settings.html', 'info.html', 'project-info.html']) {
      setupMissing = filename === 'start.html';
      const page = await context.newPage();
      page.on('pageerror', error => errors.push(filename + ': ' + error.message));
      await page.goto('http://tutor.test/' + filename);
      if (filename === 'start.html') {
        assert.equal(await page.getAttribute('html', 'lang'), 'en');
        await page.selectOption('#languageCountrySelect', 'Austria', {force: true});
      }
      await page.waitForLoadState('networkidle');
      assert.equal(await page.getAttribute('html', 'lang'), 'de', filename);
      const visibleText = await page.evaluate(() => {
        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        const result = [];
        let node;
        while ((node = walker.nextNode())) {
          if (node.parentElement.closest('script,style,code,pre') || !node.parentElement.getClientRects().length) continue;
          const text = node.nodeValue.trim().replace(/\s+/g, ' ');
          if (text) result.push(text);
        }
        return [...new Set(result)];
      });
      if (process.argv.includes('--audit')) console.log(filename + '\n' + visibleText.join('\n'));
      const englishLeftovers = visibleText.filter(text => /\b(?:the|your|please|detected|checking|changes|strengths|upload|uploaded|click|identified|high|medium|low|Austria|Physics|Match|Goals|Skills|Steps|Materials|Assessment|Reflection)\b/.test(text));
      assert.deepEqual(englishLeftovers, [], filename + ': untranslated UI text');
      if (filename === 'start.html') {
        assert.equal(await page.textContent('#apiKeyModalTitle'), 'Einrichtung erforderlich');
        assert.match(await page.textContent('#apiKeyModalMessage'), /Auf diesem Computer fehlt/);
        await page.selectOption('#languageCountrySelect', 'Spain', {force: true});
        assert.equal(await page.textContent('#startButton .button-text'), 'Lo entiendo y quiero continuar');
        await page.selectOption('#languageCountrySelect', 'Austria', {force: true});
        assert.equal(await page.textContent('#startButton .button-text'), 'Ich verstehe und möchte fortfahren');
      }
      if (filename === 'lesson-info.html') {
        assert.equal(await page.textContent('#continueButton'), 'Weiter');
        await page.click('#continueButton');
        assert.equal(await page.textContent('#subjectsError'), 'Bitte wähle mindestens ein Fach aus.');
        assert.equal(await page.textContent('#fileError'), 'Bitte lade deine Unterrichtsvorbereitung hoch.');
        await page.selectOption('#country', 'Austria');
        await page.check('input[name="subjects"][value="Physics"]');
        await page.fill('#gradeFrom', '4');
        await page.setInputFiles('#lessonPlanUpload', {name: 'beispiel.txt', mimeType: 'text/plain', buffer: Buffer.from('Die Lernenden untersuchen Farben.')});
        await page.click('#continueButton');
        await page.waitForFunction(() => document.getElementById('continueButton').getAttribute('aria-busy') === 'true');
        assert.match(await page.textContent('#continueButton'), /Wird analysiert/);
        assert.equal(await page.textContent('#analysisHello .analysis-status-text'), 'Verbindung wird geprüft');
        allowHello();
        await page.waitForFunction(() => document.getElementById('fileError').textContent.includes('Analyse fehlgeschlagen'));
      }
      if (filename === 'first-analysis-and-suggestions.html') {
        for (const note of ['Personal data detected: Schüler:innen.', 'Es wurden keine personenbezogenen Daten gefunden.']) {
          const opened = await page.evaluate(note => {
            privacyWarningMessage = getPrivacyWarningText({personal_data_detected: true, personal_data_note: note}, {});
            privacyWarningActive = Boolean(privacyWarningMessage);
            return openPendingAnalysisWarning();
          }, note);
          assert.equal(opened, false);
          assert.equal(await page.locator('#privacyModalBackdrop').getAttribute('aria-hidden'), 'true');
        }
        assert.match(await page.textContent('.ct-practice-name'), /Zerlegung/);
        assert.equal(await page.locator('#continueButton .button-arrow').count(), 1);
        const labels = await page.locator('#analysisFocusGrid .summary-chip-label').allTextContents();
        assert.match(labels[0], /^Zeitumfang/);
        assert.match(labels[1], /^Ziele/);
        assert.match(labels[2], /^Anpassungsfähigkeit/);
        await page.locator('.citation-button').first().click();
        await page.evaluate(() => window.dispatchEvent(new Event('languagechange')));
        assert.match(await page.textContent('#citationModalBody'), /Zitierter Text:\nGoals/);
        await page.click('#closeCitationModal');
        await page.evaluate(() => {
          privacyWarningActive = false;
          documentTypeWarningActive = true;
          documentTypeWarningMessage = 'Das Dokument ist eine technische Anleitung.';
          openPendingAnalysisWarning();
        });
        assert.equal(await page.textContent('#documentTypeModalTitle'), 'Keine Unterrichtsvorbereitung');
        assert.match(await page.textContent('#documentTypeModalNote'), /ergänzendes Material/);
        await page.click('#confirmDocumentType');
        await page.evaluate(() => {
          privacyWarningActive = true;
          privacyWarningMessage = 'Im Dokument steht ein identifizierbarer Name.';
          openPendingAnalysisWarning();
        });
        assert.match(await page.textContent('.privacy-modal-note'), /echte personenbezogene Daten/);
        await page.click('#confirmPrivacyExamples');
        await page.locator('.point-discussion-input').first().fill('Goals');
        await page.locator('.point-discussion-send').first().click();
        await page.waitForFunction(() => document.querySelector('.point-discussion-messages').textContent.includes('Anpassungsvorschlag:'));
        assert.equal(await page.locator('.point-discussion-message.teacher').first().textContent(), 'Du: Goals');
      }
      if (filename === 'refining-and-improving.html') {
        assert.equal(await page.textContent('#continueButton .button-text'), 'Weiter zum Download');
        await page.getByRole('button', {name: 'So lassen und fortfahren', exact: true}).click();
        const saved = await page.evaluate(() => ({draft: JSON.parse(localStorage.getItem('step3Draft')), conversation: JSON.parse(localStorage.getItem('step3Conversation'))}));
        assert.equal(saved.draft.steps[0].title, 'Introduction');
        assert.equal(saved.conversation.filter(message => message.role === 'teacher').at(-1).text, 'So lassen und fortfahren');
        await page.evaluate(() => {
          state.draft.changes.push({title: 'Introduction duration updated', kind: 'time adjustment', section: 'steps', beforeValue: {duration: '10 min'}, afterValue: {duration: '15 min'}});
          renderPreview();
        });
        assert.equal(await page.textContent('#changeSummary'), '1 Änderung vorgenommen');
        assert.equal(await page.textContent('#changeBreakdown'), '1 Zeitanpassung');
      }
      if (filename === 'download-result.html') {
        assert.equal(await page.locator('#strengthList .strength').count(), 1);
        assert.match(await page.textContent('#strengthList'), /Die Lernenden zerlegen die Aufgabe/);
        assert.match(await page.textContent('#strengthList'), /Aktivität: Aktivität 1/);
        assert.ok(!(await page.textContent('#strengthList')).includes('Strong real-world connection'));
        await page.click('#viewAllStrengthsButton');
        assert.match(await page.textContent('#historyModalBody'), /Die Lernenden zerlegen die Aufgabe/);
        await page.click('#closeHistoryModal');
        await page.evaluate(() => {
          localStorage.removeItem('step2Analysis');
          renderStrengths();
          renderStrengthsModal();
        });
        assert.match(await page.textContent('#strengthList'), /keine belegten Stärken/);
        assert.match(await page.textContent('#historyModalBody'), /keine belegten Stärken/);
        assert.equal(await page.locator('#viewAllStrengthsButton').isVisible(), false);
        assert.equal(await page.textContent('.download-section-block h4'), '1. Ziele');
        const [download] = await Promise.all([page.waitForEvent('download'), page.click('#downloadDocxButton')]);
        await download.cancel();
        assert.equal(await page.textContent('#downloadStatus'), 'DOCX wurde erfolgreich heruntergeladen.');
        await page.evaluate(() => {
          draft.changes.push({title: 'Introduction duration updated', kind: 'time adjustment', section: 'steps', beforeValue: {duration: '10 min'}, afterValue: {duration: '15 min'}});
          renderChangeList();
          renderHistoryModal();
        });
        assert.equal(await page.textContent('#changeCount'), '1 Änderung');
        assert.match(await page.textContent('.history-line'), /Einführung aktualisiert.*Unterrichtsvorbereitung > Schritte > Einführung - Dauer:/);
      }
      if (filename === 'settings.html') {
        await page.click('.settings-save-button');
        await page.waitForFunction(() => document.getElementById('settingsSaveStatus').textContent.includes('gespeichert'));
        assert.match(await page.textContent('#settingsSaveStatus'), /^Der API-Schlüssel ist jetzt lokal unter/);
      }
      if (filename === 'info.html' || filename === 'project-info.html') {
        assert.ok(!visibleText.some(text => text.startsWith('Gib das Land des Lehrplans')));
        assert.equal(await page.locator('a[href="start.html"] .button-arrow').count(), 1);
        if (filename === 'info.html') assert.match(await page.textContent('.privacy-note'), /mistral_api_key.txt gespeichert\./);
      }
      await page.close();
    }
    assert.deepEqual(errors, []);
    console.log('German UI passed on all eight screens.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
