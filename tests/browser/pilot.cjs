// node tests/browser/pilot.cjs PATH_TO_EXTRACTED_ROOT
'use strict';

const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright-core');

const byId = (page, id) => page.locator('#' + id);
const click = (page, id) => byId(page, id).click();
const open = (page, file) => page.goto(pathToFileURL(file).href);
const checks = page => page.locator('#evaluation input:checked').count();

function stageFixtures(root, temp) {
  assert(fs.statSync(path.join(root, 'START.html')).isFile());
  const { files } = JSON.parse(fs.readFileSync(path.join(root, 'MANIFEST.json'), 'utf8'));
  // The browser sees only these three self-contained pages, never a study directory.
  for (const name of ['practice/participant.html', 'practice/reviewer.html', 'host/contact.html']) {
    const source = path.join(root, name);
    const role = name.startsWith('practice/') ? 'practice-' + path.basename(name, '.html') : 'coordinator';
    assert.equal(files[name].role, role);
    assert(fs.lstatSync(source).isFile() && fs.realpathSync(source) === source);
    const html = fs.readFileSync(source, 'utf8');
    assert.equal(createHash('sha256').update(html).digest('hex'), files[name].sha256);
    if (name.startsWith('practice/')) {
      const data = html.match(/<script type="application\/json" id="data">([^<]+)<\/script>/);
      assert(data && JSON.parse(data[1]).origin === 'synthetic', 'Expected a synthetic exercise');
    }
    fs.writeFileSync(path.join(temp, path.basename(name)), html, { flag: 'wx' });
  }
}

async function fits(page) {
  const [width, content] = await page.evaluate(() => [
    innerWidth, Math.max(document.body.scrollWidth, document.documentElement.scrollWidth),
  ]);
  assert(content <= width + 1, `Page overflow at ${width}px. Content needs ${content}px.`);
}

async function narrowTables(page) {
  const start = page.viewportSize();
  for (const width of [320, 360, 385, 425, 760]) {
    await page.setViewportSize({width, height: 880});
    for (const language of ['en', 'zh']) {
      await click(page, language);
      await fits(page);
      const table = page.locator('.scroll:has(#offers)');
      assert(await table.isVisible());
      assert(await table.evaluate(el => el.clientWidth > 0 && el.clientWidth <= innerWidth));
    }
  }
  await page.setViewportSize(start);
}

async function download(page, button) {
  const [file] = await Promise.all([page.waitForEvent('download'), click(page, button)]);
  return file;
}

async function record(page, button = 'download') {
  const file = await download(page, button);
  assert.match(file.suggestedFilename(), /^rehearsal-/);
  const data = JSON.parse(fs.readFileSync(await file.path(), 'utf8'));
  assert.equal(data.origin, 'synthetic');
  return data;
}

async function start(page, file, width) {
  await page.setViewportSize({ width, height: 880 });
  await open(page, file);
  await click(page, 'en');
  assert.match(await byId(page, 'notice').innerText(), /practice/i);
  assert(await byId(page, 'start').isDisabled());
  await click(page, 'zh');
  assert(await byId(page, 'start').isDisabled());
  assert(await byId(page, 'private-code').isHidden());
  const data = JSON.parse(await byId(page, 'data').textContent());
  assert.equal(data.origin, 'synthetic');
  await byId(page, 'consent').check();
  await click(page, 'start');
  await fits(page);
  return data;
}

async function withdraw(page) {
  await click(page, 'withdraw');
  await click(page, 'confirm-action');
  await byId(page, 'gone').waitFor();
  assert(await byId(page, 'download').isHidden());
  assert(!(await byId(page, 'consent').isChecked()));
  assert.equal(await checks(page), 0);
}

async function exerciseTimers(page) {
  for (const id of ['copy', 'prompt', 'facts', 'offers', 'decision']) {
    await click(page, 'phase-free');
    const briefing = id === 'copy' || id === 'prompt';
    if (briefing) await click(page, id);
    else await byId(page, id).dispatchEvent('pointerdown');
    const button = byId(page, briefing ? 'phase-brief' : 'phase-review');
    assert.equal(await button.getAttribute('aria-pressed'), 'true');
  }
  for (const phase of ['brief', 'blocked', 'takeover', 'free', 'review']) {
    await click(page, 'phase-' + phase);
  }
}

