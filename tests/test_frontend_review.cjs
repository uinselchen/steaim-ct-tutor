const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..', 'app', 'frontend');

// Download strengths must come from this lesson's evidence, never canned praise.
const downloadPage = fs.readFileSync(path.join(root, 'download-result.html'), 'utf8');
const strengthsStart = downloadPage.indexOf('    function getInitialStrengths()');
const strengthsEnd = downloadPage.indexOf('    function renderMeta()', strengthsStart);
let storedAnalysis = null;
const strengthsContext = {
  window: {localStorage: {getItem: () => storedAnalysis}},
  safeParse: (raw, fallback) => { try { return JSON.parse(raw) || fallback; } catch { return fallback; } }
};
vm.createContext(strengthsContext);
vm.runInContext(downloadPage.slice(strengthsStart, strengthsEnd), strengthsContext);
assert.equal(strengthsContext.getInitialStrengths().length, 0);
storedAnalysis = JSON.stringify({categories: [{title: 'Goals', items: [
  {title: 'Missing subject link', positive_note: 'Learners compare two designs.', evidence: 'Activity 2 compares designs.'},
  {title: 'High score alone', match_score: 9},
  {title: 'Unsupported praise', positive_note: 'Excellent lesson.'},
  {positive_note: 'Learners compare two designs.', evidence: 'Activity 2 compares designs.'}
]}], computational_thinking: [
  {practice: 'Decomposition', status: 'Present', activity: 'Activity 1', evidence: 'Learners split the design problem into constraints.'},
  {practice: 'Abstraction', status: 'Not identified', evidence: 'No evidence.'},
  {practice: 'Data / representation', status: 'Present'}
]});
const actualStrengths = strengthsContext.getInitialStrengths();
assert.equal(actualStrengths.length, 2);
assert.equal(actualStrengths[0].title, 'Goals');
assert.match(actualStrengths[0].text, /compare two designs/);
assert.equal(actualStrengths[0].evidence, 'Activity 2 compares designs.');
assert.equal(actualStrengths[1].activity, 'Activity 1');
storedAnalysis = '{broken';
assert.equal(strengthsContext.getInitialStrengths().length, 0);
storedAnalysis = JSON.stringify({categories: [null, {items: {}}], computational_thinking: [null]});
assert.equal(strengthsContext.getInitialStrengths().length, 0);

// Evaluate the real queue builder without starting the page or making API calls.
const refinement = fs.readFileSync(path.join(root, 'refining-and-improving.html'), 'utf8');
const start = refinement.indexOf('    function buildConversationNodes()');
const end = refinement.indexOf('    function getRepliesForCategory(', start);
assert.ok(start >= 0 && end > start);
const context = {
  uiText: text => text,
  isGenericPrivacyFalsePositive: () => false,
  getRepliesForCategory: () => [],
  analysis: {categories: []},
  selections: [
    {category_id: 'time_scope', title: 'Timing'},
    {category_id: 'patterns_across_lesson', item_id: 'p1', title: 'Compare outcomes', teacher_comment: 'Activity 1 and 2'},
    {category_id: 'computational_thinking', item_id: 'ct1', title: 'Abstraction'}
  ]
};
vm.createContext(context);
vm.runInContext(refinement.slice(start, end), context);
const nodes = context.buildConversationNodes();
assert.equal(nodes.length, 3);
assert.equal(nodes[1].teacherComment, 'Activity 1 and 2');
assert.equal(nodes[1].id, 'patterns_across_lesson:p1');
assert.equal(nodes[2].pointTitle, 'Abstraction');

