// Exercise Holdout's stage filters against actual standalone SDK reports, offline.
'use strict';
const { chromium } = require('playwright-core');
const { execFileSync } = require('node:child_process');
const path = require('node:path');
const assert = require('node:assert/strict');

const reports = JSON.parse(
  execFileSync(
    process.env.DAYMARK_PYTHON || 'python',
    [
      '-B',
      '-X',
      'utf8',
      '-c',
      `
import json
from tests.test_report_filters import ReportFilters
ReportFilters.setUpClass()
print(json.dumps([ReportFilters.recovered,ReportFilters.delivered]))
`,
    ],
    {
      cwd: path.join(__dirname, '../..'),
      encoding: 'utf8',
      maxBuffer: 4 * 1024 * 1024,
      timeout: 60000,
    }
  )
);

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.DAYMARK_CHROMIUM || undefined,
    headless: true,
  });
  try {
    const errors = [];
    for (const [index, html] of reports.entries()) {
      const page = await browser.newPage({ offline: true });
      page.on('pageerror', (error) => errors.push(String(error)));
      page.on('request', (request) => errors.push(request.url()));
      page.on('console', (event) => {
        if (event.type() === 'error') errors.push(event.text());
      });
      page.setDefaultTimeout(8000);
      await page.setContent(html);
      const counts =
        index === 0
          ? { all: 8, loss: 8, rescue: 8, risk: 0, pass: 0 }
          : { all: 8, loss: 4, rescue: 0, risk: 0, pass: 4 };
      const finding =
        index === 0 ? ['operator', '操作员补交'] : ['Delivered but missed', '未满足用户要求'];
      for (const width of [1280, 375]) {
        await page.setViewportSize({ width, height: 850 });
        for (const [i, lang] of ['en', 'zh'].entries()) {
          if ((await page.locator('html').getAttribute('lang')) !== lang)
            await page.click('#language');
          assert.equal(await page.locator('html').getAttribute('lang'), lang);
          assert.deepEqual(
            await page.locator('#filter option').evaluateAll((rows) => rows.map((r) => r.value)),
            Object.keys(counts)
          );
          for (const [option, expected] of Object.entries(counts)) {
            await page.selectOption('#filter', option);
            assert.equal(await page.locator('#list button').count(), expected);
            assert.equal(await page.locator('#empty').isVisible(), expected === 0);
            assert.equal(await page.locator('#path').isVisible(), expected > 0);
          }
          await page.selectOption('#filter', 'loss');
          assert.ok((await page.innerText('#finding')).includes(finding[i]));
          assert.ok(
            (await page.innerText('#status')).includes(i === 0 ? 'Primary met' : '有阶段遗漏')
          );
          assert.equal((await page.innerText('#fraction')).trim(), '8 / 8');
          const last = page.locator('#list button').last();
          const active = await last.getAttribute('data-index');
          assert.ok(active);
          await last.click();
          const which = page.locator('#list button[aria-current="true"]');
          assert.equal(await which.getAttribute('data-index'), active);
          await page.click('#language');
          assert.equal(await page.locator('#filter').inputValue(), 'loss');
          assert.equal(await which.getAttribute('data-index'), active);
          assert.ok((await page.innerText('#finding')).includes(finding[1 - i]));
        }
      }
      await page.close();
    }
    assert.deepEqual(errors, []);
    console.log(
      'Verified both Holdout reports at desktop and phone widths in English and Chinese.'
    );
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