async function participant(page, file) {
  const { trials } = await start(page, file, 1230);
  assert.equal(trials.length, 4);
  for (const [i, trial] of trials.entries()) {
    await click(page, 'begin');
    await fits(page);
    const assisted = trial.arm === 'assisted';
    if (i === 0) await narrowTables(page);
    assert.equal(await byId(page, 'phase-free').isVisible(), assisted);
    if (assisted) await exerciseTimers(page);
    if (i === 3) {
      await click(page, 'abandon');
      await click(page, 'confirm-action');
    } else {
      for (const id of ['offer', 'action', 'priority']) await byId(page, id).selectOption({ index: 1 });
      await byId(page, 'amount').fill('23');
      await click(page, 'submit');
    }
    if (assisted) {
      await byId(page, 'used').selectOption('no');
      await click(page, 'advance');
      assert(await byId(page, 'confirm-correction').isVisible());
      await byId(page, 'confirm-correction').check();
    }
    await click(page, 'advance');
  }
  const result = await record(page);
  assert.equal(result.consent, true);
  assert.deepEqual(result.trials.map(t => t.status), ['submitted', 'submitted', 'submitted', 'abandon']);
  const corrected = result.trials.filter(t => t.timing_correction);
  assert.equal(corrected.length, 2);
  for (const t of corrected) {
    const segments = t.events.flatMap(([phase], i) =>
      ['brief', 'free', 'blocked', 'takeover'].includes(phase) ? [i] : []);
    assert(segments.length >= 4);
    assert.equal(t.used_agent, false);
    assert.deepEqual(t.timing_correction, { reason: 'no_assistant', confirmed: true, segments });
  }
  await click(page, 'withdraw');
  await click(page, 'cancel');
  assert(await byId(page, 'download').isVisible());
  await withdraw(page);
}