// Document suitability and privacy are independent warnings, including for older analyses.
const analysisPage = fs.readFileSync(path.join(root, 'first-analysis-and-suggestions.html'), 'utf8');
const warningStart = analysisPage.indexOf('    function getPrivacyWarningText(');
const warningEnd = analysisPage.indexOf('    function collectSelectionsForNextStep(', warningStart);
const elements = {};
function modalElement(id) {
  if (!elements[id]) elements[id] = {
    textContent: '',
    classList: {add() {}, remove() {}},
    setAttribute(name, value) { this[name] = value; }
  };
  return elements[id];
}
const warnings = {uiText: text => text, document: {getElementById: modalElement}};
vm.createContext(warnings);
vm.runInContext(analysisPage.slice(warningStart, warningEnd), warnings);
const printerGuide = {
  notes_for_teacher: 'No personal data detected. This document is a procedural guide for 3D printer operation and safety, not a Physics lesson plan.'
};
assert.equal(warnings.getPrivacyWarningText(printerGuide, {}), '');
assert.match(warnings.getDocumentTypeWarningText(printerGuide), /procedural guide/);
assert.equal(warnings.getPrivacyWarningText({notes_for_teacher: 'No personal data or email addresses were detected.'}, {}), '');
assert.equal(warnings.getPrivacyWarningText({notes_for_teacher: 'Personal data (e.g., student names in worksheets) should be removed.'}, {}), '');
assert.equal(warnings.getDocumentTypeWarningText({is_lesson_plan: true, short_summary: 'A Chemistry lesson plan, not a Physics lesson plan.'}), '');
assert.equal(warnings.getDocumentTypeWarningText({is_lesson_plan: null, document_type_note: 'Uncertain whether this is or is not a lesson plan.'}), '');
assert.equal(warnings.getDocumentTypeWarningText({short_summary: 'A Chemistry lesson plan, not a Physics lesson plan.'}), '');
assert.match(warnings.getPrivacyWarningText({notes_for_teacher: 'Personal data detected: a student name is present.'}, {}), /student name/);
assert.match(warnings.getPrivacyWarningText({notes_for_teacher: 'No personal data detected in the introduction. Personal data detected: a student name appears in the appendix.'}, {}), /student name/);
assert.equal(warnings.getPrivacyWarningText({personal_data_detected: false, notes_for_teacher: 'Discussion of personal data.'}, {}), '');
assert.equal(warnings.getPrivacyWarningText({personal_data_detected: true, personal_data_note: 'The document contains an identifiable student name.'}, {}), 'The document contains an identifiable student name.');
for (const note of [
  'No personal data detected.',
  'Es wurden keine personenbezogenen Daten gefunden.',
  'Persönliche Daten wurden nicht erkannt.',
  'Personal data detected: Schüler:innen.',
  'Das Dokument enthält nur Platzhalter wie Schüler:innen und Lehrperson.',
  'Student name is a generic placeholder, not an actual person.',
  'Neboli zistené žiadne osobné údaje.',
  'Nebyly nalezeny žádné osobní údaje.'
]) {
  assert.equal(warnings.getPrivacyWarningText({personal_data_detected: true, personal_data_note: note}, {}), '', note);
  assert.equal(warnings.getPrivacyWarningText({notes_for_teacher: note}, {}), '', note);
}
assert.equal(warnings.getPrivacyWarningText({personal_data_detected: true}, {}), '');
for (const note of [
  'Please remove personal data before uploading.',
  'Bitte entferne persönliche Daten vor dem Upload.',
  'The lesson discusses GDPR and personal data protection.',
  'The worksheet contains only the blank field School name.'
]) {
  assert.equal(warnings.getPrivacyWarningText({personal_data_detected: true, personal_data_note: note}, {}), '', note);
}
for (const note of [
  'Personenname gefunden: Anna Beispiel.',
  'Institution found: Example Primary School. Other fields are placeholders.',
  'Neben Platzhaltern ist ein konkreter Institutionsname vorhanden: Beispielschule.',
  'Email address found: anna@example.test.',
  'Student ID found: 123456.',
  'Identifiable student health information is included in the appendix.'
]) {
  assert.ok(warnings.getPrivacyWarningText({personal_data_detected: true, personal_data_note: note}, {}), note);
}
assert.equal(warnings.getPrivacyWarningText({notes_for_teacher: 'Please remove personal data before uploading.'}, {}), '');
assert.match(warnings.getPrivacyWarningText({personal_data_detected: true, personal_data_note: 'Only placeholders such as Schüler:innen are used. However, an identifiable student name is present in the appendix.'}, {}), /identifiable student name/);
assert.match(warnings.getPrivacyWarningText({personal_data_detected: true, personal_data_note: 'Neben dem Platzhalter Schüler:innen wurde eine konkrete E-Mail-Adresse gefunden: anna@example.test.'}, {}), /anna@example/);
assert.equal(warnings.getDocumentTypeWarningText({is_lesson_plan: false, document_type_note: 'Dokument je technický návod.'}), 'Dokument je technický návod.');

