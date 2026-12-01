'use strict';
for (const button of document.querySelectorAll('[data-copy]')) {
  const block = button.closest('.command');
  const code = block.querySelector('code');
  const status = block.querySelector('.copy-status');
  let resetTimer;
  let pending = false;

  button.addEventListener('click', async () => {
    if (pending) return;
    pending = true;
    clearTimeout(resetTimer);
    delete block.dataset.copyState;
    status.textContent = '';

    try {
      await navigator.clipboard.writeText(code.textContent);
      block.dataset.copyState = 'copied';
      status.textContent = 'Copied to clipboard.';
      resetTimer = setTimeout(() => {
        delete block.dataset.copyState;
        status.textContent = '';
      }, 1800);
    } catch {
      const selection = window.getSelection();
      if (selection) {
        const range = document.createRange();
        range.selectNodeContents(code);
        selection.removeAllRanges();
        selection.addRange(range);
      }
      block.dataset.copyState = 'manual';
      status.textContent = selection
        ? 'Text selected. Press Command+C on Mac or Ctrl+C on Windows or Linux.'
        : 'Select the text and copy it with your keyboard.';
    } finally {
      pending = false;
    }
  });
}
const question = document.getElementById('independence-question');
if (question) {
  const feedback = document.getElementById('question-feedback');
  question.addEventListener('change', () => { feedback.textContent = ''; });
  question.addEventListener('submit', event => {
    event.preventDefault();
    const answer = new FormData(question).get('unit');
    feedback.textContent = answer === 'patient'
      ? 'Correct. Keep every sample from a patient in the same set.'
      : 'The model may have seen other samples from that patient. Group samples by patient.';
  });
}

function openLinkedDisclosure() {
  const target = document.getElementById(location.hash.slice(1));
  if (target instanceof HTMLDetailsElement) target.open = true;
}

window.addEventListener('hashchange', openLinkedDisclosure);
openLinkedDisclosure();

for (const chart of document.querySelectorAll('[data-plot-switcher]')) {
  const buttons = chart.querySelectorAll('button[aria-controls]');
  for (const button of buttons) {
    button.addEventListener('click', () => {
      for (const option of buttons) {
        const active = option === button;
        option.setAttribute('aria-pressed', String(active));
        document.getElementById(option.getAttribute('aria-controls')).hidden = !active;
      }
    });
  }
}
