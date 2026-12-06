'use strict';

const ui = JSON.parse(document.body.dataset.ui);
const form = document.querySelector('#converter');
const link = document.querySelector('#link');
const status = document.querySelector('#status');
const submit = document.querySelector('#convert');
const result = document.querySelector('#result');
const download = document.querySelector('#download');
let previousUrl;

const videoOptions = document.querySelector('#video-options');
const audioOptions = document.querySelector('#audio-options');
function updateQualityOptions() {
  const audio = form.elements.format.value === 'mp3';
  videoOptions.hidden = audio;
  audioOptions.hidden = !audio;
}

form.addEventListener('change', event => {
  if (event.target.name === 'format') updateQualityOptions();
});
updateQualityOptions();

function setStatus(message, error = false) {
  status.textContent = message;
  status.dataset.error = String(error);
  status.hidden = !message;
}

document.querySelector('#paste').addEventListener('click', async () => {
  try {
    link.value = (await navigator.clipboard.readText()).trim();
    link.focus();
  } catch {
    link.focus();
    setStatus(ui.paste_error);
  }
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  const format = form.elements.format.value;
  const quality = Number(document.querySelector(format === 'mp4' ? '#video-quality' : '#audio-quality').value);
  if (previousUrl) URL.revokeObjectURL(previousUrl);
  result.hidden = true;
  submit.disabled = true;
  setStatus(ui.busy);
  try {
    const response = await fetch('/api/convert', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: link.value.trim(), format, quality, authorized: document.querySelector('#authorized').checked })
    });
    if (!response.ok) {
      const messages = { 400: ui.invalid, 429: ui.capacity, 503: ui.unavailable, 504: ui.timeout };
      throw new Error(messages[response.status] || ui.failed);
    }
    const file = await response.blob();
    const filename = response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] || 'clip.' + format;
    previousUrl = URL.createObjectURL(file);
    download.href = previousUrl;
    download.download = filename;
    document.querySelector('#file-info').textContent = format.toUpperCase() + ' · ' + (file.size / (1024 * 1024)).toFixed(1) + ' MB';
    result.hidden = false;
    setStatus(ui.done);
    result.scrollIntoView({ block: 'nearest' });
  } catch (error) {
    setStatus(error instanceof TypeError ? ui.unavailable : error.message, true);
  } finally {
    submit.disabled = false;
  }
});
