// node tests/browser/handoff.cjs PATH_TO_EXTRACTED_STUDY_KITS
'use strict';
const { chromium } = require('playwright-core');
const { pathToFileURL } = require('node:url');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
(async () => {
  const folder = fs.realpathSync(process.argv[2]);
  const browser = await chromium.launch({
    executablePath: process.env.DAYMARK_CHROMIUM || undefined,
    headless: true,
  });
  try {
    const page = await browser.newPage({ locale: 'en-US', offline: true });
    const errors = [];
    page.on('request', (req) => {
      if (!req.url().startsWith('file:')) errors.push(req.url());
    });
    page.on('pageerror', (e) => errors.push(String(e)));
    page.on('console', (m) => {
      if (m.type() === 'error') errors.push(m.text());
    });
    page.setDefaultTimeout(5000);
    await page.goto(pathToFileURL(path.join(folder, 'START.html')).href);
    const language = page.locator('#language');
    for (const width of [320, 375, 768, 850, 851, 1152, 1512]) {
      await page.setViewportSize({ width, height: 920 });
      for (const expected of ['en', 'zh-CN']) {
        assert.equal(await page.locator('html').getAttribute('lang'), expected);
        assert.equal(await page.locator('h1 span:visible').count(), 1);
        assert.equal(await page.locator('h2 span:visible').count(), 2);
        const fits = await page.evaluate(
          () =>
            document.documentElement.scrollWidth <= innerWidth &&
            Array.from(
              document.querySelectorAll('article, section, .cmd, .actions, .checks')
            ).every((el) => el.scrollWidth <= el.clientWidth + 1)
        );
        assert(fits, 'Overflow at ' + width + ' ' + expected);
        await language.click();
      }
    }
    for (const type of ['fieldkit', 'replication']) {
      const card = page.locator('[data-kit="' + type + '"]');
      const links = card.locator('a[download]');
      const files = await links.evaluateAll((list) =>
        list.map((a) => a.download || a.getAttribute('href'))
      );
      assert.equal(files.length, 2);
      for (const [i, file] of files.entries()) {
        assert.equal(path.basename(file), file);
        const [copy] = await Promise.all([page.waitForEvent('download'), links.nth(i).click()]);
        assert.equal(copy.suggestedFilename(), file);
        assert.deepEqual(
          fs.readFileSync(await copy.path()),
          fs.readFileSync(path.join(folder, file))
        );
      }
      const picker = card.locator('input[type=file]');
      const out = card.locator('output');
      const bytes = fs.readFileSync(path.join(folder, files[0]));
      const other = path.join(folder, files[1]);
      await picker.setInputFiles(other);
      await card.locator('[data-state=no]').waitFor();
      await picker.setInputFiles(path.join(folder, files[0]));
      await card.locator('[data-state=ok]').waitFor();
      assert.match(await out.textContent(), /Matches/);
      await language.click();
      assert.match(await out.textContent(), /一致/);
      bytes[bytes.length - 1] ^= 1;
      await picker.setInputFiles({ name: files[0], mimeType: 'application/zip', buffer: bytes });
      await card.locator('[data-state=no]').waitFor();
      assert.match(await out.textContent(), /暂停/);
      assert.equal(await picker.inputValue(), '');
      await language.click();
      await picker.setInputFiles(path.join(folder, files[0]));
      await card.locator('[data-state=ok]').waitFor();
    }
    assert.deepEqual(errors, []);
    console.log(
      'Verified two handoffs, four local downloads, both languages and altered files offline.'
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
