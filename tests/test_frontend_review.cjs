const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..', 'app', 'frontend');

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
