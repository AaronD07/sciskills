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
      status.textContent = 'Copy unavailable. The command is selected; use your keyboard to copy.';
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
      ? 'Yes. Keep every sample from a patient together to test performance on new patients. Check that invariant in the notebook.'
      : 'Think about the claim: a held-out sample can still come from a patient seen in training. For new-patient evaluation, keep all samples from each patient together.';
  });
}
