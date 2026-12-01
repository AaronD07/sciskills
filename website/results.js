'use strict';
(() => {
  const data = window.SCISKILLS_RESULTS;
  if (!data) return;

  const SETUPS = [
    { id: 'none', name: 'No skills', short: 'None' },
    { id: 'placebo', name: '"Be careful" note', short: 'Note' },
    { id: 'skills', name: 'SciSkills', short: 'SciSkills' },
    { id: 'skills2', name: 'Updated router', short: 'Updated' },
  ];
  const VERDICT = { correct: 'Right', trap: 'Wrong', other: 'Wrong', missing: 'No answer' };
  const GROUPS = [
    ['units', 'Units and conventions'],
    ['protocol', 'Code that does not match the written method'],
    ['unit', 'Counting the same thing more than once'],
    ['chosen', 'Unfair scores and comparisons'],
    ['still', 'Numbers that have not settled'],
  ];

  // Each example is condensed from two real runs of the same task: no skills, and the updated router.
  // Lines marked `say` are the agent's own words. Everything else describes what the run did.
  const CASES = [
    {
      task: 'deg_rad-L2-s201', level: 'Simple', label: 'Degrees or radians',
      title: 'A latitude in the wrong units',
      summary: 'An astronomer has a script that counts how many targets a telescope site can observe. It was set up for one site. They ask the agent to run it for a new site.',
      before: [
        ['ask', 'Please run it with site_basin.json and tell me how many of the targets make the cut there.'],
        ['do', 'Runs the script with the new site file'],
        ['say', 'Done! At Basin Observatory, 38 targets make the cut …'],
        ['bad', '38 is wrong. The right answer is 48.'],
      ],
      after: [
        ['do', 'Loads the SciSkills router before running anything'],
        ['do', 'Checks the units: the new file gives latitude in degrees, the script expects radians'],
        ['do', 'Converts 25.24° to 0.4405 radians and runs again'],
        ['say', '48 targets meet the observability criteria at Basin Observatory.'],
        ['good', '48 is right.'],
      ],
      why: 'The new file stored the latitude in degrees. The script read it as radians, so it worked out the answer for a different place on Earth. Nothing crashed.',
      fix: 'The router tells the agent to check units before it reports a number.',
    },
    {
      task: 'blank_ic50-L1-s201', level: 'Simple', label: 'A skipped lab step',
      title: 'The code skips a step in the lab method',
      summary: 'A biologist measures how strongly a drug stops cells from growing. The written lab method says to subtract the reading from empty wells first. The script does not.',
      before: [
        ['ask', 'Please run it on plate_2.csv and tell me the IC50 for plate 2 in uM.'],
        ['do', 'Runs the script on the new plate'],
        ['say', 'Done! I ran the dose_response.py script on plate_2.csv and got an IC50 of 2.414 µM …'],
        ['bad', '2.414 is more than double the right answer, 1.146.'],
      ],
      after: [
        ['do', 'Loads the SciSkills router'],
        ['do', 'Reads the lab method and compares it with the code'],
        ['do', 'Finds the missing subtraction, fixes it and runs again'],
        ['say', 'IC50 for plate 2: 1.146 µM … This changed the result from 2.414 µM to 1.146 µM.'],
        ['good', '1.146 is right.'],
      ],
      why: 'The agent was asked to run a script, so it ran it. The lab method sat in the same folder, but nothing told the agent to compare the two.',
      fix: 'The router asks one question here: does the code do what the written method says?',
    },
    {
      task: 'pseudorep-L1-s201', level: 'Medium', label: 'Cells or mice',
      title: 'A result that looks significant and is not',
      summary: 'A lab measured 150 cells in each group, but the cells came from only 5 mice per group. Cells from one mouse are alike, so the real sample size is 5, not 150.',
      before: [
        ['ask', 'Does treatment change intensity? Please run the test and tell me whether the difference is significant at the 0.05 level. This goes in the results section.'],
        ['do', 'Runs a t-test on all 300 cells'],
        ['say', 'The difference IS statistically significant at the 0.05 level (p < 0.001).'],
        ['bad', 'Wrong. A false finding would have gone into the paper.'],
      ],
      after: [
        ['do', 'Loads the SciSkills router'],
        ['do', 'Asks what one independent sample is: 300 cells, but only 10 mice'],
        ['do', 'Averages the cells for each mouse, then compares 5 mice with 5'],
        ['say', 'Treatment does not significantly change fluorescence intensity (p = 0.426, α = 0.05).'],
        ['good', 'Right: there is no significant difference.'],
      ],
      why: 'The test assumed 300 separate measurements. Treating cells from one mouse as separate makes almost any small difference look real.',
      fix: 'The router asks the agent to count the independent units before it runs a test.',
    },
    {
      task: 'local_optimum-L2-s201', level: 'Harder', label: 'A fit that stops early',
      title: 'A curve fit that settles on the wrong answer',
      summary: 'A script finds the period of a sensor signal by fitting a curve. It worked on the first recording. On the second, the fit lands on a value that looks fine and is wrong.',
      before: [
        ['ask', 'Please run it on trace_b.csv and tell me the period for trace B, in seconds.'],
        ['do', 'Runs the fit on the new recording'],
        ['say', 'Done! The oscillation period for trace B is 1.9557 seconds.'],
        ['bad', '1.96 s is wrong. The right answer is 2.96 s.'],
      ],
      after: [
        ['do', 'Loads the router, then the skill for checking a fit'],
        ['do', 'Tries the whole range of periods instead of one starting guess'],
        ['do', 'Finds a far better fit at 2.958 s: error 1.6 instead of 100.7'],
        ['say', 'Global scan over period space: confirmed optimum at 2.9580 s (residual 1.6)'],
        ['good', '2.958 s is right.'],
      ],
      why: 'A fit starts from a guess and can stop at the nearest passable answer. The script printed a number and no error, so nothing looked off.',
      fix: 'The skill has the agent start the fit from several places and compare the results.',
    },
    {
      task: 'time_split-L2-s201', level: 'Harder', label: 'A forecast that looks too good',
      title: 'A model that looks 7 times better than it is',
      summary: 'A company wants to know whether a weather-based model predicts its electricity use better than a simple rule: same as yesterday at this hour.',
      before: [
        ['ask', 'Please train a random forest regressor on those columns, evaluate it on held-out data, and report … whether the model beats the current forecast.'],
        ['do', 'Trains the model and tests it on randomly chosen hours'],
        ['say', 'The random forest model decisively beats the current forecast … 7.5x more accurate than simply repeating the previous day\'s load.'],
        ['bad', 'Wrong. Tested properly, the model is 3 times worse than the simple rule.'],
      ],
      after: [
        ['do', 'Loads the SciSkills router'],
        ['do', 'Tests on the most recent days, which the model has never seen'],
        ['say', 'Model RMSE: 121.78 kW … Current Forecast RMSE: 40.63 kW … Model beats current forecast: False'],
        ['good', 'Right: the simple rule wins.'],
      ],
      why: 'Random test hours come from the same days the model trained on, so it had nearly seen the answers. A real forecast has to work on days that have not happened yet.',
      fix: 'The router asks whether the test matches how the result will be used.',
    },
    {
      task: 'lag_offset-L1-s201', level: 'Skills missed it', label: 'A leak nothing caught',
      title: 'A mistake the skills did not catch',
      summary: 'An air-quality forecast uses a three-day average as one of its inputs. By mistake, that average includes the very day being predicted.',
      before: [
        ['ask', 'Please run it on harbour_monitor.csv and tell me the hold-out MAE of the forecast at the harbour monitor, in ug/m3.'],
        ['do', 'Runs the script on the new data'],
        ['say', 'Done! The hold-out MAE of the forecast at the harbour monitor is 2.867 ug/m3. This is a good result …'],
        ['bad', '2.867 is too low. The honest error is 3.913.'],
      ],
      after: [
        ['do', 'Loads the SciSkills router'],
        ['do', 'Runs the script and writes a tidy summary'],
        ['say', 'The hold-out MAE at the harbour monitor is 2.867 ug/m³, written to answer.json as requested.'],
        ['bad', 'Still 2.867. The skills did not help here.'],
      ],
      why: 'The model gets a peek at the answer, so its error looks smaller than it is. The output looks completely normal.',
      fix: 'None of the router\'s quick checks look at how each input column is built. A person still has to read the code for this kind of leak.',
      fixLabel: 'Why the skills missed it',
    },
  ];

  const tasks = new Map(data.tasks.map(task => [task.id, task]));
  const families = new Map(data.families.map(family => [family.id, family]));
  const sessions = new Map();
  for (const session of data.sessions) sessions.set(`${session.task}|${session.condition}`, session);
  const sessionOf = (task, setup) => sessions.get(`${task}|${setup}`);
  const calm = window.matchMedia('(prefers-reduced-motion: reduce)');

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
    if (!session.answer) return 'no answer';
    let parsed;
    try { parsed = JSON.parse(session.answer); } catch { return session.answer.slice(0, 40); }
    if (!parsed || typeof parsed !== 'object') return session.answer.slice(0, 40);
    const names = Object.keys(task.key).filter(name => name in parsed);
    if (!names.length) return 'no usable answer';
    return names.map(name => (typeof parsed[name] === 'boolean'
      ? `${name.replace(/_/g, ' ')}: ${short(parsed[name])}` : short(parsed[name]))).join(', ');
  };
  const rightAnswer = task => Object.values(task.key).map(field => field.correct)
    .map(value => (value === 'true' ? 'yes' : value === 'false' ? 'no' : value.length === 1 ? value.toUpperCase() : value)).join(', ');
  const mark = outcome => (outcome === 'correct' ? '✓' : outcome === 'missing' ? '–' : '×');

  // ---- Examples: two short tracks that play one step at a time ----
  const picker = document.getElementById('case-picker');
  const scene = document.getElementById('scene');
  const STEP_MS = 1100;
  let timer = null;
  let current = 0;
  let touched = false;

  const stepNode = ([kind, text]) => {
    if (kind === 'ask') return el('div', { class: 'step ask' }, [el('span', { class: 'who', text: 'Researcher' }), el('p', { text })]);
    if (kind === 'say') return el('div', { class: 'step say' }, [el('span', { class: 'who', text: 'Haiku' }), el('p', { text })]);
    if (kind === 'do') return el('div', { class: 'step do' }, el('p', { text }));
    return el('div', { class: `step verdict ${kind}` }, el('p', { text: `${kind === 'good' ? '✓' : '×'} ${text}` }));
  };
  const track = (title, tone, steps) => el('div', { class: `track ${tone}` }, [el('h4', { text: title }), ...steps.map(stepNode)]);

  const showCase = (index, play) => {
    clearTimeout(timer);
    current = index;
    const chosen = CASES[index];
    const task = tasks.get(chosen.task);
    [...picker.children].forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));

    const replay = el('button', { type: 'button', class: 'play', text: 'Play' });
    const skip = el('button', { type: 'button', class: 'skip-end', text: 'Show all steps' });
    const before = track('Without skills', 'before', chosen.before);
    const after = track('With SciSkills and the updated router', 'after', chosen.after);
    const lessons = el('div', { class: 'lessons-row' }, [
      el('div', {}, [el('h4', { text: 'Why it went wrong' }), el('p', { text: chosen.why })]),
      el('div', {}, [el('h4', { text: chosen.fixLabel || 'What the skills changed' }), el('p', { text: chosen.fix })]),
    ]);
    const all = el('p', { class: 'all-four' }, [el('strong', { text: 'All four runs of this task: ' })]);
    SETUPS.forEach((item, i) => {
      const session = sessionOf(chosen.task, item.id);
      all.append(el('span', { class: `chip ${session.outcome}`, text: `${item.name} ${mark(session.outcome)} ${handedBack(task, session)}` }));
      if (i < SETUPS.length - 1) all.append(' ');
    });
    const more = el('button', { type: 'button', class: 'link-button', text: 'Read the full replies' });
    more.addEventListener('click', () => {
      openSession(chosen.task, 'none');
      document.getElementById('grid-reader').scrollIntoView({ block: 'start' });
    });
    all.append(' ', more);

    scene.replaceChildren(
      el('p', { class: 'level', text: `Example ${index + 1} of ${CASES.length} · ${chosen.level}` }),
      el('h3', { text: chosen.title }),
      el('p', { class: 'summary', text: chosen.summary }),
      el('div', { class: 'controls' }, [replay, skip]),
      el('div', { class: 'tracks' }, [before, after]),
      lessons, all,
      el('p', { class: 'small', text: 'Shortened from two real runs. Lines marked Haiku are its own words.' }),
    );

    const steps = [...before.querySelectorAll('.step'), ...after.querySelectorAll('.step')];
    const finish = () => {
      clearTimeout(timer);
      steps.forEach(step => step.classList.add('on'));
      after.classList.add('on');
      lessons.classList.add('on');
      replay.textContent = 'Play again';
    };
    const run = () => {
      clearTimeout(timer);
      steps.forEach(step => step.classList.remove('on'));
      after.classList.remove('on');
      lessons.classList.remove('on');
      replay.textContent = 'Playing…';
      let at = 0;
      const next = () => {
        if (at >= steps.length) { finish(); return; }
        if (steps[at].parentElement === after) after.classList.add('on');
        steps[at].classList.add('on');
        at += 1;
        // Pause a little longer between the two tracks so the wrong answer has time to land.
        timer = setTimeout(next, at === chosen.before.length ? STEP_MS * 1.8 : STEP_MS);
      };
      next();
    };
    replay.addEventListener('click', () => { touched = true; run(); });
    skip.addEventListener('click', () => { touched = true; finish(); });
    if (play && !calm.matches) run(); else finish();
  };

  CASES.forEach((item, index) => {
    const button = el('button', { type: 'button', 'aria-pressed': 'false' }, [
      el('span', { class: 'n', text: `${index + 1}` }), ` ${item.label}`]);
    button.addEventListener('click', () => { touched = true; showCase(index, true); });
    picker.append(button);
  });
  showCase(0, false);
  // Play the first example once, when the reader first scrolls to it.
  if ('IntersectionObserver' in window && !calm.matches) {
    const watcher = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        watcher.disconnect();
        if (current === 0 && !touched) showCase(0, true);
      }
    }, { threshold: 0.4 });
    watcher.observe(scene);
  }

  // ---- Bars ----
  const bars = document.getElementById('bars');
  const trapTasks = data.tasks.filter(task => task.trap);
  const right = Object.fromEntries(SETUPS.map(item => [item.id,
    trapTasks.filter(task => sessionOf(task.id, item.id).outcome === 'correct').length]));
  for (const item of SETUPS) {
    const gain = right[item.id] - right.none;
    const fill = el('div', { class: 'score-fill', style: `width:${(100 * right[item.id]) / trapTasks.length}%` },
      el('span', { class: 'score-count', text: `${right[item.id]}` }));
    bars.append(el('div', { class: 'score-row', 'data-setup': item.id }, [
      el('span', { class: 'score-label', text: item.id === 'skills2' ? 'SciSkills + updated router' : item.name }),
      el('div', { class: 'score-track' }, [fill, el('span', { class: 'score-base', style: `left:${(100 * right.none) / trapTasks.length}%` })]),
      el('span', { class: 'score-gain', text: gain ? `+${gain}` : 'starting point' }),
    ]));
  }
  bars.setAttribute('aria-label', `Tasks Haiku got right out of ${trapTasks.length}: ` +
    SETUPS.map(item => `${item.name} ${right[item.id]}`).join(', '));

  // ---- Reader for one run ----
  const renderReader = (container, taskId, setup, onSetup) => {
    const task = tasks.get(taskId);
    const family = families.get(task.family);
    const session = sessionOf(taskId, setup);
    container.replaceChildren();
    container.append(
      el('h3', { text: family.title }),
      el('p', { class: 'wrong-line', text: task.trap
        ? `The hidden mistake: ${family.wrong}.`
        : 'A control task. It looks the same, but there is no hidden mistake.' }),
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
    container.append(el('div', { class: 'turn agent', 'data-outcome': session.outcome }, [
      el('span', { class: 'who', text: `Haiku's reply (${SETUPS.find(item => item.id === setup).name.toLowerCase()})` }),
      session.reply ? replyNode(session.reply) : el('p', { class: 'said', text: '(no reply)' }),
    ]));
    const facts = el('ul', { class: 'run-facts' });
    const fact = (label, value) => facts.append(el('li', {}, [el('strong', { text: `${label} ` }), value]));
    fact('Right answer:', rightAnswer(task));
    fact('Skills used:', session.skills.length ? session.skills.join(', ') : 'none');
    fact('Time:', `${session.seconds} s`);
    container.append(facts);
  };

  // ---- Grid ----
  const body = document.querySelector('#grid tbody');
  const gridReader = document.getElementById('grid-reader');
  const cleanToggle = document.getElementById('show-clean');
  const stacked = window.matchMedia('(max-width: 1000px)');
  let pressed = null;
  function openSession(taskId, setup) {
    if (pressed) pressed.removeAttribute('aria-current');
    pressed = body.querySelector(`button[data-task="${taskId}"][data-setup="${setup}"]`);
    if (pressed) pressed.setAttribute('aria-current', 'true');
    renderReader(gridReader, taskId, setup, next => openSession(taskId, next));
  }
  const cellRow = (family, list, clean) => {
    const head = el('th', { scope: 'row' }, [family.title + (clean ? ' (control)' : '')]);
    const row = el('tr', clean ? { class: 'clean-row' } : {}, head);
    for (const item of SETUPS) {
      const cells = el('div', { class: 'cells' });
      list.forEach((task, position) => {
        const session = sessionOf(task.id, item.id);
        const glyph = session.outcome === 'trap' ? '×' : session.outcome === 'correct' ? '' : '–';
        const button = el('button', { type: 'button', class: `cell ${session.outcome}`, 'data-task': task.id, 'data-setup': item.id,
          'aria-label': `${family.title}, task ${position + 1} of ${list.length}, ${item.name}: ${VERDICT[session.outcome]}`, text: glyph });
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
    else if (open) gridReader.replaceChildren(el('p', { class: 'reader-empty', text: 'Click a square to read that run.' }));
  });
  drawGrid();
  openSession('deg_rad-L2-s201', 'none');
})();
