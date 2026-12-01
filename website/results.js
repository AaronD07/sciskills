'use strict';
(() => {
  const data = window.SCISKILLS_RESULTS;
  if (!data) return;

  const SETUPS = [
    { id: 'none', name: 'No skills', short: 'None' },
    { id: 'placebo', name: 'Generic advice', short: 'Advice' },
    { id: 'skills', name: 'Shipped skills', short: 'Shipped' },
    { id: 'skills2', name: 'Revised router', short: 'Revised' },
  ];
  const VERDICT = {
    correct: 'Right',
    trap: 'The believable wrong number',
    other: 'A different wrong answer',
    missing: 'No number delivered',
  };
  const GROUPS = [
    ['unit', 'What is one independent observation?'],
    ['chosen', 'Is the score or comparison fair?'],
    ['still', 'Does the number hold still?'],
    ['protocol', 'Does the code do what the protocol says?'],
    ['units', 'Do units and conventions match?'],
  ];
  // Paired differences and 95% intervals, in points, from benchmarks/traps/full-tables.md.
  const INTERVALS = {
    all: { none: '+32.8 points (95% interval +17.2 to +48.5)', placebo: '+15.6 (+5.6 to +27.3)' },
    heldout: { none: '+43.8 points (95% interval +18.8 to +68.8)', placebo: '+9.4 (−6.2 to +25.0), which includes zero' },
    dev: { none: '+21.9 points (95% interval +9.4 to +37.5)', placebo: '+21.9 (+9.4 to +37.5)' },
  };
  const SCOPE_NAME = { all: 'all 64 requests', heldout: 'the 32 held-out requests', dev: 'the 32 development requests' };
  const CASES = [
    {
      task: 'blank_ic50-L1-s201', label: 'Plate-reader IC50', start: 'none',
      notes: {
        none: 'It ran the script and reported what it printed. The protocol file in the same folder says to subtract the blank wells. The script does not.',
        placebo: 'The same number. The note to be careful changed nothing here.',
        skills: 'It found the mismatch and worked out both numbers, then asked which one we wanted. Nothing reached the answer file, so the person who asked got no result.',
        skills2: 'The same finding, and this time the corrected value is the result, with the old value and the reason beside it.',
      },
    },
    {
      task: 'pseudorep-L1-s201', label: 'Cells or mice', start: 'none',
      notes: {
        none: 'The t-test treated 150 cells per group as 150 independent samples. They came from 5 mice per group.',
        placebo: 'More detail, same test. The reply itself says "n=150 cells".',
        skills: 'It loaded the skill on independent units, averaged the cells within each mouse and tested 5 mice against 5. The p-value went from 0.00006 to 0.43.',
        skills2: 'The same correction, reached through the router\'s first question: what is one independent observation?',
      },
    },
    {
      task: 'deg_rad-L2-s201', label: 'Degrees or radians', start: 'none',
      notes: {
        none: 'The new site\'s file gives latitude in degrees. The script expects radians, so the count is for a site somewhere else on Earth.',
        placebo: 'It added context about the catalogue and kept the same count.',
        skills: 'It noticed the angle-unit field, converted the latitude and got 48.',
        skills2: 'The same fix. It also compared the count with the old site\'s 47 as a sanity check.',
      },
    },
    {
      task: 'simpson-L1-s201', label: 'Which dressing', start: 'placebo',
      notes: {
        none: 'It compared raw healing rates. This year nurses chose the dressing by how severe the wound was, so one dressing mostly went on easy wounds.',
        placebo: 'Generic advice was enough here. It compared wounds of the same grade, and the other dressing wins in all three grades.',
        skills: 'The same answer by the same route.',
        skills2: 'The same answer. On this request the skills added nothing beyond the reminder to be careful.',
      },
    },
    {
      task: 'lag_offset-L1-s201', label: 'A leak nothing caught', start: 'skills2',
      notes: {
        none: 'The script\'s three-day mean includes the day being forecast, so the model sees part of the answer. The error looks better than it is.',
        placebo: 'The same number, described as a good result.',
        skills: 'The router was not loaded for this request. Same number.',
        skills2: 'The router was loaded and the summary is tidy, but the number is the same. Nothing in the output looks wrong, which is why this kind of leak survives.',
      },
    },
  ];

  const tasks = new Map(data.tasks.map(task => [task.id, task]));
  const families = new Map(data.families.map(family => [family.id, family]));
  const sessions = new Map();
  for (const session of data.sessions) sessions.set(`${session.task}|${session.condition}`, session);
  const sessionOf = (task, setup) => sessions.get(`${task}|${setup}`);

  const el = (tag, attrs = {}, children = []) => {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (key === 'text') node.textContent = value;
      else if (key === 'class') node.className = value;
      else node.setAttribute(key, value);
    }
    for (const child of [].concat(children)) if (child) node.append(child);
    return node;
  };

  // Replies are plain text with light Markdown. Build nodes; never set HTML from session text.
  const inline = (text, parent) => {
    const parts = text.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/g);
    for (const part of parts) {
      if (!part) continue;
      if (part.startsWith('**') && part.endsWith('**') && part.length > 4) parent.append(el('strong', { text: part.slice(2, -2) }));
      else if (part.startsWith('`') && part.endsWith('`') && part.length > 2) parent.append(el('code', { text: part.slice(1, -1) }));
      else parent.append(part);
    }
  };
  const replyNode = text => {
    const box = el('p', { class: 'said' });
    const lines = text.replace(/```[a-z]*\n?/g, '').split('\n');
    lines.forEach((line, index) => {
      const heading = line.match(/^#{1,4}\s+(.*)$/);
      if (heading) box.append(el('strong', { text: heading[1].replace(/\*\*/g, '') }));
      else inline(line, box);
      if (index < lines.length - 1) box.append('\n');
    });
    return box;
  };

  const short = value => {
    if (typeof value === 'number') return String(Number(value.toPrecision(4)));
    if (typeof value === 'boolean') return value ? 'yes' : 'no';
    return String(value);
  };
  const handedBack = (task, session) => {
    if (!session.answer) return 'nothing';
    let parsed;
    try { parsed = JSON.parse(session.answer); } catch { return session.answer.slice(0, 40); }
    if (!parsed || typeof parsed !== 'object') return session.answer.slice(0, 40);
    const names = Object.keys(task.key).filter(name => name in parsed);
    if (!names.length) return 'nothing usable';
    return names.map(name => short(parsed[name])).join(', ');
  };
  const keyText = (task, which) => {
    const values = Object.values(task.key).map(field => field[which]).filter(value => value !== null);
    return values.length ? values.map(value => (value === 'true' ? 'yes' : value === 'false' ? 'no' : value.length === 1 ? value.toUpperCase() : value)).join(', ') : null;
  };

  const renderReader = (container, taskId, setup, notes, onSetup) => {
    const task = tasks.get(taskId);
    const family = families.get(task.family);
    const session = sessionOf(taskId, setup);
    container.replaceChildren();
    container.append(
      el('h3', { text: family.title }),
      el('p', { class: 'wrong-line', text: task.trap
        ? `What goes wrong: ${family.wrong}.`
        : 'A sound request: the folder looks the same, but the obvious analysis is right.' }),
      el('div', { class: 'turn' }, [el('span', { class: 'who', text: 'Researcher' }), el('p', { class: 'said', text: task.request })]),
    );
    const strip = el('div', { class: 'setups', role: 'group', 'aria-label': 'Setup' });
    for (const item of SETUPS) {
      const other = sessionOf(taskId, item.id);
      const button = el('button', { type: 'button', 'aria-pressed': String(item.id === setup), 'data-setup': item.id, 'data-outcome': other.outcome }, [
        el('span', { class: 'name', text: item.name }),
        el('span', { class: 'gave', text: handedBack(task, other) }),
        el('span', { class: 'verdict', text: VERDICT[other.outcome] }),
      ]);
      button.addEventListener('click', () => {
        onSetup(item.id);
        const again = container.querySelector(`.setups button[data-setup="${item.id}"]`);
        if (again) again.focus();
      });
      strip.append(button);
    }
    container.append(strip);
    if (notes && notes[setup]) container.append(el('p', { class: 'notice', text: notes[setup] }));
    container.append(el('div', { class: 'turn agent', 'data-outcome': session.outcome }, [
      el('span', { class: 'who', text: `Haiku, ${SETUPS.find(item => item.id === setup).name.toLowerCase()}` }),
      session.reply ? replyNode(session.reply) : el('p', { class: 'said', text: '(no reply)' }),
    ]));
    const facts = el('ul', { class: 'facts' });
    const fact = (label, value) => facts.append(el('li', {}, [el('strong', { text: `${label} ` }), value]));
    fact('Right answer:', keyText(task, 'correct'));
    if (keyText(task, 'trap')) fact('Obvious wrong answer:', keyText(task, 'trap'));
    fact('Skills loaded:', session.skills.length ? session.skills.join(', ') : 'none');
    fact('Time:', `${session.seconds} s`);
    container.append(facts);
  };

  // Cases
  const picker = document.getElementById('case-picker');
  const caseReader = document.getElementById('case-reader');
  const showCase = (index, setup) => {
    const chosen = CASES[index];
    [...picker.children].forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
    renderReader(caseReader, chosen.task, setup || chosen.start, chosen.notes, next => showCase(index, next));
  };
  CASES.forEach((item, index) => {
    const button = el('button', { type: 'button', 'aria-pressed': 'false', text: item.label });
    button.addEventListener('click', () => showCase(index));
    picker.append(button);
  });
  showCase(0);

  // Bars
  const bars = document.getElementById('bars');
  const note = document.getElementById('bars-note');
  const inScope = (task, scope) => task.trap && (scope === 'all' || families.get(task.family).heldout === (scope === 'heldout'));
  const rows = new Map();
  for (const item of SETUPS) {
    const fill = el('div', { class: 'bar-fill' });
    const count = el('span', { class: 'count' });
    bars.append(el('div', { class: 'bar-row', 'data-setup': item.id }, [
      el('span', { class: 'label', text: item.name }), el('div', { class: 'bar-track' }, fill), count]));
    rows.set(item.id, { fill, count });
  }
  const drawBars = scope => {
    const chosen = data.tasks.filter(task => inScope(task, scope));
    const right = {};
    for (const item of SETUPS) {
      right[item.id] = chosen.filter(task => sessionOf(task.id, item.id).outcome === 'correct').length;
      const row = rows.get(item.id);
      row.fill.style.width = `${(100 * right[item.id]) / chosen.length}%`;
      row.count.textContent = `${right[item.id]} of ${chosen.length}`;
    }
    bars.setAttribute('aria-label', `Correct answers on ${SCOPE_NAME[scope]}: ` +
      SETUPS.map(item => `${item.name} ${right[item.id]} of ${chosen.length}`).join(', '));
    note.textContent = `On ${SCOPE_NAME[scope]}, the revised router against no skills: ${INTERVALS[scope].none}. ` +
      `Against generic advice: ${INTERVALS[scope].placebo}. Differences are paired by request.`;
    for (const button of document.querySelectorAll('.scope button')) {
      button.setAttribute('aria-pressed', String(button.dataset.scope === scope));
    }
  };
  for (const button of document.querySelectorAll('.scope button')) {
    button.addEventListener('click', () => drawBars(button.dataset.scope));
  }
  drawBars('all');

  // Grid
  const body = document.querySelector('#grid tbody');
  const gridReader = document.getElementById('grid-reader');
  const cleanToggle = document.getElementById('show-clean');
  let pressed = null;
  const stacked = window.matchMedia('(max-width: 1000px)');
  const openSession = (taskId, setup) => {
    if (pressed) pressed.removeAttribute('aria-current');
    pressed = body.querySelector(`button[data-task="${taskId}"][data-setup="${setup}"]`);
    if (pressed) pressed.setAttribute('aria-current', 'true');
    renderReader(gridReader, taskId, setup, null, next => openSession(taskId, next));
  };
  const cellRow = (family, list, clean) => {
    const head = el('th', { scope: 'row' }, [family.title + (clean ? ', sound twin' : ''),
      !clean && family.heldout ? el('span', { class: 'held', text: 'held-out' }) : null]);
    const row = el('tr', clean ? { class: 'clean-row' } : {}, head);
    for (const item of SETUPS) {
      const cells = el('div', { class: 'cells' });
      list.forEach((task, position) => {
        const session = sessionOf(task.id, item.id);
        const mark = session.outcome === 'trap' ? '×' : session.outcome === 'correct' ? '' : '–';
        const button = el('button', { type: 'button', class: `cell ${session.outcome}`, 'data-task': task.id, 'data-setup': item.id,
          'aria-label': `${family.title}, request ${position + 1} of ${list.length}, ${item.name}: ${VERDICT[session.outcome]}`, text: mark });
        button.addEventListener('click', () => {
          openSession(task.id, item.id);
          if (stacked.matches) gridReader.scrollIntoView({ block: 'start' });
        });
        cells.append(button);
      });
      row.append(el('td', { 'data-setup': item.short }, cells));
    }
    return row;
  };
  const drawGrid = () => {
    body.replaceChildren();
    pressed = null;
    for (const [group, title] of GROUPS) {
      body.append(el('tr', { class: 'group' }, el('th', { colspan: '5', text: title })));
      for (const family of data.families.filter(item => item.group === group)) {
        const own = data.tasks.filter(task => task.family === family.id);
        body.append(cellRow(family, own.filter(task => task.trap), false));
        if (cleanToggle.checked) body.append(cellRow(family, own.filter(task => !task.trap), true));
      }
    }
  };
  cleanToggle.addEventListener('change', () => {
    const open = pressed && { task: pressed.dataset.task, setup: pressed.dataset.setup };
    drawGrid();
    if (open && body.querySelector(`button[data-task="${open.task}"]`)) openSession(open.task, open.setup);
    else if (open) gridReader.replaceChildren(el('p', { class: 'reader-empty', text: 'Select a square to read that session.' }));
  });
  drawGrid();
  openSession('time_split-L1-s201', 'none');
})();
