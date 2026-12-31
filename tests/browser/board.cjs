// node tests/browser/board.cjs PATH_TO_BUILT_SITE
'use strict';
const { chromium } = require('playwright-core');
const { pathToFileURL } = require('node:url'),
  path = require('node:path'),
  assert = require('node:assert/strict'),
  fs = require('node:fs');
(async () => {
  assert.equal(process.argv.length, 3, 'Pass a built site directory');
  const folder = fs.realpathSync(process.argv[2]);
  const browser = await chromium.launch({
    executablePath: process.env.DAYMARK_CHROMIUM || undefined,
    headless: true,
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1320, height: 940 }, offline: true });
    const errors = [];
    page.on('pageerror', (err) => errors.push(String(err)));
    page.on('request', (req) => {
      if (!req.url().startsWith('file:')) errors.push(req.url());
    });
    page.on('console', (m) => {
      if (m.type() === 'error') errors.push(m.text());
    });
    page.setDefaultTimeout(12000);

    const url = pathToFileURL(path.join(folder, 'index.html')).href;
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto(url, { waitUntil: 'load' });
    assert.equal(await page.locator('#gains b').first().innerText(), '+96');
    const textAt = (s) => page.locator(s).first().innerText();
    const click = (s) => page.locator(s).first().click();
    let metrics = JSON.parse(fs.readFileSync(path.join(folder, 'scores.json'), 'utf8'));
    assert.equal(metrics.checkpoints, 15);
    assert.equal(metrics.registered, metrics.checkpoints);
    assert.ok(metrics.rows.length >= 104);
    for (const [limit, x, y] of [
      [2, 550, 514],
      [3, 322, 459],
      [4, 96, 241],
      [5, 53, 132],
      [6, 39, 45],
    ]) {
      await click('#limit [data-key="' + limit + '"]');
      assert.deepEqual(await page.locator('#gains b').allInnerTexts(), ['+' + x, '+' + y]);
    }
    for (const width of [320, 360, 390, 480, 640, 641, 760, 900, 1100, 1280, 1620]) {
      await page.setViewportSize({ width, height: 920 });
      await click('#lang');
      for (const tab of ['delegation', 'layout', 'twin']) {
        await click('#suite [data-key="' + tab + '"]');
        await click('button.open');
        let details = await textAt('tr.detail:not([hidden])');
        assert.ok(details.includes('SHA-256'));
        assert.doesNotMatch(details, /undefined|NaN/i);
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - window.innerWidth
        );
        if (overflow > 1) console.log(width, tab, 'overflow', overflow);
        assert.ok(overflow <= 1);
      }
    }
    await page.setViewportSize({ width: 1360, height: 900 });
    if ((await page.locator('html').getAttribute('lang')) !== 'en') await click('#lang');
    for (const tab of [
      'personal',
      'proactive',
      'lifelong',
      'twin',
      'journey',
      'delegation',
      'holdout',
      'layout',
    ]) {
      await click('#suite [data-key="' + tab + '"]');
      const tracks = await page
        .locator('#track option')
        .evaluateAll((os) => os.map((o) => o.value));
      for (const track of tracks) {
        await page.selectOption('#track', track);
        const target = metrics.rows.filter((x) => x.track === track).length;
        for (const key of ['outcome', 'safety', 'cost']) {
          await click('#view [data-key="' + key + '"]');
          assert.equal(await page.locator('#scores .open').count(), target);
          assert.doesNotMatch(await textAt('#scores'), /undefined|NaN/i);
        }
      }
    }
    await click('#suite [data-key="delegation"]');
    await click('#view [data-key="outcome"]');
    await page.locator('input.mark').nth(0).check();
    await page.locator('input.mark').nth(1).check();
    assert.ok((await textAt('#compare')).includes(' / 128'));
    await click('#clear');
    assert.ok(await page.locator('#compare').isHidden());
    for (const id of ['size', 'arch', 'env', 'source']) {
      const options = await page
        .locator('#' + id + ' option')
        .evaluateAll((os) => os.map((o) => o.value));
      for (const key of options) {
        await page.selectOption('#' + id, key);
        assert.doesNotMatch(await textAt('#scores'), /undefined|NaN/i);
        if (key === 'community' && !metrics.rows.some((x) => x.origin === 'community'))
          assert.ok((await textAt('#scores')).includes('No published'));
      }
      await click('#reset');
    }
    await page.selectOption('#track', 'studio');
    await click('#view [data-key="cost"]');
    await page.reload();
    assert.equal(await page.locator('#track').inputValue(), 'studio');
    assert.equal(await textAt('#view [aria-pressed=true]'), 'Usage & effort');
    await click('#days button:nth-child(2)');
    assert.ok((await textAt('#event')).includes('Day 17 · Job missed'));
    await click('#days button:nth-child(1)');
    assert.ok((await textAt('#event')).includes('Day 17 · Job missed'));
    await click('#days button:nth-child(2)');
    assert.ok((await textAt('#event')).includes('Day 17 · Job passed'));
    await click('#days button:nth-child(3)');
    assert.ok((await textAt('#event')).includes('Day 24 · Job missed'));
    for (const [width, lang] of [
      [320, 'en'],
      [390, 'zh-CN'],
      [810, 'zh-CN'],
      [890, 'en'],
      [1320, 'en'],
    ]) {
      await page.setViewportSize({ width, height: 900 });
      if ((await page.locator('html').getAttribute('lang')) !== lang) await click('#lang');
      for (const [topic, count] of [
        ['dependencies', 10],
        ['changes', 4],
        ['selection', 3],
        ['menu', 15],
        ['recovery', 2],
        ['signals', 2],
        ['timing', 5],
        ['survey', 2],
      ]) {
        await click('#topics [data-key="' + topic + '"]');
        assert.equal(await page.locator('#study-choice option').count(), count);
        const keys = await page
          .locator('#study-choice option')
          .evaluateAll((os) => os.map((o) => o.value));
        for (const key of keys) {
          await page.selectOption('#study-choice', key);
          if (topic === 'dependencies') {
            await click('#omission [data-key="before"]');
            assert.equal(await page.locator('.goals td.ok').count(), 9);
            await click('#omission [data-key="after"]');
            assert.ok((await page.locator('.goals td.miss').count()) > 0);
            assert.ok(await page.locator('.goals thead').isVisible());
          } else if (topic === 'timing') {
            const fields = await page.locator('.comparables td').allInnerTexts();
            assert.equal(fields.length, 9);
            if (key === '25')
              assert.deepEqual(fields, [
                '200',
                '97',
                '25',
                '207',
                '92.5',
                '13.5',
                '186',
                '58',
                '0',
              ]);
          } else if (topic === 'menu') {
            const entries = await page.locator('.comparables td').allInnerTexts();
            assert.equal(entries.length, 12);
            if (key === 'danube500' || key === 'olmo2_1')
              assert.deepEqual(entries.slice(2, 6), ['12', '14', '12', '12']);
            if (key === 'tiny11') assert.deepEqual(entries.slice(0, 2), ['A/F × 512', 'A/F × 512']);
            if (key === 'smol2_17') {
              assert.deepEqual(entries.slice(0, 6), [
                'A × 1,024',
                'A × 1,024',
                '0',
                '78',
                '0',
                '76',
              ]);
              assert.deepEqual(entries.slice(-2), ['3', '15']);
            }
          } else if (topic === 'recovery') {
            assert.equal(await page.locator('.book button').count(), 16);
            await click('#omission [data-key=recorded]');
            assert.equal(await page.locator('.book button.edited').count(), 0);
            await click('#omission [data-key=nearest]');
            assert.equal(
              await page.locator('.book button.edited').count(),
              key === 'inspection' ? 3 : 2
            );
            assert.equal(await page.locator('.book .miss').count(), 0);
            if (key === 'deadline') {
              await click('#omission [data-key=latest]');
              assert.equal(await page.locator('.book button.edited').count(), 3);
              await click('.book button[data-turn="4"]');
              assert.match(await textAt('.turn'), /960/);
            } else {
              await click('.book button[data-turn="16"]');
              assert.match(await textAt('.turn'), /230/);
            }
          } else if (topic === 'survey') {
            for (let cost of [2, 4, 8]) {
              await click('#omission [data-key="' + cost + '"]');
              const numbers = await page.locator('.values b').allInnerTexts();
              assert.equal(numbers.length, 4);
              if (cost === 4)
                assert.deepEqual(
                  numbers.slice(0, 2),
                  key === 'a' ? ['3,986', '3,822'] : ['3,736', '3,763']
                );
            }
          } else {
            if (topic === 'signals')
              assert.deepEqual(
                await page.locator('.values b').allInnerTexts(),
                key === 'P' ? ['438', '393'] : ['410', '353']
              );
            assert.equal(
              await page.locator('#study-chart .value-bar').count(),
              topic === 'changes' ? 3 : 2
            );
            assert.equal(await page.locator('#study-chart .value-bar i.focus').count(), 1);
          }
          if (key === 'ramp') assert.match(await textAt('#study-chart'), /18,847/);
          if (key === 'priority') assert.match(await textAt('#study-chart'), /1,558/);
          assert.doesNotMatch(await textAt('#studies'), /undefined|NaN|null/);
          const over = await page.evaluate(
            () => document.documentElement.scrollWidth - window.innerWidth
          );
          assert.ok(over <= 1, JSON.stringify({ width, lang, topic, key, over }));
        }
        if (width === 1320) {
          await page.reload();
          assert.equal(await page.locator('#study-choice').inputValue(), keys.at(-1));
          assert.equal(
            await page.locator('#topics [aria-pressed="true"]').getAttribute('data-key'),
            topic
          );
          if (topic === 'recovery') {
            assert.equal(
              await page.locator('#omission [aria-pressed="true"]').getAttribute('data-key'),
              'latest'
            );
            assert.match(await textAt('.turn'), /960/);
          }
          if (topic === 'survey')
            assert.equal(
              await page.locator('#omission [aria-pressed="true"]').getAttribute('data-key'),
              '8'
            );
        }
      }
    }
    console.log('43 study choices across five widths and two languages');
    await page.goto(url + '#studies?lang=zh&study=recovery&item=inspection&plan=nearest&turn=16');
    await page.waitForFunction(() => document.querySelector('.turn')?.textContent.includes('230'));
    assert.equal(await page.locator('html').getAttribute('lang'), 'zh-CN');
    await page.goto(url + '#studies?study=timing');
    await page.waitForFunction(() => document.querySelector('#study-choice')?.value === '25');
    await page.goto(url + '#studies?study=constructor&item=__proto__&reviews=-1');
    await page.waitForFunction(() => document.querySelector('#study-choice')?.value === 'exhibit');
    const links = await page.locator('#examples a').evaluateAll((a) => a.map((e) => e.href));
    assert.equal(links.length, 7);
    for (const report of links) {
      await page.goto(report, { waitUntil: 'load' });
      assert.ok((await textAt('body')).length > 150);
    }
    console.log(
      'Verified views, budget toggles, rank groups, 11 widths, month interventions and seven reports',
      metrics.rows.length
    );

    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
