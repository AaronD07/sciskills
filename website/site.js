'use strict';
for (const button of document.querySelectorAll('[data-copy]')) {
  button.addEventListener('click', async () => {
    const block = button.closest('.command');
    const text = block.querySelector('code').textContent;
    const status = block.querySelector('.copy-status');
    try {
      await navigator.clipboard.writeText(text);
      status.textContent = 'Copied.';
    } catch {
      const selection = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(block.querySelector('code'));
      selection.removeAllRanges();
      selection.addRange(range);
      status.textContent = 'Selected. Use your copy shortcut.';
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