async function uploadDraft(page, draft, pause = false) {
  await page.reload();
  await click(page, 'en');
  assert(await byId(page, 'restore-draft').isDisabled());
  await byId(page, 'consent').check();
  if (pause) await page.evaluate(() => {
    const read = File.prototype.text;
    File.prototype.text = async function () {
      const text = await read.call(this);
      await new Promise(resolve => { window.finishRead = resolve; });
      return text;
    };
  });
  const [chooser] = await Promise.all([page.waitForEvent('filechooser'), click(page, 'restore-draft')]);
  await chooser.setFiles({ name: 'draft.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(draft)) });
}

async function resumeReview(page) {
  await page.locator('#evaluation fieldset').first().locator('label').last().click();
  const draft = await record(page, 'save-draft');
  assert.equal(draft.kind, 'daymark-review-draft-1');
  assert.equal(draft.index, 1);
  assert.equal(draft.entries.length, 2);
  const { origin, protocol, packet } = draft;
  for (const invalid of [
    { ...draft, packet: 'unrelated' },
    { ...draft, entries: [...draft.entries].reverse() },
    { origin, protocol, packet, independent: true, scores: draft.entries },
  ]) {
    await uploadDraft(page, invalid);
    await byId(page, 'restore-status').filter({ hasText: 'Draft not loaded' }).waitFor();
    assert(await byId(page, 'start').isVisible());
  }
  await uploadDraft(page, draft, true);
  await page.waitForFunction(() => !!window.finishRead);
  await withdraw(page);
  await page.evaluate(() => window.finishRead());
  assert(await byId(page, 'gone').isVisible());
  assert.equal(await checks(page), 0);

  await uploadDraft(page, draft);
  await byId(page, 'evaluation').waitFor();
  assert.equal(await checks(page), 1);
  await click(page, 'prev-review');
  assert.equal(await checks(page), 4);
  await click(page, 'next-review');
  assert.equal(await checks(page), 1);
}

async function reviewer(page, file) {
  const { items, packet } = await start(page, file, 385);
  assert(items.length > 1);
  const groups = page.locator('#evaluation fieldset');
  for (let i = 0; i < items.length; i++) {
    await fits(page);
    if (i === 0) await narrowTables(page);
    assert.equal(await groups.count(), 4);
    if (i === 1) await resumeReview(page);
    for (let j = 0; j < 4; j++) await groups.nth(j).locator('label').nth((i + j) % 2).click();
    await click(page, 'next-review');
  }
  const final = await record(page);
  assert.equal(final.packet, packet);
  assert.equal(final.independent, true);
  assert.deepEqual(final.scores.map(row => row.key), items.map(item => item.key));
  await withdraw(page);
}

async function deadlines(page, file) {
  await page.clock.install();
  const { trials, wall_ms, active_ms } = await start(page, file, 1230);
  assert.equal(active_ms, 480000);
  assert.equal(wall_ms, 720000);
  await click(page, 'en');
  for (const trial of trials) {
    await click(page, 'begin');
    const assisted = trial.arm === 'assisted';
    if (assisted) {
      await click(page, 'phase-free');
      await page.clock.fastForward(active_ms + 1000);
      assert(await byId(page, 'workarea').isVisible());
      await click(page, 'copy');
      assert.equal(await byId(page, 'phase-brief').getAttribute('aria-pressed'), 'true');
    } else {
      await click(page, 'abandon');
      assert(await byId(page, 'confirm').isVisible());
    }
    await page.clock.fastForward(wall_ms + 1000);
    await byId(page, 'reflection').waitFor();
    assert(await byId(page, 'confirm').isHidden());
    assert.match(await byId(page, 'submitted').innerText(), /Time limit reached/);
    if (assisted) await byId(page, 'used').selectOption('yes');
    await click(page, 'advance');
  }
  const result = await record(page);
  assert.equal(result.trials.length, trials.length);
  for (const [i, trial] of result.trials.entries()) {
    assert.equal(trial.status, 'timeout');
    assert.equal(trial.answer, null);
    const wall = trial.events.reduce((sum, [, ms]) => sum + ms, 0);
    const active = trial.events.reduce((sum, [phase, ms]) => sum + (phase === 'free' ? 0 : ms), 0);
    assert.equal(wall, trials[i].arm === 'assisted' ? wall_ms : active_ms);
    assert(active > 0 && active <= active_ms);
  }
}

async function contact(page, temp, role) {
  const participant = role === 'participant';
  await page.setViewportSize({ width: participant ? 1230 : 365, height: 880 });
  await open(page, path.join(temp, 'contact.html'));
  if (participant) await click(page, 'english');
  await fits(page);
  const select = byId(page, 'contact-role');
  const confirmed = byId(page, 'contact-confirm');
  await select.selectOption(role);
  for (const id of ['channel', 'return', 'withdraw', 'deadline', 'retention', 'limits']) {
    await byId(page, 'contact-' + id).fill(role + ' demo ' + id);
  }
  await confirmed.check();
  await byId(page, 'contact-limits').fill('演练 <本地留存> & example');
  assert(!(await confirmed.isChecked()));
  await confirmed.check();
  const file = await download(page, 'contact-export');
  assert.equal(file.suggestedFilename(), role + '-site.html');
  const output = path.join(temp, role + '-site.html');
  await file.saveAs(output);
  const html = fs.readFileSync(output, 'utf8');
  assert(!/<script\b/i.test(html));
  assert(html.includes('&lt;本地留存&gt; &amp; example'));
  await select.selectOption(participant ? 'reviewer' : 'participant');
  assert.equal(await byId(page, 'contact-limits').inputValue(), '');
  assert(!(await confirmed.isChecked()));
  await open(page, output);
  await fits(page);
  assert.equal(await page.locator('section').count(), 6);
  assert.equal(await page.locator('script, form, input, a').count(), 0);
}

async function main() {
  assert.equal(process.argv.length, 3, 'Use node tests/browser/pilot.cjs PATH_TO_EXTRACTED_ROOT');
  const root = fs.realpathSync(process.argv[2]);
  const base = fs.realpathSync(os.tmpdir());
  const temp = fs.mkdtempSync(path.join(base, 'daymark-pilot-'));
  let browser;
  try {
    stageFixtures(root, temp);
    browser = await chromium.launch({
      headless: true, downloadsPath: temp, executablePath: process.env.DAYMARK_CHROMIUM || undefined,
    });
    const page = await browser.newPage({ offline: true, acceptDownloads: true });
    page.setDefaultTimeout(12000);
    const errors = [];
    page.on('pageerror', err => errors.push(err.message));
    page.on('request', req => { if (!req.url().startsWith('file:')) errors.push('Non-local request'); });
    page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
    // Exercise the manual copy fallback without touching the machine's clipboard.
    await page.addInitScript(() => Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: async () => { throw new Error('Synthetic clipboard unavailable'); } },
    }));
    const worksheet = path.join(temp, 'participant.html');
    await participant(page, worksheet);
    await reviewer(page, path.join(temp, 'reviewer.html'));
    for (const role of ['participant', 'reviewer']) await contact(page, temp, role);
    await deadlines(page, worksheet);
    assert.deepEqual(errors, []);
    console.log('Passed offline rehearsal, review drafts, withdrawal, contact sheets and time limits.');
  } finally {
    try {
      await browser?.close();
    } finally {
      if (fs.existsSync(temp)) {
        assert.equal(fs.realpathSync(temp), temp);
        assert.equal(path.dirname(temp), base);
        fs.rmSync(temp, { recursive: true, force: true, maxRetries: 3 });
      }
    }
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