warnings.documentTypeWarningActive = true;
warnings.documentTypeWarningMessage = printerGuide.notes_for_teacher;
assert.equal(warnings.openPendingAnalysisWarning(), true);
assert.equal(elements.documentTypeModalBackdrop['aria-hidden'], 'false');
assert.equal(elements.privacyModalBackdrop, undefined);
warnings.privacyWarningActive = true;
warnings.privacyWarningMessage = 'An identifiable name was found.';
assert.equal(warnings.openPendingAnalysisWarning(), true);
assert.equal(elements.privacyModalBody.textContent, warnings.privacyWarningMessage);
warnings.privacyExamplesConfirmed = true;
assert.equal(warnings.openPendingAnalysisWarning(), true);
assert.equal(elements.documentTypeModalBody.textContent, printerGuide.notes_for_teacher);
warnings.documentTypeConfirmed = true;
assert.equal(warnings.openPendingAnalysisWarning(), false);

// A non-lesson-plan upload must also clear any old privacy warning from storage.
const stored = new Map([['step2PrivacyWarning', 'Old privacy warning']]);
warnings.window = {localStorage: {setItem: (key, value) => stored.set(key, value), removeItem: key => stored.delete(key)}};
warnings.summary = printerGuide;
warnings.analysis = {lesson_plan_summary: printerGuide};
warnings.setTimeout = callback => callback();
warnings.privacyExamplesConfirmed = false;
warnings.documentTypeConfirmed = false;
const initStart = analysisPage.indexOf('      privacyWarningMessage = getPrivacyWarningText(');
const initEnd = analysisPage.indexOf('      var sectionsRoot', initStart);
vm.runInContext(analysisPage.slice(initStart, initEnd), warnings);
assert.equal(stored.has('step2PrivacyWarning'), false);
assert.equal(warnings.privacyWarningActive, false);
assert.equal(warnings.documentTypeWarningActive, true);

// Static translations must translate the new dialog without replacing its AI evidence.
const i18nSource = fs.readFileSync(path.join(root, 'js', 'i18n.js'), 'utf8');
for (const language of ['English', 'German', 'Slovak', 'Spanish', 'Czech', 'Polish', 'Portuguese', 'Italian']) {
  const popup = {};
  const sourceLabels = {
    '#documentTypeModalTitle': 'Not a lesson plan',
    '#documentTypeModalNote': 'This document may still be useful as supporting material. You can continue with the analysis or go back and upload a lesson plan.',
    '#documentTypeUpload': 'Go back and upload a lesson plan',
    '#confirmDocumentType': 'Continue with analysis'
  };
  for (const [selector, textContent] of Object.entries(sourceLabels)) {
    popup[selector] = {tagName: 'DIV', textContent};
  }
  popup['#documentTypeModalBody'] = {tagName: 'P', textContent: 'Evidence from the uploaded document.'};
  let applyTranslations;
  const translationContext = {
    window: {localStorage: {getItem: () => language}, addEventListener() {}},
    document: {documentElement: {}, querySelector: selector => popup[selector] || null,
      querySelectorAll: selector => popup[selector] ? [popup[selector]] : [],
      getElementById: () => null, addEventListener: (event, callback) => { applyTranslations = callback; }}
  };
  vm.runInNewContext(i18nSource, translationContext);
  applyTranslations();
  assert.equal(popup['#documentTypeModalBody'].textContent, 'Evidence from the uploaded document.');
  assert.ok(popup['#documentTypeModalTitle'].textContent);
  if (language === 'English') assert.equal(popup['#documentTypeModalTitle'].textContent, 'Not a lesson plan');
  else assert.notEqual(popup['#documentTypeModalTitle'].textContent, 'Not a lesson plan');
}

// Syntax-check every page script and standalone script without executing the UI.
let count = 0;
for (const entry of fs.readdirSync(root)) {
  if (!entry.endsWith('.html')) continue;
  const html = fs.readFileSync(path.join(root, entry), 'utf8');
  for (const match of html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)) {
    new vm.Script(match[1], {filename: entry});
    count++;
  }
}
for (const entry of fs.readdirSync(path.join(root, 'js'))) {
  if (!entry.endsWith('.js')) continue;
  new vm.Script(fs.readFileSync(path.join(root, 'js', entry), 'utf8'), {filename: entry});
  count++;
}
console.log(`Frontend regression passed; ${count} scripts parsed successfully.`);
