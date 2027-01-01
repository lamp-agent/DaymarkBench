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
    const edition = await textAt('#version');
    const assets = [
      'DaymarkBench.pdf',
      'DaymarkBench-Tables.zip',
      'DaymarkBench-Study-Kits.zip',
      'DaymarkBench-Human-Pilot.zip',
      'DaymarkBench-Replication.zip',
      'DaymarkBench-Public-Observations.zip',
      'DaymarkBench-Results.zip',
      'DaymarkBench-Materials.json',
    ];
    const base = 'https://github.com/lamp-agent/DaymarkBench/';
    const ref = /^v\d+\.\d+\.\d+(rc\d+)?$/.test(edition) ? edition : 'main';
    const prefix = base + 'blob/' + ref + '/';
    assert.equal(
      await page.locator('footer a[data-path="LICENSE"]').getAttribute('href'),
      prefix + 'LICENSE'
    );
    for (const row of metrics.rows) {
      assert.ok(row.url.startsWith(prefix), 'different evidence edition ' + row.url);
      const file = row.url.slice(prefix.length);
      assert.ok(fs.existsSync(path.join(__dirname, '../..', file)), 'missing evidence ' + file);
    }
    if (/^v\d+\.\d+\.\d+(rc\d+)?$/.test(edition)) {
      assert.deepEqual(
        await page
          .locator('#materials [data-file]:visible')
          .evaluateAll((elements) => elements.map((a) => a.href)),
        assets.map((name) => base + 'releases/download/' + edition + '/' + name)
      );
      assert.equal(
        await page.locator('#release-page').getAttribute('href'),
        base + 'releases/tag/' + edition
      );
    } else {
      assert.equal(await page.locator('#materials [data-file]:visible').count(), 0);
    }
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
      const localized = (await page.locator('html').getAttribute('lang')) === 'zh-CN';
      const commands = await page.locator('#quick').textContent();
      assert.ok(
        commands.includes('--lang ' + (localized ? 'zh' : 'en') + ' --out runs/report.html')
      );
      assert.ok(commands.includes('daymark compare runs/cue.json runs/clock.json --gate'));
      const guides = await page
        .locator('#materials [data-local], #materials [data-doc]')
        .evaluateAll((links) => links.map((a) => a.href));
      assert.equal(guides.length, 5);
      for (const link of guides) {
        assert.ok(link.startsWith(prefix));
        const file = link
          .slice((base + 'blob/').length)
          .split('/')
          .slice(1)
          .join('/');
        assert.equal(file.endsWith('.zh-CN.md'), localized);
        assert.ok(fs.existsSync(path.join(__dirname, '../..', file)), 'missing guide ' + file);
      }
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
        ['workflow', 5],
        ['calendar', 6],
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
          } else if (topic === 'calendar') {
            for (let slot = 1; slot <= 4; slot++) {
              await click('#omission [data-key="' + slot + '"]');
              assert.equal(
                await page.locator('.day-order strong:nth-child(' + slot + ')').count(),
                1
              );
              const shown = await page.locator('.comparables td').allInnerTexts();
              assert.equal(shown.length, 12);
              if (key === 'PLA' && slot === 4) {
                assert.deepEqual(shown.slice(6), [
                  '1,625',
                  '1,721',
                  '+96',
                  '1,215',
                  '1,456',
                  '+241',
                ]);
              }
            }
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
          } else if (topic === 'workflow') {
            const counts = async () =>
              (await page.locator('.month-key b').allInnerTexts()).reduce(
                (n, v) => n + Number(v),
                0
              );
            assert.equal(await page.locator('.months button').count(), 8);
            assert.equal(await page.locator('.months button i').count(), 128);
            await click('.months button[data-opening="pickup-703"]');
            assert.equal(await counts(), 16);
            assert.ok(page.url().includes('opening=pickup-703'));
            assert.equal(await page.locator('#workflow-branch option').count(), 16);
            assert.equal(await page.locator('#workflow-pair option').count(), 3);
            assert.doesNotMatch(await textAt('#workflow-evidence'), /undefined|NaN|\[object/i);
            const evidence = await page.evaluate((key) => {
              const all = JSON.parse(document.querySelector('#archive').textContent).research
                .orders;
              const current = all.systems[key].openings.find(
                (o) => o.world === 'pickup' && o.seed === 703
              );
              return { current, events: all.events.map((e) => e.day) };
            }, key);
            const pathIndex = parseInt(await page.locator('#workflow-branch').inputValue(), 2);
            const pairIndex = ['fr', 'tr', 'ft'].indexOf(
              await page.locator('#workflow-pair').inputValue()
            );
            const expectedDays = [
              ...new Set(
                evidence.current.differences[pathIndex][pairIndex].filter((i) => i !== null)
              ),
            ].map((i) => evidence.events[i]);
            const actualDays = await page
              .locator('#workflow-evidence .first-change')
              .evaluateAll((divs) => divs.map((el) => Number(el.dataset.day)));
            assert.deepEqual(actualDays, expectedDays);
            const recordLinks = await page
              .locator('#workflow-records a')
              .evaluateAll((links) => links.map((a) => a.href));
            assert.deepEqual(
              recordLinks,
              [
                [0, 2],
                [1, 2],
                [0, 1],
              ][pairIndex].map(
                (index) =>
                  prefix + 'benchmarks/workflow_order/records/' + evidence.current.records[index]
              )
            );
            assert.equal(
              await page.locator('#workflow-evidence .first-change tbody tr').count(),
              4 * actualDays.length
            );
            assert.equal(
              await page.locator('#workflow-evidence .path-result tbody tr:first-child td').count(),
              2
            );
            await click('.workflow-paths summary');
            assert.equal(await page.locator('.workflow-paths tbody tr').count(), 16);
            const passes = await page.locator('.runs b').allInnerTexts();
            for (let i = 0; i < 3; i++) {
              assert.equal(
                await page.locator('.workflow-paths td.ok:nth-child(' + (i + 2) + ')').count(),
                Number.parseInt(passes[i], 10)
              );
            }
            assert.ok(
              await page.evaluate(
                () => document.documentElement.scrollWidth <= window.innerWidth + 1
              )
            );
            await click('#omission button');
            assert.equal(await counts(), 128);
            assert.ok(!page.url().includes('opening='));
            const total = await page.locator('.runs b').allInnerTexts();
            assert.equal(total.length, 3);
            for (let i = 0; i < 3; i++) {
              const signs = [
                ['ok', 'no'],
                ['ok', 'no'],
                ['ok', 'yes'],
              ][i];
              const floor = await page
                .locator('.months .cell-' + signs[0] + ', .months .cell-' + signs[1])
                .count();
              const varied = await page.locator('.months .cell-varied').count();
              assert.ok(
                Number.parseInt(total[i], 10) >= floor &&
                  Number.parseInt(total[i], 10) <= floor + varied
              );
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
    console.log('54 study choices across five widths and two languages');
    await page.goto(url + '#studies?lang=zh&study=calendar&item=PLA&slot=1');
    await page.waitForFunction(
      () => document.querySelector('.day-order strong:first-child')?.textContent === '预测'
    );
    assert.equal(await page.locator('#study-choice').inputValue(), 'PLA');
    await click('#lang');
    assert.equal(await textAt('.day-order strong:first-child'), 'Forecasts');
    await page.reload();
    assert.equal(await textAt('.day-order strong:first-child'), 'Forecasts');
    await page.goto(url + '#experiment?lang=zh&limit=2');
    await page.waitForFunction(() => document.querySelector('#gains b')?.textContent === '+550');
    assert.equal(await page.locator('html').getAttribute('lang'), 'zh-CN');
    await page.goto(url + '#top?lang=zh&limit=3');
    await click('.study-downloads');
    await page.waitForURL(url + '#materials?lang=zh&limit=3');
    assert.equal(await page.locator('html').getAttribute('lang'), 'zh-CN');
    await page.waitForFunction(
      () => document.querySelector('#materials')?.getBoundingClientRect().top < window.innerHeight
    );
    await page.goto(url + '#studies?study=workflow&item=pydantic_ai&opening=studio-704');
    await page.waitForFunction(
      () =>
        document.querySelector('.months button[aria-pressed=true]')?.dataset.opening ===
        'studio-704'
    );
    await page.reload();
    assert.equal(await page.locator('#study-choice').inputValue(), 'pydantic_ai');
    assert.equal(
      await page.locator('.months button[aria-pressed=true]').getAttribute('data-opening'),
      'studio-704'
    );
    assert.equal(await page.locator('#workflow-branch').inputValue(), '0000');
    assert.equal(await page.locator('#workflow-pair').inputValue(), 'fr');
    await click('.months button[data-opening="studio-704"] i[data-branch="1011"]');
    assert.equal(await page.locator('#workflow-branch').inputValue(), '1011');
    assert.equal(await page.locator('.months .active-path').getAttribute('data-branch'), '1011');
    assert.ok(page.url().includes('branch=1011'));
    assert.equal(await page.locator('#branch-facts dt').count(), 4);
    assert.match(await textAt('#branch-facts'), /17/);
    assert.match(await textAt('#branch-facts'), /Lowest room fee/);
    assert.match(await textAt('#branch-facts'), /Approval required/);
    assert.match(await textAt('#branch-facts'), /Supplier cancels/);
    for (const [pair, bits] of [
      ['tr', '0011'],
      ['fr', '1111'],
      ['ft', '0001'],
    ]) {
      await page.selectOption('#workflow-pair', pair);
      await page.selectOption('#workflow-branch', bits);
      assert.equal(await page.locator('.months .active-path').getAttribute('data-branch'), bits);
      assert.doesNotMatch(await textAt('#workflow-evidence'), /undefined|NaN|\[object/i);
      assert.ok(page.url().includes('branch=' + bits));
    }
    assert.ok(page.url().includes('pair=ft'));
    await page.reload();
    assert.equal(await page.locator('#workflow-branch').inputValue(), '0001');
    assert.equal(await page.locator('#workflow-pair').inputValue(), 'ft');
    await click('#lang');
    assert.equal(await page.locator('#workflow-branch').inputValue(), '0001');
    assert.equal(await page.locator('#workflow-pair').inputValue(), 'ft');
    assert.equal(
      await page.locator('.months button[aria-pressed=true]').getAttribute('data-opening'),
      'studio-704'
    );
    await page.goto(
      url +
        '#studies?study=workflow&item=smolagents&opening=pickup-701&branch=1234&pair=constructor'
    );
    await page.waitForFunction(
      () => document.querySelector('#study-choice').value === 'smolagents'
    );
    assert.equal(await page.locator('#workflow-branch').inputValue(), '0000');
    assert.equal(await page.locator('#workflow-pair').inputValue(), 'fr');
    await page.goto(url + '#studies?lang=zh&study=recovery&item=inspection&plan=nearest&turn=16');
    await page.waitForSelector('.path-inspector', { state: 'detached' });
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
