const token = location.hash.slice(1);
const by = id => document.getElementById(id);
const native = (kind, value) => window.webkit?.messageHandlers?.pad?.postMessage({kind, value});
const rgb = color => `rgb(${color.join(',')})`;
const keyLocations = ['leftKey', 'centerKey', 'rightKey'];
const threadLabels = {working: 'threadWorking', done: 'threadDone', error: 'threadError'};
let settings = {orientation: 'left', language: 'he'};
let savingPreferences = false;
applyLanguage(settings.language);
let current = null;
let currentID = null;
let answering = false;
let pendingConfirmation = null;
let lastSize = 0;
let pendingResize = false;

async function api(path, body) {
  const response = await fetch(path, {
    method: body ? 'POST' : 'GET',
    headers: {'X-Pad-Token': token, 'Content-Type': 'application/json'},
    ...(body ? {body: JSON.stringify(body)} : {}),
  });
  if (!response.ok) {
    throw new Error(response.status === 409 ? tr('expired') : tr('failed'));
  }
  return response.json();
}

function applyPreferences(next) {
  const languageChanged = next.language !== interfaceLanguage;
  settings = next;
  if (languageChanged) applyLanguage(settings.language);
  by('orientationSelect').value = settings.orientation;
  by('languageSelect').value = settings.language;
  by('devicePreview').classList.toggle('knob-left', settings.orientation === 'left');
  return languageChanged;
}

for (const name of ['orientation', 'language']) {
  const select = by(name + 'Select');
  select.addEventListener('change', async () => {
    savingPreferences = true;
    by('orientationSelect').disabled = true;
    by('languageSelect').disabled = true;
    try {
      applyPreferences(await api('/api/preferences', {[name]: select.value}));
    } catch (error) {
      applyPreferences(settings);
      by('detail').textContent = error.message;
      by('detail').hidden = false;
    } finally {
      savingPreferences = false;
      by('orientationSelect').disabled = false;
      by('languageSelect').disabled = false;
    }
  });
}

function node(tag, text = '', cls = '') {
  const element = document.createElement(tag);
  element.textContent = text;
  if (cls) element.className = cls;
  return element;
}

function openThread(id) {
  if (id) native('openThread', id);
}

function shortText(value, limit = 90) {
  const clean = String(value || '').replace(/https?:\/\/[^\s<>\])]+/g, '').replace(/\s+/g, ' ').trim();
  return clean.length > limit ? clean.slice(0, limit).trimEnd() + '…' : clean;
}

function resizeQuestion() {
  if (!currentID || pendingResize) return;
  pendingResize = true;
  requestAnimationFrame(() => {
    pendingResize = false;
    if (!currentID) return;
    const height = Math.ceil(by('question').getBoundingClientRect().height);
    if (Math.abs(height - lastSize) > 4) {
      lastSize = height;
      native('resizeQuestion', `${height}`);
    }
  });
}
new ResizeObserver(resizeQuestion).observe(by('question'));

function setAnswering(value) {
  answering = value;
  for (const button of by('choices').querySelectorAll('button')) button.disabled = value;
  by('textForm').querySelector('button').disabled = value;
}

function questionError(message) {
  by('questionError').textContent = message;
  by('questionError').hidden = !message;
  resizeQuestion();
}

function clearConfirmation() {
  pendingConfirmation = null;
  by('confirmation').hidden = true;
}

async function submitAnswer(choice, text = '', confirmed = false) {
  if (!current || answering) return;
  const requestID = current.id;
  if (choice.persistent && !confirmed) {
    pendingConfirmation = choice;
    by('confirmation').hidden = false;
    resizeQuestion();
    return;
  }
  clearConfirmation();
  questionError('');
  setAnswering(true);
  try {
    await api('/api/answer', {id: requestID, choice: choice.id, confirmed: !!choice.persistent, text});
    // Keep the old choices disabled until the server exposes the next request.
  } catch (error) {
    if (current?.id === requestID) {
      setAnswering(false);
      questionError(error.message);
    }
  }
}

by('confirmAnswer').addEventListener('click', () => {
  if (pendingConfirmation) submitAnswer(pendingConfirmation, '', true);
});
by('cancelConfirmation').addEventListener('click', () => {
  clearConfirmation();
  resizeQuestion();
});

by('textForm').addEventListener('submit', event => {
  event.preventDefault();
  const text = by('textAnswer').value.trim();
  if (text) submitAnswer({id: 'text'}, text);
});

function renderChoice(choice, index, count) {
  const button = node('button', '', 'choice');
  const indicator = node('span', '', 'choice-indicator');
  const swatch = node('span', count <= 3 ? String(index + 1) : '•', 'swatch');
  swatch.style.background = rgb(choice.color);
  indicator.append(swatch);
  const copy = node('span', '', 'choice-text');
  const label = node('strong', choice.label);
  label.dir = 'auto';
  copy.append(label);
  const hint = count <= 3 ? tr(keyLocations[index]) : '';
  const hold = choice.persistent ? tr('hold') : '';
  if (hint || hold || choice.note) copy.append(node('small', [hint, hold, choice.note].filter(Boolean).join(' · ')));
  button.append(indicator, copy);
  button.addEventListener('click', () => submitAnswer(choice));
  return button;
}

