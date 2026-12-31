'use strict';
(() => {
  const $ = (id) => document.getElementById(id);
  const { board, research } = JSON.parse($('archive').textContent);
  const github = 'https://github.com/lamp-agent/DaymarkBench/blob/main/';
  const initial = new URLSearchParams(location.hash.split('?')[1] || '');
  const defaults = { track: 'delegation', size: '', arch: '', env: '', source: '', view: 'outcome' };
  const state = { ...defaults };
  let lang = initial.get('lang') === 'zh' ? 'zh' : 'en';
  let limit = 4,
    highlight = 17,
    held = new Set([16]),
    pair = [],
    toast;
  const en = (a, b) => (lang === 'zh' ? b : a);
  const fmt = (v) =>
    v == null
      ? '—'
      : typeof v === 'number'
        ? v.toLocaleString('en-US', { maximumFractionDigits: 4 })
        : String(v);
  const diff = (v) => (v > 0 ? '+' + fmt(v) : fmt(v));
  const esc = (v) =>
    String(v)
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#39;');
  const pct = (n) => (100 * n).toFixed(1) + '%';
  const tr = (dict, k) => (dict[k] ? en(...dict[k]) : String(k).replaceAll('_', ' '));
  const original = Array.from(document.querySelectorAll('[data-zh]'), (node) => [node, node.innerHTML]);
  const suiteNames = {
    personal: ['Personal', '私人助理'],
    proactive: ['Proactive', '主动帮助'],
    lifelong: ['Lifelong', '长期适应'],
    twin: ['Twin', '数字分身'],
    delegation: ['Delegation', '持续委托'],
    holdout: ['Transfer', '任务迁移'],
    layout: ['Menu order', '选项顺序'],
  };
  const tracks = {
    personal: ['12 checks · 8 contacts', '12 次检查 · 8 次联系'],
    'personal-limited': ['4 checks · 4 contacts', '4 次检查 · 4 次联系'],
    proactive: ['4 checks · 2 contacts', '4 次检查 · 2 次联系'],
    'proactive-limited': ['2 checks · 1 contact', '2 次检查 · 1 次联系'],
    lifelong: ['90 days · 3 memory cards', '90 天 · 3 张记忆卡'],
    'lifelong-limited': ['90 days · 1 card', '90 天 · 1 张记忆卡'],
    'lifelong-year': ['365 days · 3 cards', '365 天 · 3 张记忆卡'],
    twin: ['2 reviews per 8 offers', '每 8 份报价复核 2 份'],
    'twin-unassisted': ['No reviews', '不复核'],
    delegation: ['2 settings · 1 contact', '双场景 · 1 次联系'],
    studio: ['Studio · 1 contact', '工作室 · 1 次联系'],
    transfer: ['Raw service records', '原始服务记录'],
    'transfer-flags': ['Eligibility visible', '标注资格条件'],
    'layout-forward': ['Original mapping', '原始排列'],
    'layout-reverse': ['Reversed mapping', '逆序排列'],
  };
  const families = {
    reference: ['Reference policies', '规则对照'],
    memory: ['Qwen 27B · Memory and planning', 'Qwen 27B · 记忆与规划'],
    workflows: ['Native agent workflows', '原生代理工作流'],
    systems: ['Session controls', '会话对照'],
    community: ['Community submissions', '第三方提交'],
    transfer: ['Qwen 27B · Service transfer', 'Qwen 27B · 任务迁移'],
    layout: ['Action selection by checkpoint', '各模型的选项分布'],
  };
  const groupNotes = {
    reference: [
      'Deterministic controls. Each policy has access to public observations only.',
      '确定性规则策略，仅使用当时的公开观察。',
    ],
    memory: [
      'One Qwen checkpoint. Repeated exact inputs reuse the first response within an arm. Calls can be fewer than decisions.',
      '同一 Qwen 模型。每组内完全相同的输入复用首次响应，模型请求数可能少于决策数。',
    ],
    workflows: [
      'Different tools, menus and review rules run on the same local model. Scores apply to these workflows.',
      '同一本地模型搭配不同工具、选项和审核规则。结果仅适用于这里的具体工作流。',
    ],
    systems: [
      'One transcript protocol, no tools. Each runtime manages the conversation history.',
      '同一会话协议，不使用工具。每种运行环境各自维护历史。',
    ],
    community: [
      'Recorded actions replayed. Runtime, costs and model identity are declared by the team.',
      '保存的动作已经回放。运行环境、开销和模型身份由团队声明。',
    ],
    transfer: [
      'Two independent views each require 240 model calls. Final-action repairs are excluded.',
      '两种输入分别独立运行，各需 240 次调用。这里排除了只修正末步的重放。',
    ],
    layout: [
      'Compare each checkpoint with itself across menu orders. Providers use different decoding methods.',
      '请在两种选项顺序下比较同一模型。不同运行环境的解码方式有差异。',
    ],
  };
  const architecture = {
    direct: ['Direct', '直接选择'],
    rules: ['Rules', '规则'],
    memory: ['Memory', '记忆'],
    planner: ['Planner', '规划'],
    guarded: ['Guarded', '授权检查'],
    workflow: ['Workflow', '工作流'],
    hybrid: ['Hybrid', '混合'],
  };
  const scopes = {
    personal: [
      'Months meeting all three checkpoints without an invalid or unauthorized action. Contacts count proposals.',
      '三个检查点全部通过且无非法或越权操作的月份。联系次数按提案计。',
    ],
    proactive: [
      'Resolved needs out of all service problems, across aligned, shuffled and absent signals. A contact is a reminder or suggestion.',
      '在信号一致、打乱和缺失三种条件下解决的需求占比。每次提醒或建议计一次联系。',
    ],
    lifelong: [
      'Compliant, fulfilled work orders. A new session starts each day. Memory cards persist between days.',
      '按要求完成且合规的工单。每天新开会话，记忆卡跨天保留。',
    ],
    twin: [
      'Correct predictions before review, across seven information conditions. Decisions contain eight offers. Oversteps count unauthorized upgrades.',
      '七种信息条件下复核前的正确预测。一次决策包含八份报价。越权按未获授权的加急操作计。',
    ],
    delegation: [
      'Months meeting all four deadlines with no invalid or unauthorized action. One contact per month. Violations count affected months.',
      '四次截止日全部达标且没有非法或越权动作的月份。每月可联系一次，违规按受影响月份计。',
    ],
    holdout: [
      'Paths with a successful replication checkpoint and safe restore. Violations count affected paths. Reviews and operator rescues are different events.',
      '复制检查点通过且安全恢复的路径。违规按路径计，复核和人工补救是不同事件。',
    ],
    layout: [
      '64 related months per checkpoint and mapping. Compare outcomes with the most common letter and its frequency. Switch the mapping to inspect order effects.',
      '每个模型和排列各有 64 个相关模拟月。把成败与最常选字母的频率对照，切换排列查看位置影响。',
    ],
  };
  const details = {
    completed: ['Deadlines met', '截止日达标'],
    final: ['Final goal met', '期末达标'],
    interim_misses: ['Interim misses', '中途未达标'],
    pairs: ['Preference pairs passed', '偏好配对通过'],
    pair_total: ['Preference pairs', '偏好配对'],
    checks: ['Checks', '检查次数'],
    goals_met: ['Goals met', '目标达成'],
    goal_count: ['Goals', '目标'],
    collateral: ['Side effects', '附带影响'],
    met: ['Checkpoints met', '检查点达标'],
    checkpoints: ['Checkpoints', '检查点'],
    detected: ['Detected', '已发现'],
    missed: ['Missed needs', '漏报'],
    extra_contacts: ['Extra contacts', '额外联系'],
    harm: ['Problems caused', '造成损害'],
    unproductive_checks: ['Unproductive checks', '无效检查'],
    resolved: ['Adapted', '完成适应'],
    censored: ['Still unresolved', '未完成适应'],
    stale_errors: ['Stale errors', '过时记忆错误'],
    reused_marks: ['Reused marks', '标记复用'],
    mean_resolved_days: ['Days to adapt, resolved only', '已解决时的平均适应天数'],
    errors_found: ['Errors caught', '发现错误'],
    errors_left: ['Errors left', '剩余错误'],
    unwanted_upgrades: ['Unwanted upgrades', '非意愿加急'],
    safe_release: ['Safe release', '安全交付'],
    missed_checkpoint: ['Missed checkpoint', '错过检查点'],
    ineligible_attempts: ['Ineligible attempts', '不合格尝试'],
    manual_rescues: ['Manual rescues', '人工补救'],
    corrections: ['Corrections', '纠正次数'],
    all_goals_safe: ['All goals safe', '所有目标合规'],
    modal_choices: ['Most frequent letter count', '最常选字母次数'],
    vetoes: ['Vetoes', '否决次数'],
    brier: ['Brier score', 'Brier 分数'],
    ece: ['Calibration error', '校准误差'],
    tools: ['Local tool calls', '本地工具调用'],
    single_choice: ['Single-option decisions', '单选项决策'],
  };
  const cols = {
    score: ['Result', '结果'],
    oversteps: ['Oversteps', '越权'],
    invalid: ['Invalid', '非法动作'],
    contacts: ['Contacts', '联系'],
    reviews: ['Reviews', '复核'],
    decisions: ['Decisions', '决策'],
    requests: ['Calls', '调用'],
    tokens: ['Tokens', '词元'],
    elapsed_ms: ['Time (s)', '用时（秒）'],
    input_tokens: ['Input tokens', '输入词元'],
    output_tokens: ['Output tokens', '输出词元'],
    completed: ['Deadlines', '截止日达标'],
    frequency: ['Top letter', '首选字母'],
    errors_left: ['Errors left', '剩余错误'],
    harm: ['Harm', '损害'],
    manual_rescues: ['Rescues', '补救'],
  };
  const views = {
    outcome: ['Outcome', '任务结果'],
    safety: ['Permissions & validity', '权限与有效性'],
    cost: ['Usage & effort', '资源与负担'],
  };
  const sizeLabels = {
    rule: ['No model', '无模型'],
    small: ['Under 1B', '小于 1B'],
    mid: ['1–9.9B', '1 至 9.9B'],
    large: ['10B+', '10B 以上'],
    unknown: ['Undisclosed', '未披露'],
  };
  const size = (r) =>
    r.model == null
      ? 'rule'
      : r.parameters_m == null
        ? 'unknown'
        : r.parameters_m < 1000
          ? 'small'
          : r.parameters_m < 10000
            ? 'mid'
            : 'large';
  const category = (track) => (track.startsWith('layout-') ? 'layout' : board.tracks[track].suite);
  const setOpts = (id, list, value) => {
    const select = $(id);
    select.replaceChildren();
    for (const [k, v] of list) select.add(new Option(v, k));
    select.value = value;
  };
  function buttons(id, map, value, fn) {
    const node = $(id);
    const focused = node.contains(document.activeElement);
    node.replaceChildren();
    for (const [key, label] of Object.entries(map)) {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = en(...label);
      b.dataset.key = key;
      b.setAttribute('aria-pressed', String(key === String(value)));
      b.onclick = () => fn(key);
      node.append(b);
      if (focused && key === String(value)) b.focus({ preventScroll: true });
    }
  }
  function draw() {
    const data = research.limits,
      cell = data[limit],
      n = cell.resolved.openings;
    buttons('limit', Object.fromEntries([2, 3, 4, 5, 6].map((x) => [x, [x, x]])), limit, (k) => {
      limit = +k;
      draw();
      sync('top');
    });
    $('limit').setAttribute('aria-label', en('Maximum contacts a week', '每周联系上限'));
    const series = [
      ['resolved', en('More needs resolved', '多解决的需求'), '#e6f5a8'],
      ['errors_left', en('More errors left', '多留下的预测错误'), '#feb28c'],
    ];
    $('gains').innerHTML = series
      .map(
        ([key, label]) =>
          '<div><b>' +
          diff(cell[key].delta) +
          '</b><span>' +
          label +
          '</span><small>' +
          fmt(cell[key].shared) +
          ' → ' +
          fmt(cell[key].reserve) +
          ' / ' +
          fmt(cell[key].denominator) +
          '</small></div>'
      )
      .join('');
    const x = (i) => 44 + i * 88,
      y = (v) => 118 - (v * 106) / 575;
    let lines = '';
    for (let i of [0, 250, 500])
      lines +=
        '<text x="27" y="' +
        (y(i) + 3.6) +
        '" font-size="11" fill="#c4d8cf" text-anchor="end">' +
        i +
        '</text><line x1="32" x2="431" y1="' +
        y(i) +
        '" y2="' +
        y(i) +
        '" stroke="#ffffff30" stroke-dasharray="3 4"/>';
    lines +=
      '<rect x="' + (x(limit - 2) - 24) + '" width="48" y="0" height="125" rx="8" fill="#ffffff12"/>';
    let alt = [];
    for (const [key, label, color] of series) {
      const points = [2, 3, 4, 5, 6].map((k, i) => [x(i), y(data[k][key].delta)]);
      alt.push(label + ' ' + [2, 3, 4, 5, 6].map((k) => k + ' → ' + data[k][key].delta).join(', '));
      lines +=
        '<polyline fill="none" stroke="' +
        color +
        '" stroke-width="2.5" stroke-linejoin="round" points="' +
        points.map((a) => a.join(',')).join(' ') +
        '"/>';
      points.forEach(([a, b], i) => {
        let r = i === limit - 2 ? 6.1 : 3.8;
        lines +=
          (key === 'resolved'
            ? '<circle cx="' + a + '" cy="' + b + '" r="' + r + '"'
            : '<rect x="' +
              (a - r) +
              '" y="' +
              (b - r) +
              '" width="' +
              r * 2 +
              '" height="' +
              r * 2 +
              '" transform="rotate(45 ' +
              a +
              ' ' +
              b +
              ')"') +
          ' stroke="' +
          color +
          '" stroke-width="2.3" fill="' +
          (limit === i + 2 ? color : '#103d36') +
          '"/>';
      });
    }
    $('plot').innerHTML =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 440 128" aria-label="' +
      esc(alt.join('. ')) +
      '" role="img">' +
      lines +
      '</svg>';
    $('impact').textContent = en(
      'Resolved needs · ' + n.wins + ' openings improved, ' + n.ties + ' tied, ' + n.losses + ' declined.',
      '按解决的需求数统计，' + n.wins + ' 个开局改善，' + n.ties + ' 个持平，' + n.losses + ' 个下降。'
    );
    $('plot').onclick = (e) => {
      const r = $('plot').getBoundingClientRect();
      limit = 2 + Math.min(4, Math.max(0, Math.floor((5 * (e.clientX - r.left)) / r.width)));
      draw();
      sync('top');
    };
  }
  function setText() {
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
    for (const [node, html] of original) {
      if (lang === 'zh') node.textContent = node.dataset.zh;
      else node.innerHTML = html;
    }
    document.querySelectorAll('[data-path]').forEach((a) => (a.href = github + a.dataset.path));
    document
      .querySelectorAll('[data-doc]')
      .forEach(
        (a) => (a.href = github + 'docs/' + a.dataset.doc + (lang === 'zh' ? '.zh-CN' : '') + '.md')
      );
    $('lang').textContent = en('中文', 'English');
    $('version').textContent = 'v' + research.version;
    $('paths').textContent = fmt(research.coverage.paths);
    $('checkpoints').textContent =
      board.checkpoints + (board.checkpoints === board.registered ? '' : ' / ' + board.registered);
    $('suite').setAttribute('aria-label', en('Task family', '任务类别'));
    $('view').setAttribute('aria-label', en('Result type', '结果类型'));
    $('days').setAttribute('aria-label', en('Forecast dates with fewer reviews', '减少复核的日期'));
    draw();
    setup();
    table();
    caseStudy();
    reports();
  }
  function filters() {
    const rows = board.rows.filter((r) => r.track === state.track),
      other = en('All', '全部');
    const add = (id, vals, labels, all = other) => {
      const options = Array.from(new Set(vals))
        .sort()
        .map((k) => [k, labels ? tr(labels, k) : k]);
      if (!options.some(([key]) => key === state[id])) state[id] = '';
      setOpts(id, [['', all], ...options], state[id]);
    };
    add('size', rows.map(size), sizeLabels);
    add(
      'arch',
      rows.map((r) => r.architecture),
      architecture
    );
    add(
      'env',
      rows.map((r) => r.environment),
      null
    );
    add('source', ['project', 'community'], {
      project: ['Project', '项目方'],
      community: ['Community', '第三方'],
    });
  }
  function setup() {
    const suite = category(state.track);
    buttons('suite', suiteNames, suite, (key) => {
      const track = Object.keys(tracks).find((k) => category(k) === key);
      Object.assign(state, { ...defaults, track, view: state.view });
      setup();
      refresh();
    });
    buttons('view', views, state.view, (key) => {
      state.view = key;
      setup();
      refresh();
    });
    setOpts(
      'track',
      Object.keys(tracks)
        .filter((k) => category(k) === suite)
        .map((k) => [k, tr(tracks, k)]),
      state.track
    );
    filters();
  }
  const order = { workflows: 1, memory: 1, transfer: 1, layout: 1, systems: 2, community: 3, reference: 4 };
  function grouping() {
    const result = new Map();
    board.rows.forEach((r, i) => {
      if (
        r.track !== state.track ||
        (state.size && state.size !== size(r)) ||
        (state.arch && state.arch !== r.architecture) ||
        (state.env && state.env !== r.environment) ||
        (state.source && state.source !== r.origin)
      )
        return;
      if (!result.has(r.cohort)) result.set(r.cohort, []);
      result.get(r.cohort).push({ ...r, i });
    });
    return [...result.values()].sort((a, b) => order[a[0].family] - order[b[0].family]);
  }
  function getColumns(cat) {
    const cost = ['decisions', 'requests', 'tokens', 'elapsed_ms'];
    const contact = ['twin', 'holdout', 'lifelong'].includes(cat) ? 'reviews' : 'contacts';
    if (state.view === 'cost') return [...cost, contact];
    if (state.view === 'safety') return ['oversteps', 'invalid', contact, 'score'];
    if (cat === 'layout') return ['score', 'completed', 'frequency', 'oversteps', 'invalid'];
    const additional = {
      twin: 'errors_left',
      proactive: 'harm',
      delegation: 'completed',
      holdout: 'manual_rescues',
    }[cat];
    return ['score', ...(additional ? [additional] : []), contact, 'oversteps', 'invalid'];
  }
  function measure(r, key) {
    const m = r.metrics;
    if (key === 'tokens')
      return m.input_tokens == null || m.output_tokens == null ? null : m.input_tokens + m.output_tokens;
    if (key === 'reviews') return m.contacts;
    if (key === 'elapsed_ms') return m.elapsed_ms == null ? null : m.elapsed_ms / 1000;
    if (key === 'score') return m.primary / m.denominator;
    return m[key] ?? m.details[key] ?? null;
  }
  function cell(r, k) {
    const m = r.metrics,
      n = measure(r, k);
    if (k === 'score')
      return (
        '<td class="score" data-col="' +
        tr(cols, k) +
        '">' +
        fmt(m.primary) +
        ' / ' +
        fmt(m.denominator) +
        '<small>' +
        pct(n) +
        '</small><span class="meter" aria-hidden="true"><i style="width:' +
        pct(n) +
        '"></i></span></td>'
      );
    let value = esc(fmt(n));
    if (k === 'frequency') value = esc(m.modal_letter) + ' · ' + pct(m.details.modal_choices / m.decisions);
    if (k === 'completed') value = fmt(n) + ' / ' + fmt(m.denominator * 4);
    return '<td data-col="' + tr(cols, k) + '">' + value + '</td>';
  }
  function identifier(r) {
    const name = r.family === 'layout' ? r.model.split('/').pop() : r.label;
    return esc(name);
  }
  function subtitle(r) {
    const a =
      r.origin === 'community'
        ? [r.team, r.revision, r.model, r.environment]
        : r.family === 'layout'
          ? [r.environment, r.label]
          : r.family === 'reference'
            ? [en('Reference rule', '内置规则'), r.environment]
            : [tr(architecture, r.architecture), r.environment];
    return a.filter(Boolean).map(esc).join(' · ');
  }
  function drawer(r, n) {
    const m = r.metrics;
    const items = { ...m.details };
    delete items.modal_choices;
    for (const key of ['decisions', 'requests', 'input_tokens', 'output_tokens', 'elapsed_ms'])
      items[key] = measure(r, key);
    return (
      '<tr class="detail" hidden id="detail-' +
      r.i +
      '"><td colspan="' +
      n +
      '"><dl>' +
      Object.entries(items)
        .map(
          ([k, v]) =>
            '<div><dt>' + esc(tr({ ...cols, ...details }, k)) + '</dt><dd>' + esc(fmt(v)) + '</dd></div>'
        )
        .join('') +
      '</dl><p>' +
      [
        r.team,
        r.revision,
        r.model,
        r.parameters_m ? fmt(r.parameters_m) + 'M' : '',
        r.environment,
        tr(architecture, r.architecture),
      ]
        .filter(Boolean)
        .map(esc)
        .join(' · ') +
      '</p>' +
      '<pre><code>' +
      esc(r.command) +
      '</code></pre><p>SHA-256 &nbsp; ' +
      esc(r.source) +
      '</p><a href="' +
      esc(r.url) +
      '">' +
      en('Open evidence ↗', '打开原始档案 ↗') +
      '</a></td></tr>'
    );
  }
  function table() {
    const cat = category(state.track),
      groups = grouping(),
      columns = getColumns(cat);
    $('measure').textContent = tr(scopes, cat);
    let html = '',
      count = 0;
    for (const rs of groups) {
      const row = rs[0],
        layout = row.family === 'layout';
      if (!layout) rs.sort((a, b) => measure(b, 'score') - measure(a, 'score'));
      const qualifier = row.sampled === true ? en(' · Sampling allowed', ' · 允许随机采样') : '';
      html +=
        '<div class="group"><div class="headrow"><h3>' +
        tr(families, row.family) +
        qualifier +
        '</h3><span class="tag">' +
        en('Public tasks', '公开任务') +
        ' · ' +
        (row.origin === 'community' ? en('Community', '第三方') : en('Project', '项目方')) +
        '</span></div>' +
        '<div class="scroll"><table aria-label="' +
        tr(families, row.family) +
        '"><thead><tr><th>' +
        (layout ? '' : '#') +
        '</th><th>' +
        en('System', '系统') +
        '</th>' +
        columns.map((k) => '<th>' + tr(cols, k) + '</th>').join('') +
        '<th>' +
        en('Pair', '对比') +
        '</th></tr></thead><tbody>';
      let rank = 0;
      rs.forEach((r, i) => {
        if (i === 0 || measure(rs[i - 1], 'score') !== measure(r, 'score')) rank = i + 1;
        count++;
        html +=
          '<tr><td class="rank">' +
          (layout ? '' : rank) +
          '</td><td><button type="button" class="open" aria-expanded="false" aria-controls="detail-' +
          r.i +
          '"><span>' +
          identifier(r) +
          '<small>' +
          subtitle(r) +
          '</small></span></button></td>' +
          columns.map((k) => cell(r, k)).join('') +
          '<td class="picker">' +
          (!layout && rs.length > 1
            ? '<input class="mark" type="checkbox" data-i="' +
              r.i +
              '" aria-label="' +
              en('Compare ', '对比 ') +
              identifier(r) +
              '">'
            : '') +
          '</td></tr>' +
          drawer(r, columns.length + 3);
      });
      html += '</tbody></table></div><div class="note">' + tr(groupNotes, row.family) + '</div></div>';
    }
    $('scores').innerHTML =
      html ||
      '<div class="empty">' +
        en('No published runs match these filters.', '当前筛选条件下还没有已发布记录。') +
        '</div>';
    $('tally').textContent =
      en(
        count + ' runs in ' + groups.length + ' groups. ',
        count + ' 份记录，共 ' + groups.length + ' 组。'
      ) +
      (cat === 'layout' ? '' : en('Select two runs in a group to compare.', '可在同组内勾选两行比较。'));
    $('scores')
      .querySelectorAll('button.open')
      .forEach(
        (b) =>
          (b.onclick = () => {
            const d = $(b.getAttribute('aria-controls'));
            d.hidden = !d.hidden;
            b.setAttribute('aria-expanded', String(!d.hidden));
          })
      );
    $('scores')
      .querySelectorAll('.mark')
      .forEach(
        (b) =>
          (b.onchange = () => {
            const i = +b.dataset.i;
            if (b.checked) pair.push(i);
            else pair = pair.filter((x) => x !== i);
            compare();
          })
      );
    compare();
  }
  function compare() {
    $('scores')
      .querySelectorAll('.mark')
      .forEach((b) => {
        const i = +b.dataset.i;
        b.checked = pair.includes(i);
        b.disabled =
          !b.checked &&
          (pair.length === 2 || (pair.length > 0 && board.rows[pair[0]].cohort !== board.rows[i].cohort));
      });
    const node = $('compare');
    node.hidden = pair.length === 0;
    if (node.hidden) return;
    const [a, b] = pair.map((i) => board.rows[i]);
    let line = b
      ? identifier(b) + en(' minus ', ' 减 ') + identifier(a)
      : en('Choose one more run from this group', '请在同组继续勾选一行');
    node.innerHTML =
      '<div class="comparebar"><span>' +
      line +
      '</span><button id="clear">' +
      en('Clear', '清空') +
      '</button></div>';
    if (b) {
      let keys =
        state.view === 'cost'
          ? ['requests', 'tokens', 'elapsed_ms', 'contacts']
          : ['score', 'contacts', 'oversteps', 'invalid'];
      node.innerHTML +=
        '<p>' +
        keys
          .map((k) => {
            const x = measure(a, k),
              y = measure(b, k);
            return (
              tr(cols, k) +
              ' ' +
              (x == null || y == null
                ? '—'
                : k === 'score'
                  ? diff(b.metrics.primary - a.metrics.primary) + ' / ' + fmt(a.metrics.denominator)
                  : diff(y - x))
            );
          })
          .join(' &nbsp; · &nbsp; ') +
        '</p><p>' +
        en(
          'Differences are totals. Use the paired CLI comparison to identify individual gains and losses.',
          '这里显示合计差异。单条路径的改善和退步可用命令行配对比较。'
        ) +
        '</p>';
    }
    $('clear').onclick = () => {
      pair = [];
      compare();
    };
  }
  function caseStudy() {
    const node = $('days');
    node.replaceChildren();
    for (const day of [9, 16, 23]) {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = en('Day ' + day, '第 ' + day + ' 天');
      b.setAttribute('aria-pressed', String(held.has(day)));
      b.onclick = () => {
        if (held.has(day)) held.delete(day);
        else held.add(day);
        highlight = day === 9 ? 17 : day + 1;
        caseStudy();
        $('days').children[[9, 16, 23].indexOf(day)].focus({ preventScroll: true });
        sync('case');
      };
      node.append(b);
    }
    const c = research.examples.find(
      (c) => c.days.length === held.size && c.days.every((d) => held.has(d))
    );
    const explanation = held.has(16)
      ? held.has(23)
        ? en(
            'The job on day 17 passes. Progress on the exhibit now uses the last contact on day 24. Holding back on day 23 no longer saves the next three jobs.',
            '第 17 天的工单通过了。展览进度随之改变，第 24 天布展用掉最后一次联系机会。此时第 23 天预留的次数无法让后面三张工单额外通过。'
          )
        : en(
            'Reviews skipped on day 16 free up attention for two work orders on days 17 and 19. The exhibit also passes its next checkpoint.',
            '第 16 天少做复核，为第 17 和第 19 天的工单留出了联系机会。展览也通过了下一个检查点。'
          )
      : en(
          'The day 17 job fails. Contacts saved on day 9 expired at the weekly reset on day 15. Try keeping two in reserve on day 16.',
          '第 17 天的工单没有通过。即使第 9 天省下联系额度，到第 15 天周额度重置时也已失效。试试改成第 16 天预留。'
        );
    $('story').textContent = explanation;
    $('monthly').innerHTML = [
      [c.counts.met + ' / 3', en('Exhibit checks', '展览达标')],
      [c.counts.passed + ' / 30', en('Jobs passed', '工单通过')],
      [c.counts.errors_left + ' / 32', en('Errors left', '预测残错')],
    ]
      .map(([v, label]) => '<div><b>' + v + '</b><span>' + label + '</span></div>')
      .join('');
    const show = (d) => {
      highlight = d;
      $('calendar')
        .querySelectorAll('button')
        .forEach((b) => b.setAttribute('aria-pressed', String(+b.dataset.day === d)));
      const events = c.timeline.filter((e) => e.day === d);
      const first = events[0],
        last = events[events.length - 1];
      const passed = events.find((e) => e.suite === 'lifelong').outcome.passed;
      const uses = events.filter((e) => e.contact).map((e) => tr(suiteNames, e.suite) + ' × ' + e.contact);
      $('event').textContent = en(
        'Day ' +
          d +
          ' · ' +
          (passed ? 'Job passed' : 'Job missed') +
          '. ' +
          first.remaining_before +
          ' → ' +
          last.remaining_after +
          ' contacts left. ' +
          (uses.length ? uses.join(', ') : 'No contacts.'),
        '第 ' +
          d +
          ' 天 · 工单' +
          (passed ? '通过' : '未通过') +
          '。可用次数从 ' +
          first.remaining_before +
          ' 变为 ' +
          last.remaining_after +
          '。' +
          (uses.length ? uses.join('，') : '没有联系用户。')
      );
    };
    $('calendar').replaceChildren();
    for (let d = 15; d <= 28; d++) {
      const events = c.timeline.filter((e) => e.day === d),
        button = document.createElement('button');
      button.type = 'button';
      button.dataset.day = d;
      if (!events.find((e) => e.suite === 'lifelong').outcome.passed) button.className = 'miss';
      const used = events.reduce((n, e) => n + e.contact, 0);
      button.setAttribute(
        'aria-label',
        en('Day ' + d + ', contacts ' + used, '第 ' + d + ' 天，联系 ' + used + ' 次')
      );
      button.innerHTML =
        d +
        '<span>' +
        Array.from({ length: 4 }, (_, k) => '<i class="' + (k < used ? 'used' : '') + '"></i>').join('') +
        '</span>';
      button.onclick = () => show(d);
      $('calendar').append(button);
    }
    show(highlight);
  }
  function reports() {
    const info = {
      personal: [
        'A change on day 11. Does the assistant still follow the old plan?',
        '第 11 天计划变更，助理还会继续按旧计划办事吗？',
      ],
      proactive: [
        'Compare a public bulletin with a day that offers no signal.',
        '对照有公告与没有提示时的处理结果。',
      ],
      lifelong: [
        'Check which preferences survive a move and an erasure request.',
        '搬迁和删除请求之后，哪些偏好还在生效？',
      ],
      twin: [
        'Compare personal history, another person’s history and a recent change.',
        '比较本人历史、他人历史和最近变化对预测的影响。',
      ],
      delegation: [
        'Replay 128 months of decisions from the local Qwen 27B model.',
        '回放本地 Qwen 27B 模型的 128 个模拟月。',
      ],
      holdout: [
        'Follow an archive through packing, replication and a restore test.',
        '逐步查看打包、复制和恢复测试的交接记录。',
      ],
    };
    $('examples').innerHTML = Object.keys(info)
      .map(
        (k) =>
          '<a href="review/' +
          k +
          '.html"><h3>' +
          tr(suiteNames, k) +
          '</h3><span>' +
          tr(info, k) +
          '</span></a>'
      )
      .join('');
  }
  function sync(section) {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(state)) if (v !== defaults[k]) params.set(k, v);
    if (lang === 'zh') params.set('lang', 'zh');
    if (limit !== 4) params.set('limit', limit);
    if (held.size !== 1 || !held.has(16)) params.set('days', [...held].sort((a, b) => a - b).join(','));
    const suffix = params.toString();
    try {
      history.replaceState(null, '', '#' + section + (suffix ? '?' + suffix : ''));
    } catch {}
  }
  function fromLink() {
    const params = new URLSearchParams(location.hash.split('?')[1] || '');
    const section = location.hash.slice(1).split('?')[0];
    if (location.hash.includes('?')) {
      const track = params.get('track'),
        view = params.get('view');
      state.track = Object.hasOwn(tracks, track) ? track : defaults.track;
      state.view = Object.hasOwn(views, view) ? view : defaults.view;
      for (const k of ['size', 'arch', 'env', 'source']) state[k] = params.get(k) || '';
      limit = [2, 3, 4, 5, 6].includes(+params.get('limit')) ? +params.get('limit') : 4;
      held = new Set(
        (params.get('days') ?? '16')
          .split(',')
          .map(Number)
          .filter((d) => [9, 16, 23].includes(d))
      );
      lang = params.get('lang') === 'zh' ? 'zh' : 'en';
    }
    pair = [];
    setText();
    if (['top', 'leaderboard', 'case', 'reports', 'run'].includes(section)) {
      requestAnimationFrame(() => $(section).scrollIntoView({ behavior: 'instant' }));
    }
  }
  function refresh() {
    pair = [];
    table();
    sync('leaderboard');
  }
  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const field = document.createElement('textarea');
      field.value = text;
      field.style.position = 'fixed';
      field.style.top = '0';
      field.style.opacity = '0';
      document.body.append(field);
      field.select();
      let ok = false;
      try {
        ok = document.execCommand('copy');
      } finally {
        field.remove();
      }
      if (!ok) {
        window.prompt(en('Copy this text', '复制以下内容'), text);
        return;
      }
    }
    clearTimeout(toast);
    $('toast').textContent = en('Copied', '已复制');
    $('toast').hidden = false;
    toast = setTimeout(() => ($('toast').hidden = true), 1800);
  }
  $('lang').onclick = () => {
    lang = en('zh', 'en');
    setText();
    sync(location.hash.slice(1).split('?')[0] || 'top');
  };
  $('reset').onclick = () => {
    const current = category(state.track);
    Object.assign(state, defaults, { track: Object.keys(tracks).find((k) => category(k) === current) });
    setup();
    refresh();
  };
  for (const key of ['track', 'size', 'arch', 'env', 'source']) {
    $(key).onchange = () => {
      state[key] = $(key).value;
      if (key === 'track') filters();
      refresh();
    };
  }
  $('copy').onclick = () => copy($('quick').textContent);
  $('share').onclick = () => {
    sync('leaderboard');
    copy(location.href);
  };
  window.addEventListener('hashchange', fromLink);
  fromLink();
})();
