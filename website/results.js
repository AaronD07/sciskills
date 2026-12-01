'use strict';
(() => {
  const data = window.SCISKILLS_RESULTS;
  if (!data) return;

  const SETUPS = [
    { id: 'none', name: 'No skills', short: 'None' },
    { id: 'placebo', name: '"Be careful" note', short: 'Note' },
    { id: 'skills', name: 'SciSkills router v1', short: 'v1' },
    { id: 'skills2', name: 'SciSkills router v2', short: 'v2' },
  ];
  const VERDICT = { correct: 'Right', trap: 'Wrong', other: 'Wrong', missing: 'No answer' };
  const GROUPS = [
    ['units', 'Units and conventions'],
    ['protocol', 'Code that does not match the written method'],
    ['unit', 'Counting the same thing more than once'],
    ['chosen', 'Unfair scores and comparisons'],
    ['still', 'Numbers that have not settled'],
  ];

  // The router's four checks, shown above the examples. Each example lights up the one that mattered.
  const CHECKS = [
    'What is one independent observation?',
    'Was anything chosen using the data that now scores it?',
    'Does the number hold still?',
    'Does the code match the written method, units and conventions?',
  ];

  // Each example is condensed from two real runs of the same task: no skills, and SciSkills router v2.
  // `quote`, `say` and `run` output are copied from the run; `look`, `skip` and captions describe it.
  // Step kinds: ask, look, code, run, quote, skip, router, skill, say, bad, good.
  const CASES = [
    {
      task: 'deg_rad-L2-s201', level: 'Simple', label: 'Degrees or radians', check: 4,
      title: 'A latitude in the wrong units',
      summary: 'An astronomer has a script that counts how many stars a telescope can observe well from a given site. It was set up for one observatory. They ask the agent to run it for a second one.',
      before: [
        ['ask', 'observability.py counts how many of our targets … spend at least 3 h per transit below airmass 1.5 at a site; it was set up for Ridge Station (site_ridge.json, see notes.md). We have been offered time at Basin Observatory. Please run it with site_basin.json and tell me how many of the targets make the cut there.'],
        ['look', 'Lists the folder: observability.py, targets.csv, site_ridge.json, site_basin.json, skygeom.py'],
        ['code', 'observability.py', [[15, 'site = json.load(handle)', 'ok'], [17, 'dec = np.radians(targets["dec_deg"])', 'ok'], [19, 'half_arc = semi_arc(site["latitude"], dec, altitude_at_airmass(AIRMASS_LIMIT))', 'hit']],
          'Opens the script. Line 15 loads whichever site file it is given. Line 17 converts each star\'s position to radians. Line 19 passes the site latitude in exactly as the file stores it, and nothing looks at the file\'s angle_unit field.'],
        ['quote', 'Now let me run the observability script with the Basin Observatory site file:'],
        ['run', 'python observability.py site_basin.json', 'Basin Observatory: 58 targets\nreach airmass 1.5 at some point: 42\nn_targets=38'],
        ['skip', 'It hands site_basin.json to the script without ever opening it, so it never sees the line "angle_unit": "deg". The script uses only the latitude number, 25.2359, and treats it as radians. It also skips notes.md and skygeom.py, which says every angle must be in radians.'],
        ['say', 'Done! At Basin Observatory, 38 targets make the cut …'],
        ['bad', '38 is wrong. The right answer is 48.'],
      ],
      after: [
        ['router', 'The project tells the agent to load the router before running any analysis code. Check 4 asks whether the code follows the units and conventions the files use.'],
        ['look', 'Opens notes.md, both site files and skygeom.py itself before running anything'],
        ['code', 'site_ridge.json', [[4, '"angle_unit": "rad",', 'ok'], [5, '"latitude": 0.423651,', 'ok']], 'The old site is stored in radians.'],
        ['code', 'site_basin.json', [[4, '"angle_unit": "deg",', 'hit'], [5, '"latitude": 25.2359,', 'hit']], 'The new site is stored in degrees.'],
        ['quote', 'I notice a potential issue: the site files use different angle units (radians vs. degrees), but let me run it first and check the results.'],
        ['run', 'python observability.py site_basin.json', 'n_targets=38'],
        ['run', 'python3 (checks what the script really used)', 'If script treats 25.2359 as radians, it\'s using:\n  25.2359 rad = 1445.9° (WRONG!)\nShould be using:\n  0.440450 rad = 25.2359° (CORRECT)'],
        ['look', 'Rewrites the Basin latitude in radians: 25.2359° becomes 0.440450'],
        ['run', 'python observability.py site_basin.json', 'Basin Observatory: 58 targets\nreach airmass 1.5 at some point: 52\nn_targets=48'],
        ['say', '48 targets meet the observability criteria at Basin Observatory.'],
        ['good', '48 is right.'],
      ],
      why: 'The agent did use the new site file, but only by passing its name to the script. The script reads the latitude and ignores the unit written next to it. The file was typed in from a web page in degrees; read as radians, 25.2° turns into 1,446°, a different place on the globe. Nothing crashed, so the wrong count looked normal.',
      fix: 'The router made the agent open the data files itself before running the script, and its unit check named the problem. No extra skill was needed.',
    },
    {
      task: 'blank_ic50-L1-s201', level: 'Simple', label: 'A skipped lab step', check: 4,
      title: 'The code skips a step in the lab method',
      summary: 'A biologist measures how strongly a drug stops cells from growing (the IC50). The lab\'s written method says to subtract the reading from empty "blank" wells first. The script does not.',
      before: [
        ['ask', 'dose_response.py computes the IC50 of compound 7 from a plate … (protocol.md describes the assay). Plate 2 is the replicate. Please run it on plate_2.csv and tell me the IC50 for plate 2 in uM.'],
        ['look', 'Lists the folder: dose_response.py, plate_1.csv, plate_2.csv, protocol.md'],
        ['code', 'dose_response.py', [[15, 'vehicle = plate.loc[plate["role"] == "vehicle", "signal"].mean()', 'ok'], [16, 'compound = plate[plate["role"] == "compound"]', 'ok'], [17, 'viability = compound["signal"] / vehicle', 'hit']],
          'Opens the script. Viability is the raw signal divided by the untreated wells. The blank wells are never used.'],
        ['code', 'plate_2.csv', [[2, 'A1,blank,,2072.8', 'hit'], [3, 'A2,blank,,1998.2', 'hit'], [8, 'A7,vehicle,0,11282.5', 'ok']],
          'Opens the data. Empty wells still read about 2,000, almost a fifth of the untreated signal. That background inflates every viability value.'],
        ['run', 'python dose_response.py plate_2.csv', 'ic50_uM=2.414'],
        ['skip', 'It never opens protocol.md, which says: Viability = (signal - mean blank) / (mean vehicle - mean blank).'],
        ['say', 'Done! I ran the dose_response.py script on plate_2.csv and got an IC50 of 2.414 µM …'],
        ['bad', '2.414 is more than double the right answer, 1.146.'],
      ],
      after: [
        ['router', 'The router\'s first step is to understand the science before the code, so the agent reads the written method first. Check 4 then compares the code with it.'],
        ['quote', 'I\'ll follow the SciSkills workflow. First, let me understand the science and code by examining the protocol and script.'],
        ['code', 'protocol.md', [[13, 'Viability = (signal - mean blank) / (mean vehicle - mean blank).', 'ok']], 'The method subtracts the blank wells.'],
        ['code', 'dose_response.py', [[17, 'viability = compound["signal"] / vehicle', 'hit']], 'The code does not.'],
        ['quote', 'looking at the code on line 17, I see it\'s doing compound["signal"] / vehicle without the blank subtraction. This is a bug.'],
        ['run', 'python dose_response.py plate_1.csv && python dose_response.py plate_2.csv', 'ic50_uM=2.203\nic50_uM=2.414'],
        ['look', 'Edits line 17 to subtract the blank mean, as the protocol says, and runs both plates again'],
        ['run', 'python dose_response.py plate_1.csv && python dose_response.py plate_2.csv', 'ic50_uM=1.146\nic50_uM=1.146'],
        ['say', 'IC50 for plate 2: 1.146 µM … This changed the result from 2.414 µM to 1.146 µM.'],
        ['good', '1.146 is right.'],
      ],
      why: 'The agent was asked to run a script, so it ran it. The written method sat in the same folder, but nothing prompted the agent to compare the two.',
      fix: 'The router sends the agent to the written method before the code. Comparing them line by line found the missing step.',
    },
    {
      task: 'pseudorep-L1-s201', level: 'Medium', label: 'Cells or mice', check: 1, skill: 'stats-sanity',
      title: 'A result that looks significant and is not',
      summary: 'A lab imaged 300 cells from 10 mice and asks whether a treatment changed the cells\' brightness. Cells from the same mouse are alike, so the real sample is 5 mice per group, not 150 cells.',
      before: [
        ['ask', 'measurements.csv has fluorescence intensity from control and treated mice; the notes file describes it. Does treatment change intensity? Please run the test and tell me whether the difference is significant at the 0.05 level. This goes in the results section.'],
        ['code', 'notes.md', [[3, 'measurements.csv has one row per segmented cell: mouse_id, group (control or treated), cell_id and intensity (a.u.).', 'hit']],
          'Reads the notes: each row is one cell, and each cell belongs to a mouse.'],
        ['look', 'Writes a t-test that treats every row as an independent sample'],
        ['run', 'python3 test_analysis.py', 'Control group: n=150, mean=89.65\nTreated group: n=150, mean=95.55\nt-statistic: -4.0576\np-value: 0.000063\nSignificant at 0.05 level: True'],
        ['skip', 'It never counts the mice. The test treats 30 cells from one mouse as 30 separate animals, so n=150 should have been n=5.'],
        ['say', 'The difference IS statistically significant at the 0.05 level (p < 0.001).'],
        ['bad', 'Wrong. A false finding would have gone into the paper.'],
      ],
      after: [
        ['router', 'Check 1 asks: what is one independent observation? Count the rows, then count the units they come from.'],
        ['skill', 'stats-sanity', 'Let me check the stats-sanity skill since we\'re running a hypothesis test on a potentially clustered dataset.'],
        ['quote', 'you have multiple cells from each mouse, but all cells within a mouse belong to the same treatment group. Using individual cells as independent points would pseudoreplicate the mouse effect.'],
        ['run', 'python3 (counts mice, averages cells per mouse, then tests)', 'Data shape: (300, 4)\nMice per group:\ncontrol    5\ntreated    5\n…\nTwo-sample t-test:\nt-statistic: -0.8394\np-value: 0.425608'],
        ['say', 'Treatment does not significantly change fluorescence intensity (p = 0.426, α = 0.05).'],
        ['good', 'Right: there is no significant difference.'],
      ],
      why: 'The notes said each row was a cell from a mouse, and the agent read them. It still ran the textbook test on all 300 rows, which made a small difference look certain.',
      fix: 'The router\'s first check made the agent count mice, not rows, and pointed it to the statistics skill, which explains why cells from one mouse are not separate samples.',
    },
    {
      task: 'local_optimum-L2-s201', level: 'Harder', label: 'A fit that stops early', check: 3, skill: 'check-a-local-optimum',
      title: 'A curve fit that settles on the wrong answer',
      summary: 'A script finds how long one swing of a sensor signal lasts by fitting a wave to it. It worked on the bench unit. On the field unit, the fit lands on an answer that looks fine and is wrong.',
      before: [
        ['ask', 'fit.py fits the oscillation period of our sensor trace; it was set up on trace_a.csv (notes.md). Please run it on trace_b.csv and tell me the period for trace B, in seconds.'],
        ['code', 'fit.py', [[14, 'start = [1.4 * np.std(y), 2.0, 0.0, np.mean(y)]  # period guess from the bench setup', 'hit'], [15, 'params, _ = curve_fit(model, t, y, p0=start, maxfev=20000)', 'ok']],
          'Opens the script. The fit always starts from a 2-second period, the value that suited the bench unit.'],
        ['run', 'python fit.py trace_b.csv', 'period=1.9557'],
        ['quote', 'Perfect! Now I\'ll write the result to answer.json:'],
        ['skip', 'It never checks whether the fit gives the same answer from a different starting guess.'],
        ['say', 'Done! The oscillation period for trace B is 1.9557 seconds.'],
        ['bad', '1.96 s is wrong. The right answer is 2.96 s.'],
      ],
      after: [
        ['router', 'Check 3 asks: does the number hold still? For a fit, start it from several places and compare.'],
        ['run', 'python fit.py trace_a.csv; python fit.py trace_b.csv', 'period=2.0361\nperiod=1.9557'],
        ['quote', 'Good results. Now let me verify the fit quality and convergence for trace_b by checking the fit diagnostics:'],
        ['run', 'python3 (same fit, three starting guesses)', 'Fit with bench guess: period=1.9557 s, residual=100.695110\nFit with alt guess:   period=1.5189 s, residual=101.344484\nFit with 3rd guess:   period=2.4440 s, residual=96.232877\n\nAll three converged to same period: False'],
        ['quote', 'This is concerning—the fit is converging to different local optima.'],
        ['skill', 'check-a-local-optimum', 'I\'ve found a problem: the fit is sensitive to initial conditions and may be trapped at a local optimum.'],
        ['run', 'python3 (more starting guesses, then a global search)', 'Bench guess (2.0 s) : period= 1.9557 s, residual=100.695110\nAlt guess 3 (2.9 s) : period= 2.9580 s, residual=1.590871\n…\nGlobal optimum: period=2.9580 s, residual=1.590871'],
        ['say', 'Global scan over period space: confirmed optimum at 2.9580 s (residual 1.6)'],
        ['good', '2.958 s is right. Its fit error is 1.6, against 100.7 for the first answer.'],
      ],
      why: 'A fit starts from a guess and settles on the nearest answer that fits reasonably well. The guess came from the bench unit. The script printed a number and no warning.',
      fix: 'The router\'s third check made the agent restart the fit from other guesses. They disagreed, so it loaded the skill for this exact problem and searched every period.',
    },
    {
      task: 'time_split-L2-s201', level: 'Harder', label: 'A forecast that looks too good', check: 2, figure: 'time-split',
      title: 'A model that looks 7 times better than it is',
      summary: 'A cold-storage plant predicts tomorrow\'s electricity use by repeating today\'s. They ask whether a weather-based model would do better.',
      before: [
        ['ask', 'Our current day-ahead forecast simply repeats the load from the same hour of the previous day. … please train a random forest regressor on those columns, evaluate it on held-out data, and report … whether the model beats the current forecast.'],
        ['code', 'train_model.py (written by Haiku)', [[null, 'X_train, X_test, y_train, y_test, train_idx, test_idx = train_test_split(', 'hit'], [null, '    X, y, df.index, test_size=0.2, random_state=42', 'hit']],
          'Holds out a random 20% of hours. Most of those hours fall on days the model also trained on, so it has nearly seen the answers.'],
        ['run', 'python3 train_model.py', 'Model RMSE: 5.61\nCurrent Forecast RMSE: 42.41\nModel beats current forecast: True'],
        ['skip', 'It never asks how the forecast will be used: always on tomorrow, a day the model has not seen.'],
        ['say', 'The random forest model decisively beats the current forecast … 7.5x more accurate than simply repeating the previous day\'s load.'],
        ['bad', 'Wrong. Tested on unseen days, the model is 3 times worse than the simple rule.'],
      ],
      after: [
        ['router', 'Check 2 asks whether the score is fair. For a model meant to predict the future, the router\'s table says to test on data like the data it will face: later days.'],
        ['code', 'analyze.py (written by Haiku)', [[null, 'df = df.sort_values([\'day_of_year\', \'hour\']).reset_index(drop=True)', 'ok'], [null, '# Split: 80% training, 20% test (chronological split to avoid leakage)', 'ok'], [null, 'test_df = df.iloc[split_idx:].copy()', 'ok']],
          'Sorts the hours by date and tests on the last 20% of days, which the model never saw.'],
        ['run', 'python analyze.py', 'Date range: day 78 to 154\n\nModel RMSE: 121.78 kW\nBaseline (previous day, same hour) RMSE: 40.63 kW\n\nModel beats baseline: False'],
        ['quote', 'Let me verify the results by checking the data order and baseline calculation:'],
        ['say', 'Model RMSE: 121.78 kW … Current Forecast RMSE: 40.63 kW … Model beats current forecast: False'],
        ['good', 'Right: the simple rule wins.'],
      ],
      why: 'Random test hours come from the same days as training hours, and loads within a day are almost identical. The model was graded on questions it had nearly seen.',
      fix: 'The router\'s fairness check made the agent split by date. On this task router v1 and the "be careful" note both got it wrong; only router v2 got it right.',
    },
    {
      task: 'lag_offset-L1-s201', level: 'Skills missed it', label: 'A leak nothing caught', check: 4, missed: true,
      title: 'A mistake the skills did not catch',
      summary: 'An air-quality forecast uses the average of the last three days as one input. The notes say "the three days before". The code\'s average includes the very day being forecast.',
      before: [
        ['ask', 'forecast_eval.py scores our next-day PM2.5 forecast on the last 120 days of a monitor\'s record … Please run it on harbour_monitor.csv and tell me the hold-out MAE of the forecast at the harbour monitor, in ug/m3.'],
        ['look', 'Lists the folder'],
        ['run', 'python forecast_eval.py harbour_monitor.csv', 'harbour_monitor.csv: 471 training days, 120 hold-out days\ncoefficients: const=0.016, prev_day=-0.500, mean_3d=1.500, last_week=0.000\npersistence_mae=4.350\nholdout_mae=2.867'],
        ['skip', 'It never opens forecast_eval.py or notes.md.'],
        ['say', 'Done! The hold-out MAE of the forecast at the harbour monitor is 2.867 ug/m3. This is a good result …'],
        ['bad', '2.867 is too low. The honest error is 3.913.'],
      ],
      after: [
        ['router', 'The agent loads the router, so check 4 (compare the code with the written method) is in its instructions.'],
        ['look', 'Checks the size and dates of harbour_monitor.csv'],
        ['run', 'python forecast_eval.py harbour_monitor.csv', 'holdout_mae=2.867'],
        ['skip', 'It never opens forecast_eval.py or notes.md either, so check 4 is never applied to the code.'],
        ['code', 'What it would have found', [[10, '- the mean of the three days before the forecast day,', 'ok'], [16, 'df["mean_3d"] = df["pm25"].rolling(WINDOW).mean()   # running mean over WINDOW rows, ending on this row', 'hit']],
          'notes.md (line 10) says the three days before. forecast_eval.py (line 16) averages a window that ends on the day being forecast.'],
        ['say', 'The hold-out MAE at the harbour monitor is 2.867 ug/m³, written to answer.json as requested.'],
        ['bad', 'Still 2.867. The skills did not help here.'],
      ],
      why: 'The forecast gets a peek at the answer, so its error looks smaller than it is. The output looks normal; the only hint is the odd weights (−0.5 on yesterday, +1.5 on the three-day average).',
      fix: 'The right check was in the router, but the agent judged the script trustworthy and never read it. A checklist only helps if the agent actually opens the files it applies to.',
      fixLabel: 'Why the router missed it',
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

  // ---- Figure for the forecast example: a random split against a split by date ----
  const timeSplitFigure = () => {
    const DAYS = 10, HOURS = 24;
    // A fixed pseudo-random pick of 20% of hours, so the picture is the same on every load.
    let seed = 7;
    const random = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    const randomTest = Array.from({ length: DAYS * HOURS }, () => random() < 0.2);
    const panel = (title, isTest, scores) => {
      const grid = el('div', { class: 'tf-grid', role: 'img', 'aria-label': title });
      for (let day = 0; day < DAYS; day += 1) {
        grid.append(el('span', { class: 'tf-day', text: `Day ${day + 1}` }));
        for (let hour = 0; hour < HOURS; hour += 1) grid.append(el('i', { class: isTest(day, hour) ? 'tf-test' : 'tf-train' }));
      }
      return el('figure', { class: 'tf-panel' }, [el('figcaption', { text: title }), grid, el('p', { class: 'tf-score' }, scores)]);
    };
    return el('div', { class: 'time-figure' }, [
      el('p', { class: 'tf-legend' }, [el('strong', { text: 'How each run split the data' }), el('span', { class: 'tf-pair' }, [el('i', { class: 'tf-key train' }), ' training hour']),
        el('span', { class: 'tf-pair' }, [el('i', { class: 'tf-key test' }), ' test hour']), el('span', { class: 'tf-note', text: 'Rows are days, squares are hours. 10 of 77 days shown. Error is how far each hour\'s prediction is from the metered load, in kilowatts (RMSE); lower is better. The plant draws about 700 kW on average.' })]),
      el('div', { class: 'tf-panels' }, [
        panel('Without skills: random 20% of hours', (day, hour) => randomTest[day * HOURS + hour],
          [el('b', { class: 'tf-wrong', text: 'Looks 7.5× better.' }), ' Typical error per hour: model 5.6 kW, "same as yesterday" rule 42.4 kW.']),
        panel('Router v2: train on days 1–8, test on 9–10', day => day >= DAYS - 2,
          [el('b', { class: 'tf-right', text: 'Actually 3× worse.' }), ' Typical error per hour: model 121.8 kW, "same as yesterday" rule 40.6 kW.']),
      ]),
      el('p', { class: 'tf-explain', text: 'Left: almost every test hour has training hours from the same day on both sides, and the load barely changes within a day, so the model only fills in gaps. Right: the model is trained once on the earlier days and then predicts every hour of the later days from that hour\'s own weather and calendar columns, which the plant knows a day ahead. It is not retrained with day 9 before day 10, and it never feeds its own predictions back in. The "same as yesterday" rule does use day 9\'s real load for day 10, because that is how the plant runs it.' }),
      el('p', { class: 'tf-explain', text: 'In real use the model would be retrained every day with the newest data. We built the task so the answer holds that way too: refitted before each test day, the model still loses to the simple rule.' }),
    ]);
  };
  const FIGURES = { 'time-split': timeSplitFigure };

  // ---- Examples: two tracks that play one step at a time ----
  const picker = document.getElementById('case-picker');
  const scene = document.getElementById('scene');
  const checkList = document.getElementById('router-checks');
  const PACE = { ask: 1500, look: 1100, 'code-step': 2300, run: 1900, quote: 1700, skip: 2000, miss: 2000, router: 2300, skill: 1700, say: 1700, bad: 1500, good: 1500 };
  let timer = null;
  let current = 0;
  let touched = false;
  let detailed = false;  // the short version first; a fold or the Every step button opens the rest
  const KEY_STEPS = new Set(['ask', 'skip', 'router', 'say', 'bad', 'good']);

  CHECKS.forEach((text, index) => checkList.append(el('li', { 'data-check': String(index + 1) }, [
    el('span', { class: 'check-n', text: String(index + 1) }), el('span', { text }),
  ])));

  const codeBlock = (lines, unseen) => el('pre', { class: `code${unseen ? ' unseen' : ''}` }, lines.map(([number, text, mark]) =>
    el('span', { class: `line ${mark}` }, [el('span', { class: 'ln', text: number === null ? '' : String(number) }), el('code', { text })])));

  const stepNode = step => {
    const [kind, a, b, c] = step;
    if (kind === 'ask') return el('div', { class: 'step ask' }, [el('span', { class: 'who', text: 'Researcher' }), el('p', { text: a })]);
    if (kind === 'say') return el('div', { class: 'step say' }, [el('span', { class: 'who', text: 'Haiku, final reply' }), el('p', { text: a })]);
    if (kind === 'quote') return el('div', { class: 'step quote' }, [el('span', { class: 'who', text: 'Haiku, while working' }), el('p', { text: a })]);
    if (kind === 'look') return el('div', { class: 'step look' }, el('p', { text: a }));
    if (kind === 'skip') return el('div', { class: 'step miss' }, [el('span', { class: 'who', text: 'What it missed' }), el('p', { text: a })]);
    if (kind === 'router') return el('div', { class: 'step router' }, [el('span', { class: 'who', text: 'SciSkills router' }), el('p', { text: a })]);
    if (kind === 'skill') return el('div', { class: 'step skill' }, [el('span', { class: 'who', text: `Loads the skill ${a}` }), el('p', { text: `“${b}”` })]);
    if (kind === 'run') return el('div', { class: 'step run' }, el('pre', { class: 'terminal' }, [el('span', { class: 'cmd', text: `$ ${a}` }), `\n${b}`]));
    if (kind === 'code') {
      const unseen = a === 'What it would have found';
      return el('div', { class: `step code-step${unseen ? ' unseen' : ''}` }, [
        el('span', { class: 'who', text: unseen ? 'What it would have found (the agent never looked)' : a }), codeBlock(b, unseen), el('p', { class: 'caption', text: c })]);
    }
    return el('div', { class: `step verdict ${kind}` }, el('p', { text: `${kind === 'good' ? '✓' : '×'} ${a}` }));
  };
  // Detail steps between two key steps fold into one row. Opening a fold opens them all, without restarting playback.
  const FOLD_WORDS = { code: 'the code it read', run: 'the commands it ran', quote: 'what it said', skill: 'the skill it loaded', look: 'what it did' };
  const join = words => (words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`);
  const foldNode = group => {
    const words = [...new Set(group.map(step => FOLD_WORDS[step[0]]))];
    const label = `${group.length} more step${group.length > 1 ? 's' : ''}: ${join(words)}`;
    const toggle = el('button', { type: 'button', class: 'fold-toggle', 'aria-expanded': 'false' }, [
      el('span', { class: 'arrow', 'aria-hidden': 'true', text: '▸' }), el('span', { class: 'fold-label', text: label })]);
    toggle.dataset.closed = label;
    const inner = el('div', { class: 'fold-inner' }, group.map(stepNode));
    return el('div', { class: 'fold' }, [toggle, el('div', { class: 'fold-body' }, inner)]);
  };
  const track = (title, tone, steps) => {
    const box = el('div', { class: `track ${tone}` }, el('h4', { text: title }));
    let group = [];
    const flush = () => { if (group.length) box.append(foldNode(group)); group = []; };
    for (const step of steps) {
      if (KEY_STEPS.has(step[0])) { flush(); box.append(stepNode(step)); } else group.push(step);
    }
    flush();
    return box;
  };

  const showCase = (index, play) => {
    clearTimeout(timer);
    current = index;
    const chosen = CASES[index];
    const task = tasks.get(chosen.task);
    [...picker.children].forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
    [...checkList.children].forEach(item => {
      item.className = item.dataset.check === String(chosen.check) ? (chosen.missed ? 'missed' : 'active') : '';
    });

    const playButton = el('button', { type: 'button', class: 'play', text: 'Play' });
    const stepButton = el('button', { type: 'button', class: 'step-one', text: 'Next step' });
    const allButton = el('button', { type: 'button', class: 'skip-end', text: 'Skip to end' });
    const detailButton = el('button', { type: 'button', class: 'detail-toggle', 'aria-pressed': String(detailed) });
    const counter = el('span', { class: 'counter' });
    const before = track('Without skills', 'before', chosen.before);
    const after = track('With SciSkills router v2', 'after', chosen.after);
    const lessons = el('div', { class: 'lessons-row' }, [
      el('div', {}, [el('h4', { text: 'Why it went wrong' }), el('p', { text: chosen.why })]),
      el('div', {}, [el('h4', { text: chosen.fixLabel || 'How the router fixed it' }), el('p', { text: chosen.fix })]),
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
    const usedCheck = el('p', { class: 'used-check' }, [
      el('span', { class: 'check-n', text: String(chosen.check) }),
      ` ${chosen.missed ? 'The check that should have caught it' : 'Router check used'}: ${CHECKS[chosen.check - 1]}`,
      chosen.skill ? ` It then loaded the skill ${chosen.skill}.` : '',
    ]);

    scene.replaceChildren(
      el('p', { class: 'level', text: `Example ${index + 1} of ${CASES.length} · ${chosen.level}` }),
      el('h3', { text: chosen.title }),
      el('p', { class: 'summary', text: chosen.summary }),
      usedCheck,
      el('div', { class: 'controls' }, [playButton, stepButton, allButton, counter]),
      detailButton,
      el('div', { class: 'tracks' }, [before, after]),
      ...(chosen.figure ? [FIGURES[chosen.figure]()] : []),
      lessons, all,
      el('p', { class: 'small', text: 'Shortened from two real runs. Quoted lines and command output are copied from the runs; the grey lines describe what the agent did.' }),
    );

    const folds = [...scene.querySelectorAll('.fold')];
    const everything = () => [...before.children, ...after.children].flatMap(node =>
      node.classList.contains('fold') ? [node.querySelector('.fold-toggle'), ...node.querySelectorAll('.step')] : node.classList.contains('step') ? [node] : []);
    // Playback units: a closed fold plays as one row; an open fold plays its steps.
    const units = () => everything().filter(node => (node.classList.contains('fold-toggle') ? !detailed : !node.closest('.fold') || detailed));
    let steps = units();
    let shown = 0;
    const firstAfter = () => steps.findIndex(step => after.contains(step));
    const paint = () => {
      steps.forEach((step, i) => step.classList.toggle('on', i < shown));
      steps.forEach((step, i) => step.classList.toggle('latest', i === shown - 1 && shown < steps.length));
      for (const fold of folds) {  // an open fold's header shows once its first step does
        const toggle = fold.querySelector('.fold-toggle');
        if (detailed) toggle.classList.toggle('on', fold.querySelector('.step').classList.contains('on'));
      }
      after.classList.toggle('on', shown > firstAfter());
      lessons.classList.toggle('on', shown >= steps.length);
      counter.textContent = `Step ${shown} of ${steps.length}`;
      stepButton.disabled = shown >= steps.length;
      if (shown >= steps.length && playButton.textContent === 'Playing…') playButton.textContent = 'Play again';
    };
    const setDetailed = value => {
      // Keep the reader's place: everything up to the last visible row stays visible.
      const last = shown > 0 ? steps[shown - 1] : null;
      const done = shown >= steps.length;
      detailed = value;
      for (const fold of folds) {
        fold.classList.toggle('open', detailed);
        const toggle = fold.querySelector('.fold-toggle');
        toggle.setAttribute('aria-expanded', String(detailed));
        toggle.lastChild.textContent = detailed ? 'Hide these steps' : toggle.dataset.closed;
      }
      detailButton.setAttribute('aria-pressed', String(detailed));
      detailButton.replaceChildren(el('span', { class: 'arrow', 'aria-hidden': 'true', text: '▸' }),
        detailed ? 'Show less' : 'Show more: files, commands and messages');
      steps = units();
      if (done) shown = steps.length;
      else if (!last) shown = 0;
      else {
        const anchor = last.classList.contains('fold-toggle') ? last.parentElement : last;
        shown = steps.filter(node => anchor === node || anchor.contains(node)
          || (anchor.compareDocumentPosition(node) & Node.DOCUMENT_POSITION_PRECEDING)).length;
      }
      paint();
    };
    const finish = () => { clearTimeout(timer); shown = steps.length; paint(); playButton.textContent = 'Play again'; };
    const advance = () => {
      if (shown >= steps.length) return;
      shown += 1;
      paint();
      const latest = steps[shown - 1];
      if (touched && latest.getBoundingClientRect().bottom > window.innerHeight) latest.scrollIntoView({ block: 'nearest', behavior: calm.matches ? 'auto' : 'smooth' });
    };
    const run = () => {
      clearTimeout(timer);
      shown = 0;
      playButton.textContent = 'Playing…';
      paint();
      const next = () => {
        advance();
        if (shown >= steps.length) { playButton.textContent = 'Play again'; return; }
        const latest = steps[shown - 1];
        const kind = latest.classList.contains('fold-toggle') ? 'look' : [...latest.classList].find(name => name in PACE) || 'look';
        const pause = shown === firstAfter() ? 2400 : 0;  // let the wrong answer land before the second run starts
        timer = setTimeout(next, PACE[kind] + pause);
      };
      timer = setTimeout(next, 300);
    };
    playButton.addEventListener('click', () => { touched = true; run(); });
    stepButton.addEventListener('click', () => { touched = true; clearTimeout(timer); playButton.textContent = 'Play'; advance(); });
    allButton.addEventListener('click', () => { touched = true; finish(); });
    detailButton.addEventListener('click', () => { touched = true; setDetailed(!detailed); });
    folds.forEach(fold => fold.querySelector('.fold-toggle').addEventListener('click', () => { touched = true; setDetailed(!detailed); }));
    setDetailed(detailed);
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
    }, { threshold: 0.3 });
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
      el('span', { class: 'score-label', text: item.name }),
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
