import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

function loadScripts(files) {
  const ctx = vm.createContext({
    console,
    Date,
    Math,
    JSON,
    localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    document: {
      body: { classList: { toggle: () => {} } },
      getElementById: () => null,
      querySelectorAll: () => [],
    },
  });
  for (const f of files) {
    vm.runInContext(fs.readFileSync(f, 'utf8'), ctx, { filename: f });
  }
  return ctx;
}

test('esc escapes HTML special characters to prevent XSS', () => {
  const ctx = loadScripts(['static/js/ui.js']);
  assert.equal(ctx.esc('<script>alert("x")&</script>'), '&lt;script&gt;alert("x")&amp;&lt;/script&gt;');
  assert.equal(ctx.esc(null), '');
});

test('mdToHtml safely formats markdown while escaping HTML', () => {
  const ctx = loadScripts(['static/js/ui.js']);
  const out = ctx.mdToHtml('## Law\n**Claim** <img onerror=1>\n[ERA 1996]');
  assert.match(out, /<strong[^>]*>Law<\/strong>/);
  assert.match(out, /<strong>Claim<\/strong>/);
  assert.match(out, /&lt;img onerror=1&gt;/);
  assert.match(out, /<em[^>]*>\[ERA 1996\]<\/em>/);
});

test('formatting helpers return expected strings', () => {
  const ctx = loadScripts(['static/js/ui.js']);
  assert.equal(ctx.fmtFileSize(512), '512B');
  assert.equal(ctx.fmtFileSize(2048), '2.0KB');
  assert.equal(ctx.fmtFileSize(2 * 1024 * 1024), '2.0MB');
  assert.equal(ctx.capitalize('civil_rights'), 'Civil rights');
  assert.equal(ctx.urgencyTag('high'), 'tag-red');
  assert.equal(ctx.statusTag('complete'), 'tag-green');
  assert.equal(ctx._cleanAssistantDisplay('Hello!\n```json\n{"a":1}\n```'), 'Hello!');
});

test('isValidEmailClient validates email syntax', () => {
  const ctx = loadScripts(['static/js/ui.js', 'static/js/auth.js']);
  assert.equal(ctx.isValidEmailClient('user@example.com'), true);
  assert.equal(ctx.isValidEmailClient('bad-email'), false);
  assert.equal(ctx.isValidEmailClient('user@'), false);
});