function renderQuestion(state, languageChanged) {
  const question = state.question;
  const observed = state.observed_questions?.[0];
  const id = question?.id || observed?.id || null;
  const changed = id !== currentID;
  current = question || null;
  by('dashboard').hidden = !!id;
  by('question').hidden = !id;
  if (changed) {
    clearConfirmation();
    currentID = id;
    lastSize = 0;
    native('attention', id || '');
  }
  if (!id) return;

  by('queue').textContent = state.queued > 1 ? tr('queue', {count: state.queued - 1}) : '';
  by('queue').hidden = state.queued <= 1;
  if (changed || languageChanged) {
    const permission = question?.source === 'permission_hook';
    by('questionKind').textContent = permission ? tr('permission') : tr('questionFromCodex');
    const project = question?.project || observed?.project || '';
    by('questionProject').textContent = shortText(project, 70);
    by('questionProject').hidden = !project;
    const title = permission ? question.title : question?.title || observed?.title || '';
    by('questionTitle').textContent = shortText(title, 110);
    by('questionTitle').hidden = !title || title === 'Codex' || title === project;
    by('prompt').textContent = question?.prompt || (observed?.questions || []).map(item => item.question || item.title || item.header || tr('answerNeeded')).join('\n\n');
    by('technicalText').textContent = question?.detail || '';
    by('technical').hidden = !question?.detail;
    if (changed) by('technical').open = false;
    by('choices').replaceChildren();
    if (changed) by('textAnswer').value = '';
    by('textForm').hidden = !question?.allow_text;
    const thread = question?.thread || observed?.thread;
    by('openQuestion').hidden = !thread;
    by('openQuestion').onclick = () => openThread(thread);
    if (question) {
      question.choices.forEach((choice, index) => by('choices').append(renderChoice(choice, index, question.choices.length)));
    } else {
      for (const item of observed?.questions || []) {
        for (const choice of item.options || []) by('choices').append(node('div', choice.label || choice.text || String(choice), 'observed-option'));
      }
    }
    setAnswering(changed ? false : answering);
    if (changed) {
      questionError('');
      window.scrollTo(0, 0);
    }
  }
  const padLocked = state.pad.connected && state.pad.locked;
  by('padLocked').hidden = !padLocked;
  by('choices').classList.toggle('keys-locked', !!padLocked);
  if (!question) {
    by('questionHint').textContent = tr('openOriginal');
  } else if (padLocked) {
    by('questionHint').textContent = tr('selectHere');
  } else if (!state.pad.connected || question.choices.length > 3) {
    by('questionHint').textContent = tr('selectHere');
  } else {
    by('questionHint').textContent = tr('selectPhysical');
  }
  resizeQuestion();
}

function renderDashboard(state) {
  const active = state.threads.filter(thread => thread.state === 'working').length;
  const unread = state.threads.filter(thread => thread.state === 'done' || thread.state === 'error').length;
  const idleMuted = state.mode === 'idle' && state.pad.idle_muted;
  by('mode').textContent = tr(idleMuted ? 'idleMuted' : state.mode);
  by('summary').textContent = tr('summary', {active, unread});
  by('connection').classList.toggle('online', state.pad.connected);
  by('connection').lastElementChild.textContent = state.pad.connected ? tr('usbConnected') : tr('usbDisconnected');
  const brightness = state.pad.master === undefined ? null : Math.round(state.pad.master / 255 * 100);
  by('brightness').textContent = brightness === null ? '—' : `${brightness}%`;
  by('brightnessMeter').style.width = `${brightness ?? 0}%`;
  by('lock').textContent = state.pad.locked === undefined ? tr('lockUnknown') : state.pad.locked ? tr('locked') : tr('unlocked');
  by('lock').classList.toggle('locked', !!state.pad.locked);
  state.colors.forEach((frameColor, index) => {
    const color = idleMuted ? [0, 0, 0] : frameColor;
    const key = by(`key${index}`);
    key.style.background = rgb(color);
    key.style.boxShadow = `0 0 16px rgba(${color.join(',')}, .24)`;
  });
  by('count').textContent = `${state.threads.length}`;
  const sessions = by('sessions');
  // Rebuild rows only when their content changes, preserving focus during polling.
  const sessionFingerprint = JSON.stringify([interfaceLanguage, state.threads]);
  if (sessions.dataset.fingerprint !== sessionFingerprint) {
    sessions.dataset.fingerprint = sessionFingerprint;
    sessions.replaceChildren();
    for (const thread of state.threads) {
      const row = node('div', '', 'session');
      const dot = node('span', '', `session-dot ${thread.state}`);
      const name = node('div', '', 'session-name');
      const title = node('strong', shortText(thread.project || thread.title, 52) || tr('session'));
      title.dir = 'auto';
      name.append(title);
      if (thread.project && thread.title) {
        const preview = node('p', shortText(thread.title));
        preview.dir = 'auto';
        name.append(preview);
      }
      const label = node('span', tr(threadLabels[thread.state] || thread.state), `session-state ${thread.state}`);
      const button = node('button', tr('open'), 'open-link');
      button.addEventListener('click', () => openThread(thread.id));
      row.append(dot, name, label, button);
      sessions.append(row);
    }
    if (!state.threads.length) sessions.append(node('p', tr('noSessions'), 'empty-state'));
  }
  const error = state.pad.error || state.error || '';
  by('detail').textContent = error;
  by('detail').hidden = !error;
}

async function poll() {
  try {
    const state = await api('/api/state');
    const languageChanged = state.settings && !savingPreferences ? applyPreferences(state.settings) : false;
    renderQuestion(state, languageChanged);
    if (!currentID) renderDashboard(state);
  } catch (error) {
    if (currentID) questionError(error.message);
    else {
      by('connection').classList.remove('online');
      by('connection').lastElementChild.textContent = tr('unavailable');
      by('detail').textContent = error.message;
      by('detail').hidden = false;
    }
  }
  setTimeout(poll, 300);
}
poll();
