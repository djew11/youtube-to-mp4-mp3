'use strict';

const ui = JSON.parse(document.body.dataset.ui);
const form = document.querySelector('#converter');
const link = document.querySelector('#link');
const status = document.querySelector('#status');
const submit = document.querySelector('#convert');
const result = document.querySelector('#result');
const download = document.querySelector('#download');

const videoFormats = new Set(['mp4', 'webm', 'mkv']);
const losslessFormats = new Set(['wav', 'flac']);
const qualityOptions = document.querySelector('#quality-options');
const videoOptions = document.querySelector('#video-options');
const audioOptions = document.querySelector('#audio-options');
function updateQualityOptions() {
  const format = form.elements.format.value;
  const video = videoFormats.has(format);
  qualityOptions.hidden = losslessFormats.has(format);
  videoOptions.hidden = !video;
  audioOptions.hidden = video;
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
  const quality = losslessFormats.has(format) ? undefined : Number(
    document.querySelector(videoFormats.has(format) ? '#video-quality' : '#audio-quality').value
  );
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
    const { job } = await response.json();
    let file;
    let networkFailures = 0;
    do {
      await new Promise(resolve => setTimeout(resolve, 3000));
      let progress;
      try {
        progress = await fetch('/api/jobs/' + encodeURIComponent(job));
      } catch (error) {
        if (++networkFailures >= 5) throw error;
        continue;
      }
      networkFailures = 0;
      if (!progress.ok) throw new Error(ui.failed);
      file = await progress.json();
    } while (!file || file.status === 'running');
    if (file.status !== 'ready') throw new Error(file.status === 'timeout' ? ui.timeout : ui.failed);
    download.href = file.download;
    download.download = file.filename;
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
