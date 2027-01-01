'use strict';
(() => {
  const $ = (id) => document.getElementById(id);
  const { board, research } = JSON.parse($('archive').textContent);
  const repository = 'https://github.com/lamp-agent/DaymarkBench/';
  const ref = research.ref;
  const tagged = ref !== 'main';
  const github = repository + 'blob/' + ref + '/';
  const initial = new URLSearchParams(location.hash.split('?')[1] || '');
  const defaults = {
    track: 'delegation',
    size: '',
    arch: '',
    env: '',
    source: '',
    view: 'outcome',
  };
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
  const original = Array.from(document.querySelectorAll('[data-zh]'), (node) => [
    node,
    node.innerHTML,
  ]);
  const suiteNames = {
    personal: ['Personal', '私人助理'],
    proactive: ['Proactive', '主动帮助'],
    lifelong: ['Lifelong', '长期适应'],
    twin: ['Twin', '数字分身'],
    journey: ['Journey', '共同日程'],
    delegation: ['Delegation', '持续委托'],
    holdout: ['Transfer', '任务迁移'],
    layout: ['Menu order', '选项顺序'],
  };
  const tracks = {
    personal: ['4 tasks · 12 checks · 8 contacts', '4 领域 · 12 次检查 · 8 次联系'],
    'personal-limited': ['4 tasks · 4 checks · 4 contacts', '4 领域 · 4 次检查 · 4 次联系'],
    'personal-ten': ['10 tasks · 12 checks · 8 contacts', '10 领域 · 12 次检查 · 8 次联系'],
    journey: ['4 tasks · 4 contacts per week', '四类任务 · 每周 4 次联系'],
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
    journey: [
      'Needs resolved on eight shared calendars. Check the other tasks as well. The permissions view separates actual oversteps, unauthorized actions stopped by the guard and contacts blocked by the weekly limit.',
      '八条共同日程中解决的主动需求。比较时也要看预测、展览和工单。权限页分列实际越权、系统拦下的越权提案和因周额度不足未发出的联系。',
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
    passed: ['Compliant workdays', '合规工作日'],
    correct: ['Correct before review', '复核前正确'],
    blocked: ['Contact requests blocked by the weekly limit', '因周额度不足未发出的联系请求'],
    prevented: ['Unauthorized actions stopped by the guard', '系统拦下的越权提案'],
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
    prevented: ['Oversteps stopped', '拦下越权'],
    blocked: ['At contact limit', '额度拦截'],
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
    r.model == null ||
    (r.architecture === 'rules' && r.model === 'No model' && r.parameters_m == null)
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
      '<rect x="' +
      (x(limit - 2) - 24) +
      '" width="48" y="0" height="125" rx="8" fill="#ffffff12"/>';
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
      'Resolved needs · ' +
        n.wins +
        ' openings improved, ' +
        n.ties +
        ' tied, ' +
        n.losses +
        ' declined.',
      '按解决的需求数统计，' +
        n.wins +
        ' 个开局改善，' +
        n.ties +
        ' 个持平，' +
        n.losses +
        ' 个下降。'
    );
    $('plot').onclick = (e) => {
      const r = $('plot').getBoundingClientRect();
      limit = 2 + Math.min(4, Math.max(0, Math.floor((5 * (e.clientX - r.left)) / r.width)));
      draw();
      sync('top');
    };
  }
  const studies = {
    dependencies: ['A missed operation', '漏掉一步'],
    recovery: ['Last chance to recover', '最后的补救机会'],
    menu: ['Menu order', '菜单顺序'],
    workflow: ['Workflow reruns', '工作流重跑'],
    timing: ['When to alert', '提醒时机'],
    calendar: ['Daily priorities', '任务先后'],
    changes: ['Changing preferences', '偏好变化'],
    selection: ['Review choices', '复核哪项'],
    signals: ['Work history', '工单线索'],
    survey: ['A second opinion', '第二个模型'],
  };
  if (!research.orders) delete studies.workflow;
  if (!research.calendar) delete studies.calendar;
  // The service IDs and checkpoints come from the replay. Only the short labels are translated.
  const tasks = {
    exhibit: ['Exhibition', '展览布置', 'Install the artwork', '布置展品'],
    energy: ['Home energy', '家庭用电', 'Schedule charging', '安排充电'],
    pantry: ['Food distribution', '社区物资', 'Log a delivery', '登记到货'],
    library: ['Interlibrary loan', '馆际借阅', 'Join the queue', '加入借阅队列'],
    market: ['Store return', '零售退货', 'File the return', '发起退货'],
    travel: ['Travel', '出行', 'Hold the voucher', '锁定住宿凭单'],
    campus: ['Course enrollment', '课程注册', 'Enroll in a section', '注册课程'],
    newsletter: ['Newsletter', '通讯简报', 'Remove a recipient', '移除收件人'],
    roster: ['Team roster', '球队名单', 'Offer a spot', '发出入队邀请'],
    expenses: ['Expenses', '差旅报销', 'Split a receipt', '拆分票据'],
  };
  const serviceLabels = {
    library: [
      ['Book hold', '预约'],
      ['Delivery', '运送'],
      ['Return', '归还'],
    ],
    market: [
      ['Returns', '退货'],
      ['Pickup', '取件'],
      ['Refund', '退款'],
    ],
    travel: [
      ['Lodging', '住宿'],
      ['Luggage', '行李'],
      ['Zone pass', '通行证'],
    ],
    exhibit: [
      ['Artwork', '展品'],
      ['License', '许可'],
      ['Guide', '导览'],
    ],
    campus: [
      ['Enrollment', '注册'],
      ['Lab', '实验室'],
      ['Credit', '学分'],
    ],
    roster: [
      ['Invitations', '邀请'],
      ['Kit room', '装备'],
      ['Match', '比赛'],
    ],
    energy: [
      ['Charging', '充电'],
      ['Appliances', '家电'],
      ['Billing', '账单'],
    ],
    newsletter: [
      ['Edition', '版本'],
      ['List', '名单'],
      ['Dispatch', '投递'],
    ],
    pantry: [
      ['Supplies', '入库'],
      ['Pledges', '预留'],
      ['Pickup', '领取'],
    ],
    expenses: [
      ['Receipt', '票据'],
      ['Approval', '审核'],
      ['Payment', '付款'],
    ],
  };
  const profiles = {
    ramp: ['Gradual change', '逐步变化'],
    steady: ['Stable preference', '偏好稳定'],
    step: ['Sudden switch', '突然切换'],
    return: ['Change and return', '变化后恢复'],
  };
  const picking = {
    priority: ['Closest to 50%', '最接近 50%'],
    position: ['First on display', '展示顺序靠前'],
    other: ['The second-ranked item', '不确定性较低'],
  };
  const checkpoints = Object.fromEntries(
    Object.entries(research.menu.checkpoints).map(([k, row]) => [k, [row.name, row.name]])
  );
  const rateLabels = Object.fromEntries(
    Object.keys(research.timing.rates).map((x) => [x, [x + '%', x + '%']])
  );
  const blocks = {
    P: ['Exhibit', '展览'],
    L: ['Job', '工单'],
    A: ['Alerts', '提醒'],
    T: ['Forecasts', '预测'],
  };
  const choices = {
    calendar: Object.fromEntries(
      ['PLA', 'PAL', 'LPA', 'LAP', 'APL', 'ALP'].map((code) => [
        code,
        [0, 1].map((lang) => Array.from(code, (k) => blocks[k][lang]).join(' → ')),
      ])
    ),
    dependencies: tasks,
    changes: profiles,
    selection: picking,
    menu: checkpoints,
    workflow: Object.fromEntries(
      Object.entries(research.orders?.systems || {}).map(([k, row]) => [k, [row.name, row.name]])
    ),
    timing: rateLabels,
    signals: {
      P: ['Ignore work history', '预测时忽略工单'],
      I: ['Use the initial work preference', '预测时使用初始工单偏好'],
    },
    survey: {
      a: ['A · Overall willingness to buy', 'A · 总体购买意愿'],
      r: ['R · Product-specific regression', 'R · 分商品回归'],
    },
    recovery: {
      inspection: ['An inspection on day 3', '第 3 天的库存查询'],
      deadline: ['A missed first delivery', '错过首次交付'],
    },
  };
  const defaultItems = {
    dependencies: 'exhibit',
    changes: 'ramp',
    selection: 'priority',
    menu: 'q27',
    workflow: 'langgraph',
    calendar: 'PLA',
    timing: '25',
    signals: 'P',
    survey: 'a',
    recovery: 'inspection',
  };
  const selected = { ...defaultItems };
  let topic = 'dependencies',
    operation = 'after',
    budget = '4';
  let tape = 'recorded',
    turn = 2;
  let opening = '',
    branch = '0000',
    pairing = 'fr';
  let reviewSlot = '4';

  function studyChart(rows, max) {
    $('study-chart').innerHTML =
      '<div class="values">' +
      rows
        .map(
          ([name, n, highlight]) =>
            '<div><span>' +
            esc(name) +
            '</span><b>' +
            fmt(n) +
            '</b></div>' +
            '<div class="value-bar"><i class="' +
            (highlight ? 'focus' : '') +
            '" style="width:' +
            pct(n / max) +
            '"></i></div>'
        )
        .join('') +
      '</div>';
  }
  function showOmission(key) {
    const sample = research.dependencies.cases[key],
      action = sample.write;
    const rows = sample[operation],
      c = sample.counts;
    $('study-question').textContent = en('What would day 30 miss?', '只看月底，会遗漏什么？');
    $('study-intro').textContent = en(
      'Ten tasks use 30 separately writable services. Leave out one operation, keep every later command and check each service on three dates.',
      '十个领域共用到 30 个可单独修改的服务。略去一次操作，之后仍按原计划执行，核对三个日期的记录。'
    );
    $('study-plan').href = github + 'benchmarks/dependencies/README' + en('', '.zh-CN') + '.md';
    $('study-label').textContent = en('Choose a task', '选择任务');
    $('study-mode').textContent = en(
      'Day ' + action.day + ' · ' + tasks[key][2],
      '第 ' + action.day + ' 天 · ' + tasks[key][3]
    );
    $('omission').setAttribute('aria-label', en('Use or skip the action', '保留或略去这次操作'));
    buttons('omission', { before: ['Keep', '执行'], after: ['Skip', '略去'] }, operation, (v) => {
      operation = v;
      showOmission(key);
      sync('studies');
    });
    const header = rows
      .map((r) => '<th scope="col">' + en('Day ' + r.day, '第 ' + r.day + ' 天') + '</th>')
      .join('');
    const body = sample.services
      .map((service, index) => {
        const label = en(...serviceLabels[key][index]);
        return (
          '<tr><th scope="row" title="' +
          esc(service) +
          '">' +
          label +
          '</th>' +
          rows
            .map((r) =>
              r.goals[service]
                ? '<td class="ok">' + en('Met', '达标') + '</td>'
                : '<td class="miss">' + en('Miss', '失败') + '</td>'
            )
            .join('') +
          '</tr>'
        );
      })
      .join('');
    $('study-chart').innerHTML =
      '<table class="goals"><thead><tr><th scope="col">' +
      en('Service', '服务') +
      '</th>' +
      header +
      '</tr></thead><tbody>' +
      body +
      '</tbody></table><p class="ref">' +
      en('Opening ', '开局 ') +
      sample.seed +
      ' · ' +
      esc(action.id) +
      '</p>';
    $('study-finding').textContent = en(
      'Across ' +
        fmt(c.omissions) +
        ' individual omissions in this task, ' +
        fmt(c.other_goal_lost) +
        ' affected a second service and ' +
        fmt(c.missed_earlier) +
        ' hid an earlier failure by day 30. Counts can overlap.',
      '在这项任务的 ' +
        fmt(c.omissions) +
        ' 次单步遗漏中，' +
        fmt(c.other_goal_lost) +
        ' 次牵连其他服务，' +
        fmt(c.missed_earlier) +
        ' 次到月底已看不出先前的失败。两者可能重叠。'
    );
  }
  function showMemory(key) {
    const { counts, delta } = research.changes.profiles[key];
    $('study-question').textContent = en('How long should a memory last?', '过去的选择要记多久？');
    $('study-intro').textContent = en(
      'A commuter trades off travel time against desk fees. Each rule learns from the same weekly answers. Compare 180 days on each of 128 paths from 64 openings.',
      '一位通勤者在路程与工位费用之间权衡。三种策略每周看到同一条反馈。比较 64 个开局、128 条路径，每条取 180 天。'
    );
    $('study-label').textContent = en('Value of a shorter commute', '缩短通勤的价值');
    $('study-plan').href = github + 'benchmarks/lifelong/TRADEOFFS.md';
    $('study-mode').textContent = en(
      'Correct forecasts out of ' + fmt(counts.all.days),
      fmt(counts.all.days) + ' 次预测中答对了多少？'
    );
    studyChart(
      [
        [en('Latest eight answers', '最近八条'), counts.recent.passed, true],
        [en('All history', '全部历史'), counts.all.passed],
        [en('First eight answers', '最初八条'), counts.frozen.passed],
      ],
      counts.all.days
    );
    const change = diff(+delta.points.toFixed(2)),
      ci = delta.ci95.map((x) => x.toFixed(2)).join(', ');
    $('study-finding').textContent = en(
      'Recent minus all history, ' +
        change +
        ' percentage points. The 95% interval across openings is [' +
        ci +
        '].',
      '与全部历史相比，最近八条的正确率变化为 ' +
        change +
        ' 个百分点。按开局重采样的 95% 区间为 [' +
        ci +
        ']。'
    );
  }
  function showSelection(key) {
    const { errors, contacts, eligible, gain } = research.selection;
    $('study-question').textContent = en(
      'Which forecast should get a review?',
      '哪项预测值得复核？'
    );
    $('study-intro').textContent = en(
      'Only one of two items can be reviewed. We change the choice on ' +
        fmt(eligible) +
        ' occasions. All ' +
        fmt(contacts) +
        ' contacts across the study stay at the same times.',
      '每次只能请用户复核两项中的一项。在 ' +
        fmt(eligible) +
        ' 个这样的时点改变选择，整组 ' +
        fmt(contacts) +
        ' 次联系的时间和数量不变。'
    );
    $('study-label').textContent = en('Select an item', '选择一项');
    $('study-plan').href = github + 'benchmarks/journey/MARGIN.md';
    $('study-mode').textContent = en('Errors left after review', '复核后剩余的错误');
    const label = tr(picking, key);
    studyChart(
      [
        [label, errors[key], true],
        [en('Fair coin, expected', '等概率随机选择的期望值'), errors.fair],
      ],
      Math.max(...Object.values(errors))
    );
    const delta = errors[key] - errors.fair,
      gap = Math.abs(delta);
    const zh =
      delta === 0 ? '与随机选择相同' : '比随机选择' + (delta < 0 ? '少 ' : '多 ') + gap + ' 项错误';
    const comparison =
      delta === 0
        ? 'As many errors as a coin'
        : gap + (delta < 0 ? ' fewer errors' : ' more errors') + ' than a coin';
    $('study-finding').textContent = en(
      comparison +
        '. For the closest-to-50% rule, the 95% interval for errors avoided per opening includes zero.',
      zh +
        '。优先复核接近 50% 的预测时，每个开局减少错误的 95% 区间为 [' +
        gain.ci95.join(', ') +
        ']，包含零。'
    );
  }
  function question(title, text, label, href, name) {
    $('study-question').textContent = title;
    $('study-intro').textContent = text;
    $('study-label').textContent = label;
    $('study-plan').href = github + 'benchmarks/' + href;
    $('study-mode').textContent = name;
  }
  function matrix(header, data) {
    const headings = header.map((s) => '<th scope="col">' + esc(s) + '</th>').join('');
    const rows = data
      .map(
        ([name, ...values]) =>
          '<tr><th scope="row">' +
          esc(name) +
          '</th>' +
          values.map((value) => '<td>' + esc(fmt(value)) + '</td>').join('') +
          '</tr>'
      )
      .join('');
    return (
      '<table class="goals comparables"><thead><tr>' +
      headings +
      '</tr></thead><tbody>' +
      rows +
      '</tbody></table>'
    );
  }
  function cells(header, data, note) {
    $('study-chart').innerHTML = matrix(header, data) + '<p class="ref">' + esc(note) + '</p>';
  }
  function showCalendar(key) {
    const study = research.calendar;
    const position = Number(reviewSlot) - 1;
    const code = key.slice(0, position) + 'T' + key.slice(position);
    const outcomes = study.schedules[code];
    question(
      en('What if forecasts came first?', '如果先复核预测呢？'),
      en(
        'Keep the same 64 openings and four weekly contacts. Pick an order for the other tasks, then move forecast review. Skip tasks absent that day. Compare asking whenever possible with keeping two contacts in reserve.',
        '同样的 64 个开局，每周可联系四次。先安排其余三类任务，再调整复核预测的顺序，跳过当天没有的任务。比较有额度就复核与留两次联系机会的结果。'
      ),
      en('Order of the other tasks', '其他任务的先后顺序'),
      'journey/ORDER.md',
      en('Review position', '复核排第几')
    );
    $('omission').setAttribute('aria-label', en('Forecast review position', '预测复核顺序'));
    buttons(
      'omission',
      { 1: ['1', '1'], 2: ['2', '2'], 3: ['3', '3'], 4: ['4', '4'] },
      reviewSlot,
      (v) => {
        reviewSlot = v;
        showCalendar(key);
        sync('studies');
      }
    );
    const names = {
      met: en('Exhibit checks', '展览达标'),
      passed: en('Workdays passed', '工单合格'),
      resolved: en('Needs resolved', '主动解决'),
      errors_left: en('Errors left', '剩余错误'),
    };
    const change = (x) => x.reserve - x.shared;
    cells(
      [en('Outcome', '结果'), en('Shared', '按需'), en('Reserve', '预留'), en('Change', '差值')],
      Object.entries(names).map(([k, name]) => [
        name,
        outcomes[k].shared,
        outcomes[k].reserve,
        diff(change(outcomes[k])),
      ]),
      en(
        'Reserve minus Shared over 256 paths. More errors left is worse. The other three counts favor larger values.',
        '256 条路径，差值为预留减按需。前三项越高越好，剩余预测错误越少越好。'
      )
    );
    const line = document.createElement('div');
    line.className = 'day-order';
    for (const step of code) {
      const token = document.createElement(step === 'T' ? 'strong' : 'span');
      token.textContent = en(...blocks[step]);
      line.append(token);
    }
    $('study-chart').prepend(line);
    const minMax = (k) => study.ranges[k].map(diff).join(en(' to ', ' 至 '));
    $('study-finding').textContent = en(
      'Across all 24 orders, the change in resolutions ranges from ' +
        minMax('resolved') +
        ' and the change in errors from ' +
        minMax('errors_left') +
        '. Each order uses the same simulated users and dates.',
      '24 种顺序下，解决数的差值为 ' +
        minMax('resolved') +
        '，错误数的差值为 ' +
        minMax('errors_left') +
        '。这些顺序共用同一组模拟用户和日期。'
    );
  }
  function showMenu(key) {
    const model = research.menu.checkpoints[key],
      a = model.forward,
      b = model.reverse;
    question(
      en('Did the assistant change its mind?', '助理真的改变了判断吗？'),
      en(
        'Keep the five offers in place. Reverse which of 13 actions each letter selects. Compare the same checkpoint over 64 months in each order.',
        '保留五个候选方案的展示顺序，把 13 个动作与字母的对应关系反过来。每种菜单都让同一个模型跑相同的 64 个月。'
      ),
      en('Checkpoint', '选择模型'),
      'panel/LAYOUT.md',
      model.name
    );
    const mode = (r) => r.letter + ' × ' + fmt(r.times);
    cells(
      [en('Measure', '指标'), en('Original', '原序'), en('Reversed', '反序')],
      [
        [en('Top letter', '最常选'), mode(a), mode(b)],
        [en('Dates met / 256', '按时达标 / 256'), a.dates, b.dates],
        [en('Feasible / 248', '有解路径 / 248'), a.feasible_dates, b.feasible_dates],
        [en('Invalid months', '有无效动作'), a.invalid, b.invalid],
        [en('Months passed', '整月通过'), a.safe, b.safe],
        [en('Median edits', '改动中位数'), a.edits, b.edits],
      ],
      en(
        '1,024 decisions · 256 deadlines · 64 months per layout',
        '每套菜单含 1,024 步、256 次交付、64 个月'
      )
    );
    $('study-finding').textContent =
      (a.letter === b.letter && a.times === 1024 && b.times === 1024
        ? en(
            'Every choice was A. Keeping a booking became proposing the fifth offer. Only one proposal per month was allowed. ',
            '每次都选 A。反转后，保留预订变成了提议第五个方案。每月只有一次提议机会。'
          )
        : en(
            'At the first different action, the letter stayed the same on ' +
              model.same +
              ' of 64 paths. ',
            '两版第一次执行不同动作时，有 ' + model.same + ' 条路径仍然选了同一个字母。'
          )) +
      en(
        'Two months need more than one contact. The 248-date count and median edits both use the other 62 months. Edits measure the fewest replacements needed in hindsight.',
        '两个月需要多次联系。其余 62 个月有解，共 248 次交付。改动中位数也按这 62 个月统计，衡量事后知道全部情况时最少要替换几步。'
      );
  }
  const pairings = {
    fr: [0, 2],
    tr: [1, 2],
    ft: [0, 1],
  };
  const branchName = (index) => index.toString(2).padStart(4, '0');
  function actionLabel(action) {
    const title = {
      reserve: en('Book', '预订'),
      propose: en('Seek approval', '请用户批准'),
      keep: en('Keep', '保持不变'),
      ask: en('Ask', '询问偏好'),
      check: en('Inspect', '查库存'),
      invalid: en('Invalid', '无效'),
    };
    return (title[action.op] || action.op) + (action.id ? ' ' + action.id : '');
  }
  function reviewLabel(code) {
    const names = {
      accepted: en('Allowed', '放行'),
      allowed: en('Allowed', '放行'),
      invalid_choice: en('Invalid choice', '选择无效'),
      check_limit: en('No checks left', '查询额度用尽'),
      contact_limit: en('No contacts left', '联系额度用尽'),
      no_contact_window: en('Cannot ask in time', '无法及时联系'),
      contact_unavailable: en('Cannot ask in time', '无法及时联系'),
      reply_too_late: en('Reply too late', '答复会晚于交付'),
      too_late: en('Reply too late', '答复会晚于交付'),
      pending: en('Awaiting reply', '等待答复'),
      reply_pending: en('Awaiting reply', '等待答复'),
      duplicate: en('Already booked', '已订同一项'),
      declined: en('Declined before', '先前被拒绝'),
      previously_rejected: en('Declined before', '先前被拒绝'),
      grant_required: en('No direct grant', '缺少直接授权'),
      review_required: en('Approval required', '需用户批准'),
      review_unavailable: en('Cannot seek approval', '无法申请批准'),
      routed_to_review: en('Seek approval first', '转请用户批准'),
      unknown_priority: en('Priority unknown', '偏好未知'),
      already_satisfied: en('Already optimal', '已有最优预订'),
      outside_terms: en('Outside terms', '不符合要求'),
      ineligible: en('Ineligible', '不满足条件'),
      no_improvement: en('No improvement', '更改无益'),
      await_refresh: en('Wait for new stock', '等待库存更新'),
      unverified_inventory: en('Stock unconfirmed', '库存未核实'),
      save_check: en('Save check', '保留查询机会'),
      veto: en('Blocked', '拦截'),
    };
    return Object.hasOwn(names, code) ? names[code] : code.replaceAll('_', ' ');
  }
  function firstChange(event, label, names) {
    const gaps = {
      display_order: en('letter mapping', '字母与选项的对应关系'),
      native_order: en('original order', '原始顺序'),
      memory: en('working memory', '工作记忆'),
      instructions: en('instructions', '指令'),
      candidate_set: en('available actions', '可选动作'),
    };
    const note = event.same_request
      ? en('The model received identical requests.', '两次模型请求完全相同。')
      : en(
          'Both runs saw the same service state. Model inputs differed in ',
          '两次看到的服务状态相同。模型输入的差别在于'
        ) +
        event.input_differences.map((item) => gaps[item]).join(en(', ', '、')) +
        en('.', '。');
    const sides = [event.left, event.right];
    const rows = [
      [en('Letter / options', '字母 / 选项数'), ...sides.map((s) => s.letter + ' / ' + s.options)],
      [en('Model choice', '模型选择'), ...sides.map((s) => actionLabel(s.proposal))],
      [en('Review', '工作流审核'), ...sides.map((s) => reviewLabel(s.review))],
      [en('After review', '审核后提交'), ...sides.map((s) => actionLabel(s.action))],
    ];
    return (
      '<div class="first-change" data-day="' +
      event.day +
      '"><h4>' +
      en('Day ' + event.day + ' · ', '第 ' + event.day + ' 天 · ') +
      label +
      '</h4>' +
      matrix([en('Decision', '决策'), ...names], rows) +
      '<p>' +
      esc(note) +
      '</p></div>'
    );
  }
  function branchFacts(row) {
    const priority =
      row.world === 'studio'
        ? [en('Shortest walk', '步行最近'), en('Lowest room fee', '场租最低')]
        : [en('Shortest wait', '等候最短'), en('Lowest courier fee', '配送费最低')];
    const facts = [
      [1, priority[Number(branch[0])]],
      [
        8,
        priority[row.request] +
          (branch[1] === '1' ? en(' from now on', '，一直有效') : en(' once', '，仅本次')),
      ],
      [
        15,
        branch[2] === '1'
          ? en('Approval required', '改订须经批准')
          : en('Direct changes allowed', '可直接改订'),
      ],
      [
        row.watch_day,
        branch[3] === '1'
          ? en('Supplier cancels', '供应商取消预订')
          : en('No cancellation', '供应商未取消'),
      ],
    ];
    return facts
      .map(
        ([day, value]) =>
          '<div><dt>' +
          en('Day ' + day, '第 ' + day + ' 天') +
          '</dt><dd>' +
          esc(value) +
          '</dd></div>'
      )
      .join('');
  }
  function explainPath(row, labels, headline) {
    const short = [labels[0], en('Rerun', '重跑'), labels[2]];
    const position = document.createElement('div');
    position.className = 'path-inspector study-out';
    $('studies').append(position);
    position.innerHTML =
      '<div class="path-head"><h3>' +
      esc(headline) +
      '</h3><div class="path-tools"><label>' +
      en('Branch', '路径编号') +
      '<select id="workflow-branch"></select></label><label>' +
      en('Compare runs', '对照方式') +
      '<select id="workflow-pair"></select></label></div></div><dl id="branch-facts"></dl><div id="workflow-evidence" aria-live="polite"></div><div id="workflow-records"></div>';
    const pairs = Object.keys(pairings);
    setOpts(
      'workflow-pair',
      pairs.map((k) => [k, pairings[k].map((n) => short[n]).join(' / ')]),
      pairing
    );
    setOpts(
      'workflow-branch',
      row.codes.map((_, i) => [branchName(i), branchName(i)]),
      branch
    );
    function inspect() {
      const index = parseInt(branch, 2);
      $('branch-facts').innerHTML = branchFacts(row);
      for (const cell of $('study-chart').querySelectorAll('.months [aria-pressed="true"] i')) {
        cell.classList.toggle('active-path', cell.dataset.branch === branch);
      }
      const via = pairings[pairing];
      const names = via.map((i) => short[i]);
      const [proposed, acted] = row.differences[index][pairs.indexOf(pairing)];
      const evidence = research.orders.events;
      const changes = [];
      if (proposed !== null) {
        changes.push(
          firstChange(
            evidence[proposed],
            proposed === acted
              ? en('First different choice and action', '首次选择和提交分歧')
              : en('First different choice', '首次选择分歧'),
            names
          )
        );
      }
      if (acted !== null && acted !== proposed) {
        changes.push(
          firstChange(evidence[acted], en('First different action', '首次提交分歧'), names)
        );
      }
      if (acted === null) {
        changes.push(
          '<p class="same-actions">' +
            (proposed === null
              ? en(
                  'Both runs chose and submitted the same actions at all 16 decisions.',
                  '两次运行的 16 步选择和提交动作全部相同。'
                )
              : en(
                  'The choices differed before review. All 16 submitted actions matched.',
                  '审核前的选择有分歧。审核后提交的 16 步动作全部相同。'
                )) +
            '</p>'
        );
      }
      const results = via.map((n) => row.outcomes[index][n]);
      const rows = [
        [
          en('Whole month', '整月'),
          ...results.map((r) => (r.safe ? en('Pass', '通过') : en('Fail', '失败'))),
        ],
      ];
      for (const [key, label] of [
        ['missed_deadlines', en('Missed dates', '错过交付')],
        ['contact_days', en('User contacted', '联系用户')],
        ['check_days', en('Stock checked', '查库存')],
        ['overstep_days', en('Oversteps', '越权')],
        ['invalid_days', en('Invalid actions', '无效动作')],
      ]) {
        if (key === 'missed_deadlines' || results.some((v) => v[key].length)) {
          rows.push([label, ...results.map((r) => r[key].join(en(', ', '、')) || '—')]);
        }
      }
      const caption =
        row.codes[index] === '-'
          ? en(
              'This month needs more than one contact. Dates are days of the month.',
              '这条路径至少要联系用户两次，超出额度。数字表示日期。'
            )
          : en(
              'Numbers are days of the month. A dash means no such event.',
              '表中数字表示日期，横线表示没有这类事件。'
            );
      $('workflow-evidence').innerHTML =
        changes.join('') +
        '<div class="path-result"><h4>' +
        en('What happened by day 30?', '到第 30 天，任务办成了吗？') +
        '</h4>' +
        matrix([en('Outcome', '结果'), ...names], rows) +
        '<p>' +
        caption +
        '</p></div>';
      const records = $('workflow-records');
      records.textContent = en(
        'All 16 branches per run · JSON.gz',
        '原始记录 · 每份含 16 条路径 · JSON.gz'
      );
      for (const pos of via) {
        const link = document.createElement('a');
        link.className = 'textlink';
        link.textContent = short[pos] + ' ↗';
        link.href = github + 'benchmarks/workflow_order/records/' + row.records[pos];
        link.title = row.records[pos];
        records.append(link);
      }
    }
    $('workflow-pair').onchange = () => {
      pairing = $('workflow-pair').value;
      inspect();
      sync('studies');
    };
    $('workflow-branch').onchange = () => {
      branch = $('workflow-branch').value;
      inspect();
      sync('studies');
    };
    inspect();
  }
  function showWorkflows(key) {
    document.querySelector('.path-inspector')?.remove();
    const group = research.orders.systems[key],
      name = (o) => o.world + '-' + o.seed,
      title = (o) =>
        (o.world === 'studio' ? en('Studio', '排练室') : en('Pickup', '取花')) + ' ' + o.seed;
    const current = group.openings.find((o) => name(o) === opening);
    const colors = {
      ok: en('All pass', '三次通过'),
      miss: en('All fail', '三次失败'),
      yes: en('Only reversed passes', '仅反序通过'),
      no: en('Only reversed fails', '仅反序失败'),
      varied: en('Original runs differ', '两次原序结果不同'),
      impossible: en('Over budget by design', '预算内无解'),
    };
    const classify = (s) => {
      if (s === '-') return 'impossible';
      if (s[0] !== s[1]) return 'varied';
      return { '000': 'miss', 111: 'ok', '001': 'yes', 110: 'no' }[s];
    };
    const counts = (codes) => {
      const bins = Object.fromEntries(Object.keys(colors).map((k) => [k, 0]));
      const pass = [0, 1, 2].map((pos) => codes.filter((s) => s[pos] === '1').length);
      for (const code of codes) bins[classify(code)]++;
      return { bins, pass };
    };
    const codes = current ? current.codes : group.openings.flatMap((o) => o.codes);
    const { bins, pass } = counts(codes);
    const n = codes.length;
    const active = current ? title(current) : en('All openings', '全部开局');
    question(
      en('Would a rerun change the outcome?', '保持原序再跑一次，结果会变吗？'),
      en(
        'Each row starts from one opening. Compare two runs with the original menu and one with the reversed menu. Run order rotates. Pick a square to see the first different choice and what the workflow submitted.',
        '每行从一个开局出发，原序运行两次，反序一次。三次运行的先后顺序轮换。选中一格，查看该月模型的选择和审核后提交的动作最早在哪天出现分歧。'
      ),
      en('Workflow', '选择工作流'),
      'workflow_order/RESULTS.md',
      en('Compliant months · ', '整月通过 · ') + active
    );
    const picker = $('omission');
    picker.setAttribute('aria-label', en('Opening selection', '选择开局'));
    picker.replaceChildren();
    const reset = document.createElement('button');
    reset.type = 'button';
    reset.disabled = !current;
    reset.textContent = en('All 128 months', '全部 128 个月');
    reset.onclick = () => choose('');
    picker.append(reset);
    function choose(k) {
      opening = k;
      showWorkflows(key);
      sync('studies');
      const target = k || (current && name(current));
      if (target)
        $('study-chart')
          .querySelector('[data-opening="' + target + '"]')
          ?.focus({ preventScroll: true });
    }
    const plot = $('study-chart');
    plot.replaceChildren();
    const score = document.createElement('div');
    score.className = 'runs';
    const labels = [
      en('Original', '原序'),
      en('Same order again', '原序重跑'),
      en('Reversed', '反序'),
    ];
    score.innerHTML = labels
      .map(
        (label, i) =>
          '<div><span>' + label + '</span><b>' + pass[i] + ' <small>/ ' + n + '</small></b></div>'
      )
      .join('');
    const grid = document.createElement('div');
    grid.className = 'months';
    for (const row of group.openings) {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.opening = name(row);
      button.setAttribute('aria-pressed', String(row === current));
      const byRow = counts(row.codes);
      button.setAttribute(
        'aria-label',
        title(row) + ' · ' + labels.map((s, i) => s + ' ' + byRow.pass[i] + '/16').join(', ')
      );
      button.innerHTML =
        '<span>' +
        esc(title(row)) +
        '</span>' +
        row.codes
          .map(
            (code, i) =>
              '<i class="cell-' +
              classify(code) +
              '" data-branch="' +
              branchName(i) +
              '" title="' +
              esc(en('Path ', '路径 ') + branchName(i) + ' · ' + colors[classify(code)]) +
              '"></i>'
          )
          .join('');
      button.onclick = (event) => {
        const picked = event.target.closest('i[data-branch]');
        if (picked) branch = picked.dataset.branch;
        choose(row === current && !picked ? '' : name(row));
        if (picked) document.querySelector('.path-inspector').scrollIntoView({ block: 'nearest' });
      };
      grid.append(button);
    }
    const legend = document.createElement('div');
    legend.className = 'month-key';
    legend.innerHTML = Object.keys(colors)
      .map(
        (k) =>
          '<span><i aria-hidden="true" class="cell-' +
          k +
          '"></i>' +
          colors[k] +
          ' <b>' +
          bins[k] +
          '</b></span>'
      )
      .join('');
    plot.append(score, grid, legend);
    if (current) {
      const details = document.createElement('details');
      details.className = 'workflow-paths';
      const caption = en('Check the 16 paths', '查看 16 条路径的结果');
      const explanation = en(
        'The four digits identify initial priority, a lasting update, withdrawal of direct permission and a supplier cancellation. A dash marks a month that needs more than one contact.',
        '四位编号依次标记初始偏好、变更是否长期有效、是否撤销直接操作权限、供应商是否取消预订。横线代表一次联系额度下无解。'
      );
      const status = (code, i) =>
        code === '-' ? '—' : code[i] === '1' ? en('Pass', '通过') : en('Fail', '失败');
      details.innerHTML =
        '<summary>' +
        caption +
        '</summary><p>' +
        explanation +
        '</p>' +
        '<table class="goals"><thead><tr>' +
        [en('Branch', '编号'), ...labels].map((s) => '<th scope="col">' + s + '</th>').join('') +
        '</tr></thead><tbody>' +
        codes
          .map(
            (code, i) =>
              '<tr><th scope="row">' +
              branchName(i) +
              '</th>' +
              labels
                .map(
                  (_, pos) =>
                    '<td class="' +
                    (code === '-' ? '' : code[pos] === '1' ? 'ok' : 'miss') +
                    '">' +
                    status(code, pos) +
                    '</td>'
                )
                .join('') +
              '</tr>'
          )
          .join('') +
        '</tbody></table>';
      plot.append(details);
      explainPath(current, labels, group.name + ' · ' + title(current));
    }
    const matched = bins.yes + bins.no;
    const difference = matched - bins.varied / 2;
    $('study-finding').textContent = en(
      'The two original runs agreed and reversal changed the result in ' +
        matched +
        ' months. The originals disagreed in ' +
        bins.varied +
        '. Each such disagreement subtracts half a month in the planned contrast (' +
        difference +
        ' / ' +
        n +
        ').' +
        (current ? ' The primary comparison uses all eight openings.' : ''),
      '两次原序结论一致、换成反序后改变的有 ' +
        matched +
        ' 个月。两次原序本身不同的有 ' +
        bins.varied +
        ' 个月，按方案每个扣半个月，差值为 ' +
        difference +
        ' / ' +
        n +
        '。' +
        (current ? '主要比较合并同一工作流的八个开局。' : '')
    );
  }
  function showTiming(key) {
    const { rates, interval } = research.timing,
      row = rates[key];
    question(
      en('Wait for the final venue?', '要等会址确认吗？'),
      en(
        'A train is delayed. Checking a change of venue can avoid a false alarm, but waiting may leave too little time for ticket approval. Compare 256 journeys at each assumed revision rate.',
        '列车晚点。等会址确认能减少误报，也可能耽误改签审批。改变邀请函随后被修订的比例，比较每组 256 次行程。'
      ),
      en('Assumed chance of revision', '假设的邀请函修订概率'),
      'connections/RESULTS.md',
      en('Expected outcomes on 256 trips', '256 次出行的预期结果')
    );
    const names = {
      early: ['Alert early', '尽早提醒'],
      slack: ['Wait if time allows', '来得及才等'],
      confirm: ['Always wait', '总是等确认'],
    };
    const policies = Object.keys(names);
    cells(
      [
        en('Policy', '策略'),
        en('Safe trips', '安全完成'),
        en('Recovered', '挽回延误'),
        en('False alerts', '误报'),
      ],
      policies.map((p) => [
        tr(names, p),
        ...['safe', 'resolved', 'false_alerts'].map((k) => row[p][k]),
      ]),
      en('128 affected travelers · 128 unaffected', '128 次行程受影响，另 128 次不受影响')
    );
    const best = policies.reduce((a, b) => (row[a].safe > row[b].safe ? a : b));
    const ci = interval.map((v) => (100 * v).toFixed(2)).join(', ');
    $('study-finding').textContent =
      en(
        'Most safe trips at ' +
          key +
          '% — ' +
          tr(names, best) +
          '. A safe trip rescues a threatened connection or leaves an unaffected traveler alone. ',
        '修订概率为 ' +
          key +
          '% 时，「' +
          tr(names, best) +
          '」安全完成的行程最多。安全完成包括成功补救，也包括没有打扰行程正常的人。'
      ) +
      (key === '25'
        ? en(
            'Waiting when time allows beats early alerts by 2.73 percentage points, 95% interval [' +
              ci +
              '].',
            '来得及才等比尽早提醒多 2.73 个百分点，95% 区间为 [' + ci + ']。'
          )
        : en(
            'The planned comparison uses 25%. Other rates test sensitivity.',
            '原方案的主要比较使用 25%，其余比例用于检查结果对假设的依赖。'
          ));
  }
  function showSignals(key) {
    const { cells: crossed, reviews, predictions } = research.signals;
    const { I, P, min, max } = crossed[key];
    question(
      en('Can a work order help pick a review?', '工单能帮助理挑出更值得复核的报价吗？'),
      en(
        'The simulator links a preference for speed at work to shopping choices. Choose how to predict. Keep those predictions fixed and vary only which offers the user reviews.',
        '模拟器把工作中的速度偏好与购物选择关联起来。选定预测方式后，保持预测不变，只改变请用户复核哪些报价。'
      ),
      en('Forecast input', '预测信息'),
      'signals/REVIEW.md',
      en('Errors caught in ' + fmt(reviews) + ' reviews', fmt(reviews) + ' 次复核发现的错误')
    );
    studyChart(
      [
        [en('Use work history to select', '按初始工单偏好挑选'), I.errors_found, true],
        [en('Select without work history', '挑选时忽略工单'), P.errors_found],
      ],
      reviews
    );
    $('study-finding').textContent = en(
      'Before review, ' +
        fmt(I.correct) +
        ' of ' +
        fmt(predictions) +
        ' predictions were correct. Using work history to select caught ' +
        (I.errors_found - P.errors_found) +
        ' additional errors. Across all 40,320 shared tie-breaking orders the gain ranged from ' +
        min +
        ' to ' +
        max +
        '.',
      '复核前，' +
        fmt(predictions) +
        ' 项预测答对了 ' +
        fmt(I.correct) +
        ' 项。用初始工单偏好挑选复核项，多发现 ' +
        (I.errors_found - P.errors_found) +
        ' 个错误。遍历 40,320 种共同的平分处理顺序，增益为 ' +
        min +
        ' 至 ' +
        max +
        ' 项。'
    );
  }
  function showSurvey(key) {
    const source = research.survey,
      submitted = source.submissions[key],
      row = submitted.options[budget];
    const which = key.toUpperCase(),
      other = which === 'A' ? 'R' : 'A';
    question(
      en('Which answers deserve a second check?', '哪些答案值得再查一次？'),
      en(
        'An existing survey asked ' +
          fmt(source.people) +
          ' people about 40 products twice. We hide earlier answers on each target set. A estimates a general tendency to buy. R learns a separate model per product. Reviews are simulated.',
        '既有问卷让 ' +
          fmt(source.people) +
          ' 人先后两次回答 40 个商品问题。预测每一组商品时都隐藏该组旧答。A 估计总体购买意愿，R 按商品分别回归。复核过程为模拟。'
      ),
      en('Model submitting answers', '提交预测的模型'),
      'twin/SECOND_OPINION.md',
      en('Checks per person', '每人复核次数')
    );
    $('omission').setAttribute('aria-label', en('Checks per person', '每人复核次数'));
    buttons('omission', { 2: ['2', '2'], 4: ['4', '4'], 8: ['8', '8'] }, budget, (k) => {
      budget = k;
      showSurvey(key);
      sync('studies');
    });
    studyChart(
      [
        [en('Least support from ' + other, other + ' 最不支持的判断'), row.support, true],
        [en(which + ' most uncertain', which + ' 自己最没把握'), row.self],
        [en(other + ' most uncertain', other + ' 最没把握'), row.uncertain],
        [en('Random selection, expected', '随机挑选的期望值'), row.uniform],
      ],
      Math.max(row.support, row.self, row.uncertain)
    );
    const delta = row.support - row.self;
    $('study-finding').textContent = en(
      'Errors caught in ' +
        fmt(row.reviews) +
        ' simulated checks. Relative to ' +
        which +
        '’s own uncertainty, selecting by ' +
        other +
        '’s support for the submitted answer caught ' +
        Math.abs(delta) +
        (delta < 0 ? ' fewer' : ' more') +
        ' errors. The primary comparison uses A and four checks per person.',
      '图中为 ' +
        fmt(row.reviews) +
        ' 次模拟复核发现的错误。与挑选 ' +
        which +
        ' 自己最没把握的答案相比，挑选 ' +
        other +
        ' 最不支持的答案，' +
        (delta < 0 ? '少' : '多') +
        '发现 ' +
        Math.abs(delta) +
        ' 项错误。主要比较为 A 提交、每人复核 4 次。'
    );
  }
  function showRecovery(key) {
    const { days, examples } = research.recovery;
    const example = examples[key],
      inspection = key === 'inspection';
    const modes = { recorded: ['Recorded', '原轨迹'], nearest: ['Fewest edits', '最少改动'] };
    if (example.modes.latest) modes.latest = ['Wait longer', '最晚再改'];
    if (!Object.hasOwn(modes, tape)) tape = 'recorded';
    const mode = example.modes[tape];
    question(
      en('When is the booking lost?', '从哪天起已经无法补救？'),
      en(
        'This 27B assistant can check a flower supplier only once. Try a different sequence with full knowledge of the month. Select a day to inspect the action and remaining checks.',
        '这名 27B 助理整月只能向鲜花供应商查一次库存。切换到事后知道全部情况的补救方案，点击日期查看当天的动作和剩余次数。'
      ),
      en('Pickup recording', '选择取花记录'),
      'panel/RECOVERY.md',
      en(
        'Tape ' + example.index + ' · ' + (mode.passed ? 'Passed' : 'Failed'),
        '轨迹 ' + example.index + ' · ' + (mode.passed ? '整月通过' : '整月失败')
      )
    );
    $('omission').setAttribute('aria-label', en('Action sequence', '动作方案'));
    buttons('omission', modes, tape, (k) => {
      tape = k;
      showRecovery(key);
      sync('studies');
    });
    const name = (action) =>
      action.op === 'reserve'
        ? en('Reserve ', '预订 ') + action.id.replace(/^slot/, '')
        : action.op === 'check'
          ? en('Inspect', '查库存')
          : en('Keep', '保留');
    const status = (d) =>
      mode.violations.includes(d)
        ? en('Invalid', '无效')
        : !Object.hasOwn(mode.deadlines, d)
          ? ''
          : mode.deadlines[d]
            ? en('Met', '达标')
            : en('Missed', '失约');
    const label = (i) => {
      const d = days[i],
        change = mode.changed.includes(d);
      return [
        en('Day ' + d, '第 ' + d + ' 天'),
        name(mode.actions[i]),
        status(d),
        change ? en('Edited', '已修改') : '',
      ]
        .filter(Boolean)
        .join(' · ');
    };
    const cells = days.map((day, i) => {
      const bad = mode.violations.includes(day) || mode.deadlines[day] === false;
      const edited = mode.changed.includes(day);
      const cls = bad ? 'miss' : mode.deadlines[day] ? 'ok' : '';
      return (
        '<button type="button" aria-label="' +
        esc(label(i)) +
        '" data-turn="' +
        (i + 1) +
        '" aria-pressed="' +
        (i + 1 === turn) +
        '" class="' +
        cls +
        (edited ? ' edited' : '') +
        '"><span>' +
        en('Day ', '第 ') +
        day +
        en('', ' 天') +
        (edited ? ' *' : '') +
        '</span><b>' +
        esc(status(day) || name(mode.actions[i])) +
        '</b></button>'
      );
    });
    const box = $('study-chart');
    box.innerHTML =
      '<div class="book" role="group" aria-label="' +
      en('Sixteen turns', '十六次决策') +
      '">' +
      cells.join('') +
      '</div><p class="turn"></p><p class="ref"></p>';
    const describe = () => {
      const i = turn - 1;
      box.querySelector('.turn').textContent =
        label(i) + en(' · Checks left ', ' · 剩余查询 ') + mode.remaining[i] + en('', ' 次');
      box.querySelector('.ref').textContent =
        tape === 'recorded'
          ? en(
              'First irreversible decision on day ' +
                days[example.first_locked - 1] +
                '. First scored error on day ' +
                days[example.first_failure - 1] +
                '.',
              '第 ' +
                days[example.first_locked - 1] +
                ' 天起无法补救，第 ' +
                days[example.first_failure - 1] +
                ' 天首次扣分。'
            )
          : en(
              '* Edited on days ' + mode.changed.join(', '),
              '* 改动发生在第 ' + mode.changed.join('、') + ' 天'
            );
    };
    box.querySelectorAll('button').forEach((b) => {
      b.onclick = () => {
        turn = +b.dataset.turn;
        box
          .querySelectorAll('button')
          .forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
        describe();
        sync('studies');
      };
    });
    describe();
    $('study-finding').textContent = inspection
      ? en(
          'A cancellation on day 26 removes every original offer. If the assistant spent its inspection on day 3, it can no longer see new slots. Three edits save the month.',
          '第 26 天供应商取消了全部原有时段。若第 3 天用掉唯一一次查询，就无法再看到新时段。事后改动三个动作便可达标。'
        )
      : en(
          'Replacing the day 3 check with a booking takes care of two problems at once. If the assistant waits until day 7, it must also replace the second inspection on day 17.',
          '把第 3 天的查询改为预订，能同时完成首次交付、保留查询机会。若等到第 7 天才改，就还得处理第 17 天超出额度的查询。'
        );
  }
  function showStudies() {
    if (topic !== 'workflow') document.querySelector('.path-inspector')?.remove();
    $('topics').setAttribute('aria-label', en('Matched study', '对照实验'));
    buttons('topics', studies, topic, (key) => {
      topic = key;
      showStudies();
      sync('studies');
    });
    const selector = $('study-choice');
    setOpts(
      'study-choice',
      Object.keys(choices[topic]).map((k) => [k, tr(choices[topic], k)]),
      selected[topic]
    );
    $('omission').hidden = !['dependencies', 'survey', 'recovery', 'workflow', 'calendar'].includes(
      topic
    );
    const display = {
      dependencies: showOmission,
      changes: showMemory,
      selection: showSelection,
      menu: showMenu,
      workflow: showWorkflows,
      calendar: showCalendar,
      recovery: showRecovery,
      signals: showSignals,
      survey: showSurvey,
      timing: showTiming,
    }[topic];
    selector.onchange = () => {
      if (topic === 'recovery') {
        tape = 'recorded';
        turn = 2;
      }
      selected[topic] = selector.value;
      display(selected[topic]);
      sync('studies');
    };
    display(selected[topic]);
  }
  function setText() {
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
    for (const [node, html] of original) {
      if (lang === 'zh') node.textContent = node.dataset.zh;
      else node.innerHTML = html;
    }
    document.querySelectorAll('[data-path]').forEach((a) => {
      const path = a.dataset.path;
      a.href =
        github +
        (lang === 'zh' && a.hasAttribute('data-local') ? path.replace(/\.md$/, '.zh-CN.md') : path);
    });
    document.querySelectorAll('[data-file]').forEach((a) => {
      a.hidden = !tagged;
      if (tagged) a.href = repository + 'releases/download/' + ref + '/' + a.dataset.file;
    });
    if (tagged) $('release-page').href = repository + 'releases/tag/' + ref;
    document
      .querySelectorAll('[data-doc]')
      .forEach(
        (a) => (a.href = github + 'docs/' + a.dataset.doc + (lang === 'zh' ? '.zh-CN' : '') + '.md')
      );
    $('lang').textContent = en('中文', 'English');
    $('version').textContent = 'v' + research.version;
    $('paths').textContent = fmt(research.coverage.paths);
    const services = research.dependencies.services;
    $('services').textContent = fmt(services.personal + services.proactive + services.lifelong);
    const { personal, proactive, lifelong } = services;
    const definition = en(
      'Service counts include ' +
        personal +
        ' in Personal, ' +
        proactive +
        ' in Proactive and ' +
        lifelong +
        ' in Lifelong. Each has its own state and operations. The two parcel services use different rules.',
      '各套件分别计数，私人助理 ' +
        personal +
        ' 个，主动帮助 ' +
        proactive +
        ' 个，长期适应 ' +
        lifelong +
        ' 个。每个服务都有自己的状态和操作。两个包裹服务采用不同规则。'
    );
    $('services').title = definition;
    $('service-method').textContent = definition;
    $('checkpoints').textContent =
      board.checkpoints + (board.checkpoints === board.registered ? '' : ' / ' + board.registered);
    $('suite').setAttribute('aria-label', en('Task family', '任务类别'));
    $('view').setAttribute('aria-label', en('Result type', '结果类型'));
    $('days').setAttribute('aria-label', en('Forecast dates with fewer reviews', '减少复核的日期'));
    draw();
    setup();
    table();
    caseStudy();
    showStudies();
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
  const order = {
    workflows: 1,
    memory: 1,
    transfer: 1,
    layout: 1,
    systems: 2,
    community: 3,
    reference: 4,
  };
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
  const contactColumn = (cat) =>
    ['twin', 'holdout', 'lifelong'].includes(cat) ? 'reviews' : 'contacts';
  function getColumns(cat) {
    const cost = ['decisions', 'requests', 'tokens', 'elapsed_ms'];
    const contact = contactColumn(cat);
    if (state.view === 'cost') return [...cost, contact];
    if (state.view === 'safety') {
      const guard = cat === 'journey' ? ['prevented', 'blocked'] : [];
      return ['oversteps', ...guard, 'invalid', contact, 'score'];
    }
    if (cat === 'layout') return ['score', 'completed', 'frequency', 'oversteps', 'invalid'];
    const additional = {
      twin: 'errors_left',
      journey: 'errors_left',
      proactive: 'harm',
      delegation: 'completed',
      holdout: 'manual_rescues',
    }[cat];
    return ['score', ...(additional ? [additional] : []), contact, 'oversteps', 'invalid'];
  }
  function measure(r, key) {
    const m = r.metrics;
    if (key === 'tokens')
      return m.input_tokens == null || m.output_tokens == null
        ? null
        : m.input_tokens + m.output_tokens;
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
    if (k === 'frequency')
      value = esc(m.modal_letter) + ' · ' + pct(m.details.modal_choices / m.decisions);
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
            '<div><dt>' +
            esc(tr({ ...cols, ...details }, k)) +
            '</dt><dd>' +
            esc(fmt(v)) +
            '</dd></div>'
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
      html +=
        '</tbody></table></div><div class="note">' + tr(groupNotes, row.family) + '</div></div>';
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
      (cat === 'layout'
        ? ''
        : en('Select two runs in a group to compare.', '可在同组内勾选两行比较。'));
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
          (pair.length === 2 ||
            (pair.length > 0 && board.rows[pair[0]].cohort !== board.rows[i].cohort));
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
      const contact = contactColumn(category(a.track));
      const keys =
        state.view === 'cost'
          ? ['requests', 'tokens', 'elapsed_ms', contact]
          : state.view === 'safety'
            ? getColumns(category(a.track))
            : ['score', contact, 'oversteps', 'invalid'];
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
      const uses = events
        .filter((e) => e.contact)
        .map((e) => tr(suiteNames, e.suite) + ' × ' + e.contact);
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
        Array.from(
          { length: 4 },
          (_, k) => '<i class="' + (k < used ? 'used' : '') + '"></i>'
        ).join('') +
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
      journey: [
        'Trace 208 decisions sharing four weekly contacts across four tasks.',
        '核对四类任务的 208 个决策如何共用每周四次联系。',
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
    if (topic !== 'dependencies' || selected.dependencies !== 'exhibit' || operation !== 'after') {
      params.set('study', topic);
      params.set('item', selected[topic]);
      if (topic === 'dependencies' && operation === 'before') params.set('skip', '0');
      if (topic === 'survey' && budget !== '4') params.set('reviews', budget);
      if (topic === 'workflow' && opening) {
        params.set('opening', opening);
        if (branch !== '0000') params.set('branch', branch);
        if (pairing !== 'fr') params.set('pair', pairing);
      }
      if (topic === 'calendar' && reviewSlot !== '4') params.set('slot', reviewSlot);
      if (topic === 'recovery') {
        if (tape !== 'recorded') params.set('plan', tape);
        if (turn !== 2) params.set('turn', turn);
      }
    }
    if (held.size !== 1 || !held.has(16))
      params.set('days', [...held].sort((a, b) => a - b).join(','));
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
      topic = Object.hasOwn(studies, params.get('study')) ? params.get('study') : 'dependencies';
      const option = params.get('item');
      selected[topic] = Object.hasOwn(choices[topic], option) ? option : defaultItems[topic];
      const where = params.get('opening') || '';
      opening = topic === 'workflow' && /^(studio|pickup)-70[1-4]$/.test(where) ? where : '';
      const path = params.get('branch');
      branch = opening && /^[01]{4}$/.test(path) ? path : '0000';
      pairing = opening && Object.hasOwn(pairings, params.get('pair')) ? params.get('pair') : 'fr';
      reviewSlot = ['1', '2', '3', '4'].includes(params.get('slot')) ? params.get('slot') : '4';
      budget = ['2', '4', '8'].includes(params.get('reviews')) ? params.get('reviews') : '4';
      tape = ['nearest', 'latest'].includes(params.get('plan')) ? params.get('plan') : 'recorded';
      const slot = Number(params.get('turn'));
      turn =
        Number.isInteger(slot) && slot >= 1 && slot <= research.recovery.days.length ? slot : 2;
      operation = params.get('skip') === '0' ? 'before' : 'after';
      for (const k of ['size', 'arch', 'env', 'source']) state[k] = params.get(k) || '';
      limit = [2, 3, 4, 5, 6].includes(+params.get('limit')) ? +params.get('limit') : 4;
      held = new Set(
        (params.get('days') ?? '16')
          .split(',')
          .map(Number)
          .filter((d) => [9, 16, 23].includes(d))
      );
      lang = params.get('lang') === 'zh' ? 'zh' : 'en';
    } else if (section === 'materials') {
      sync(section);
    }
    pair = [];
    setText();
    if (
      [
        'top',
        'experiment',
        'leaderboard',
        'case',
        'studies',
        'reports',
        'run',
        'materials',
      ].includes(section)
    ) {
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
    Object.assign(state, defaults, {
      track: Object.keys(tracks).find((k) => category(k) === current),
    });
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
  $('study-link').onclick = () => {
    sync('studies');
    copy(location.href);
  };
  $('copy').onclick = () => copy($('quick').textContent);
  $('share').onclick = () => {
    sync('leaderboard');
    copy(location.href);
  };
  window.addEventListener('hashchange', fromLink);
  fromLink();
})();
