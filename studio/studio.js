const $ = (selector) => document.querySelector(selector);
const state = { runs: [], selectedRun: null, toastTimer: null, providers: {} };

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
}

async function api(url, options = {}) {
  const accessCode = sessionStorage.getItem('pidfactory-access-code') || '';
  const response = await fetch(url, { ...options, headers: { ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(accessCode ? { Authorization: `Bearer ${accessCode}` } : {}), ...(options.headers || {}) } });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function toast(message) {
  const box = $('#toast');
  box.textContent = message;
  box.classList.add('show');
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => box.classList.remove('show'), 3600);
}

function showView(name) {
  document.querySelectorAll('.view').forEach((view) => view.classList.toggle('active', view.id === `view-${name}`));
  document.querySelectorAll('.nav-item').forEach((button) => button.classList.toggle('active', button.dataset.view === name));
  $('#crumb').textContent = name === 'runs' ? 'RUNS & COMPARISONS' : name === 'generate' ? 'NEW GENERATION' : 'OVERVIEW';
  if (name === 'runs') renderRuns();
}

function num(value) { return Number.isFinite(Number(value)) ? Number(value) : 0; }
function percent(value) { return value == null ? '—' : `${Math.round(num(value) * 100)}%`; }

async function loadConfigs() {
  const configs = await api('/api/configs');
  $('#config').innerHTML = configs.map((config) => `<option value="${escapeHtml(config.id)}">${escapeHtml(config.id.replaceAll('_', ' '))}</option>`).join('');
  if (configs.some((config) => config.id === 'industrial_dense_v3')) $('#config').value = 'industrial_dense_v3';
}

async function loadStatus() {
  state.providers = await api('/api/status');
  $('#provider-status').innerHTML = `<i></i> ${escapeHtml(state.providers.openai_model)} key ${state.providers.openai_configured ? 'set' : 'missing'} · ${escapeHtml(state.providers.gemini_model)} key ${state.providers.gemini_configured ? 'set' : 'missing'}`;
  $('#provider-status').classList.toggle('configured', state.providers.openai_configured || state.providers.gemini_configured);
  $('#access-wrap').hidden = !state.providers.auth_required;
  if (state.providers.auth_required) $('#access-code').value = sessionStorage.getItem('pidfactory-access-code') || '';
  const keyPanelAvailable = state.providers.auth_required;
  document.querySelectorAll('[data-save-provider], [data-remove-provider], #openai-key, #gemini-key').forEach((control) => { control.disabled = !keyPanelAvailable; });
  const accessNote = $('#provider-dialog-access');
  accessNote.hidden = false;
  accessNote.textContent = keyPanelAvailable
    ? 'Enter the Render STUDIO_ACCESS_TOKEN in the workspace access code field above before saving keys.'
    : 'Key entry is locked because this service has no STUDIO_ACCESS_TOKEN. Set one in Render Dashboard → service → Environment, then redeploy and reload this page.';
  for (const provider of ['openai', 'gemini']) {
    const configured = state.providers[`${provider}_configured`];
    const source = state.providers[`${provider}_key_source`];
    $(`#${provider}-key-state`).textContent = configured ? `Configured ${source === 'session' ? 'temporarily in server memory' : 'on the server'}.` : 'Not configured.';
  }
}

async function updateProviderKey(provider, remove = false) {
  const input = $(`#${provider}-key`);
  const key = input.value;
  if (location.protocol !== 'https:' && !['localhost', '127.0.0.1'].includes(location.hostname)) { toast('Provider keys can only be sent over HTTPS.'); return; }
  try {
    const result = await api('/api/provider-key', { method: 'POST', body: JSON.stringify({ provider, ...(remove ? { remove: true } : { key }) }) });
    input.value = '';
    toast(result.message);
    await loadStatus();
  } catch (error) { toast(error.message); }
}

async function loadRuns() {
  try {
    state.runs = await api('/api/runs');
    renderOverview();
    renderRuns();
  } catch (error) { toast(error.message); }
}

function renderOverview() {
  const runs = state.runs;
  const tasks = runs.reduce((sum, run) => sum + num(run.task_count), 0);
  const evaluations = runs.reduce((sum, run) => sum + (run.evaluations || []).length, 0);
  const stats = [
    ['Generation runs', runs.length, 'Saved locally', '▦'],
    ['Tasks generated', tasks, 'Across visible runs', '⌘'],
    ['Evaluation outputs', evaluations, 'Real metric files', '↗'],
    ['Latest seed', runs.length ? (runs[0].seed ?? '—') : '—', runs.length ? runs[0].name : 'No runs yet', '⌁'],
  ];
  $('#workspace-stats').innerHTML = stats.map(([label, value, note, icon]) => `<article class="metric"><div class="metric-top"><span>${escapeHtml(label)}</span><i class="metric-icon">${icon}</i></div><div class="metric-value">${escapeHtml(value)}</div><div class="metric-note">${escapeHtml(note)}</div></article>`).join('');
  $('#recent-runs').innerHTML = runs.length ? runs.slice(0, 4).map((run) => `<div class="recent-item" data-open-run="${escapeHtml(run.name)}" role="button" tabindex="0"><span class="run-glyph">◷</span><div><div class="recent-name">${escapeHtml(run.name)}</div><div class="recent-meta">${escapeHtml(run.task_count)} tasks · seed ${escapeHtml(run.seed ?? '—')} · ${escapeHtml(run.created_at)}</div></div><span class="recent-chevron">→</span></div>`).join('') : '<div class="empty-inline">No generated runs yet. Start with a profile and seed.</div>';
  document.querySelectorAll('[data-open-run]').forEach((item) => {
    const open = () => { state.selectedRun = item.dataset.openRun; showView('runs'); renderRuns(); };
    item.addEventListener('click', open);
    item.addEventListener('keydown', (event) => { if (event.key === 'Enter' || event.key === ' ') open(); });
  });
  const selector = $('#chart-run');
  const previous = selector.value;
  selector.innerHTML = runs.map((run) => `<option value="${escapeHtml(run.name)}">${escapeHtml(run.name)}</option>`).join('') || '<option value="">No runs yet</option>';
  if (runs.some((run) => run.name === previous)) selector.value = previous;
  renderChart();
}

function renderChart() {
  const run = state.runs.find((item) => item.name === $('#chart-run').value);
  const evaluations = (run?.evaluations || []).filter((item) => item.accuracy_scored != null);
  if (!evaluations.length) {
    $('#comparison-chart').innerHTML = '<div class="chart-empty"><div><strong>No scored evaluations in this run</strong>Use the mock evaluation to check the scoring and comparison flow, or run a model from the CLI.</div></div>';
    return;
  }
  $('#comparison-chart').innerHTML = evaluations.map((item) => `<div class="chart-row"><span class="chart-name" title="${escapeHtml(item.model || item.label || item.name)}">${escapeHtml(item.model || item.label || item.name)}</span><div class="bar-track"><div class="bar-fill" style="width:${Math.max(0, Math.min(100, num(item.accuracy_scored) * 100))}%"></div></div><span class="chart-value">${percent(item.accuracy_scored)}</span></div>`).join('');
}

function renderRuns() {
  const runs = state.runs;
  if (!state.selectedRun && runs.length) state.selectedRun = runs[0].name;
  $('#run-count').textContent = runs.length;
  $('#run-list').innerHTML = runs.length ? runs.map((run) => `<button class="run-option ${run.name === state.selectedRun ? 'selected' : ''}" data-select-run="${escapeHtml(run.name)}"><strong>${escapeHtml(run.name)}</strong><small>${escapeHtml(run.task_count)} tasks · seed ${escapeHtml(run.seed ?? '—')} · ${escapeHtml(run.created_at)}</small><span class="run-tags"><i class="tiny-tag">${escapeHtml(run.profile)}</i>${run.has_validation ? '<i class="tiny-tag ok">validated</i>' : '<i class="tiny-tag">validation pending</i>'}<i class="tiny-tag">${(run.evaluations || []).length} evaluations</i></span></button>`).join('') : '<div class="empty-inline">No runs found in the local runs folder.</div>';
  document.querySelectorAll('[data-select-run]').forEach((button) => button.addEventListener('click', () => { state.selectedRun = button.dataset.selectRun; renderRuns(); renderRunDetail(); }));
  renderRunDetail();
}

async function renderRunDetail() {
  const run = state.runs.find((item) => item.name === state.selectedRun);
  if (!run) {
    $('#run-detail').innerHTML = '<div class="empty-state"><div class="empty-mark">↗</div><h2>Select a run to inspect</h2><p>Questions, diagrams, validation status, and saved evaluation scores appear here.</p></div>';
    return;
  }
  $('#run-detail').innerHTML = `<div class="detail-top"><div><div class="eyebrow">GENERATION RUN · ${escapeHtml(run.profile)}</div><h2>${escapeHtml(run.name)}</h2><p>Created ${escapeHtml(run.created_at)} · configured seed ${escapeHtml(run.seed ?? '—')}</p></div><div class="detail-actions"><button class="small-button" data-action="validate">✓ Validate saved run</button><button class="small-button" data-action="evaluate">↗ Mock evaluation</button><button class="small-button cloud-action" data-action="openai" ${state.providers.openai_configured ? '' : 'disabled'} title="Paid API call · maximum $2 for this evaluation">GPT-4o mini · 5 tasks</button><button class="small-button cloud-action" data-action="gemini" ${state.providers.gemini_configured ? '' : 'disabled'} title="Maximum $2 estimated cost; free tier may apply">Gemini 2.5 Flash · 5 tasks</button></div></div><div class="provider-note">Live calls send diagram images and questions to the selected provider. GPT-4o mini is paid; Gemini 2.5 Flash may be free on eligible Google projects. Each evaluation has a $2 estimated-cost cap.</div><div class="detail-stats"><div class="detail-stat"><span>Accepted tasks</span><strong>${escapeHtml(run.task_count)}</strong></div><div class="detail-stat"><span>Saved validation</span><strong>${run.has_validation ? 'Passed' : 'Pending'}</strong></div><div class="detail-stat"><span>Evaluations</span><strong>${(run.evaluations || []).length}</strong></div></div><div class="eval-heading">Evaluation comparison</div><div id="detail-evaluations"></div><div class="task-browser-title"><strong>Generated questions &amp; diagrams</strong><span>Difficulty shown as raw structural factors</span></div><div id="run-tasks" class="task-grid compact"><div class="empty-inline">Loading saved tasks…</div></div>`;
  renderEvaluationRows(run);
  document.querySelectorAll('[data-action]').forEach((button) => button.addEventListener('click', () => runAction(button.dataset.action, run.name, button)));
  try {
    const tasks = await api(`/api/runs/${encodeURIComponent(run.name)}/tasks`);
    if (state.selectedRun !== run.name) return;
    $('#run-tasks').innerHTML = tasks.map((task) => { const factors = Object.entries(task.difficulty || {}).filter(([, value]) => Number.isFinite(Number(value))).slice(0, 4).map(([key, value]) => `${key.replaceAll('_', ' ')} ${value}`).join(' · '); return `<article class="task-card"><img src="${escapeHtml(task.image)}" loading="lazy" alt="Generated synthetic process diagram for ${escapeHtml(task.task_id)}"><div class="task-card-body"><strong>${escapeHtml(task.task_id)} · ${escapeHtml(task.family)}</strong><p>${escapeHtml(task.question)}</p><small class="difficulty-factors">Structural factors: ${escapeHtml(factors || 'not recorded')}</small></div></article>`; }).join('') || '<div class="empty-inline">No task records are available.</div>';
  } catch (error) { $('#run-tasks').innerHTML = `<div class="empty-inline">Could not load tasks: ${escapeHtml(error.message)}</div>`; }
}

function renderEvaluationRows(run) {
  const evaluations = run.evaluations || [];
  $('#detail-evaluations').innerHTML = evaluations.length ? evaluations.map((item) => { const errors = num(item.state_counts?.request_error); const scored = num(item.denominators?.scored); const value = item.accuracy_scored == null ? `${scored} scored · ${errors} errors` : percent(item.accuracy_scored); return `<div class="eval-row"><span title="${escapeHtml(item.model || item.label || item.name)}">${escapeHtml(item.model || item.label || item.name)}</span><div class="eval-track"><i style="width:${Math.max(0, Math.min(100, num(item.accuracy_scored) * 100))}%"></i></div><span class="chart-value">${escapeHtml(value)}</span></div>`; }).join('') : '<div class="empty-inline">No evaluation metrics saved yet.</div>';
}

async function watchJob(jobId, onComplete) {
  for (;;) {
    const job = await api(`/api/jobs/${jobId}`);
    if (job.state === 'complete') { onComplete(job); return; }
    if (job.state === 'failed') throw new Error(job.message || 'The operation failed.');
    await new Promise((resolve) => setTimeout(resolve, 800));
  }
}

async function runAction(action, runName, button) {
  const original = button.textContent;
  button.disabled = true;
  button.textContent = action === 'validate' ? 'Validating…' : 'Scoring…';
  try {
    const live = action === 'openai' || action === 'gemini';
    const endpoint = action === 'validate' ? '/api/validate' : action === 'evaluate' ? '/api/evaluate' : '/api/evaluate-model';
    const { job_id } = await api(endpoint, { method: 'POST', body: JSON.stringify({ run: runName, ...(live ? { provider: action, count: 5 } : {}) }) });
    await watchJob(job_id, async (job) => { await loadRuns(); const metrics = job.result?.result; const failures = num(metrics?.state_counts?.request_error); const scored = num(metrics?.denominators?.scored); if (action === 'validate') toast('Saved artifact validation completed.'); else if (failures && !scored) toast(`${action.toUpperCase()} request failed. See saved evaluation status and check the provider/model settings.`); else toast(`${live ? action.toUpperCase() : 'Mock'} evaluation finished · ${scored} scored · ${failures} request errors.`); });
  } catch (error) { toast(error.message); }
  finally { button.disabled = false; button.textContent = original; }
}

async function generate(event) {
  event.preventDefault();
  const button = $('#generate-button');
  button.disabled = true;
  button.textContent = 'Starting generation…';
  $('#generation-result').hidden = true;
  try {
    const payload = { config: $('#config').value, seed: Number($('#seed').value), count: Number($('#count').value), run_name: $('#run-name').value.trim() };
    const { job_id, run } = await api('/api/generate', { method: 'POST', body: JSON.stringify(payload) });
    $('#generation-result').hidden = false;
    $('#generation-result').innerHTML = `<div class="result-head"><span class="result-check">↻</span><div><h2>Generating ${escapeHtml(run)}</h2><p>Building diagrams, graph-grounded questions, answers, and running saved-artifact validation…</p></div></div>`;
    await watchJob(job_id, async (job) => {
      await loadRuns();
      const result = job.result || {};
      $('#generation-result').innerHTML = `<div class="result-head"><span class="result-check">✓</span><div><h2>Run ready · ${escapeHtml(result.accepted ?? payload.count)} tasks</h2><p>${escapeHtml(result.attempts ?? '—')} generation attempts · seed ${escapeHtml(payload.seed)} · saved artifact validation complete.</p></div></div><div class="result-links"><button class="small-button" id="inspect-new-run">Inspect questions, diagrams &amp; comparisons</button></div><div id="new-task-gallery" class="task-grid"></div>`;
      $('#inspect-new-run').addEventListener('click', () => { state.selectedRun = result.run; showView('runs'); });
      const tasks = await api(`/api/runs/${encodeURIComponent(result.run)}/tasks`);
      $('#new-task-gallery').innerHTML = tasks.slice(0, 8).map((task) => `<article class="task-card"><img src="${escapeHtml(task.image)}" loading="lazy" alt="Generated synthetic process diagram for ${escapeHtml(task.task_id)}"><div class="task-card-body"><strong>${escapeHtml(task.task_id)} · ${escapeHtml(task.family)}</strong><p>${escapeHtml(task.question)}</p></div></article>`).join('');
      toast(`Generation complete: ${result.accepted ?? payload.count} tasks saved and validated.`);
    });
  } catch (error) {
    $('#generation-result').hidden = false;
    $('#generation-result').innerHTML = `<div class="result-head"><span class="result-check" style="background:#f9ece8;color:#b56350">!</span><div><h2>Generation needs attention</h2><p>${escapeHtml(error.message)}</p></div></div>`;
    toast(error.message);
  } finally { button.disabled = false; button.innerHTML = 'Generate diagrams &amp; questions <span>→</span>'; }
}

document.querySelectorAll('[data-view]').forEach((button) => button.addEventListener('click', () => showView(button.dataset.view)));
document.querySelectorAll('[data-goto]').forEach((button) => button.addEventListener('click', () => showView(button.dataset.goto)));
$('#access-code').addEventListener('input', (event) => { sessionStorage.setItem('pidfactory-access-code', event.target.value); });
$('#provider-settings-open').addEventListener('click', () => $('#provider-dialog').showModal());
$('#provider-settings-close').addEventListener('click', () => $('#provider-dialog').close());
$('#provider-settings-done').addEventListener('click', () => $('#provider-dialog').close());
document.querySelectorAll('[data-save-provider]').forEach((button) => button.addEventListener('click', () => updateProviderKey(button.dataset.saveProvider)));
document.querySelectorAll('[data-remove-provider]').forEach((button) => button.addEventListener('click', () => updateProviderKey(button.dataset.removeProvider, true)));
$('#chart-run').addEventListener('change', renderChart);
$('#generate-form').addEventListener('submit', generate);
$('#refresh').addEventListener('click', loadRuns);
$('#run-refresh').addEventListener('click', loadRuns);
loadStatus().catch((error) => toast(error.message));
loadConfigs().catch((error) => { $('#config').innerHTML = '<option value="">Could not load profiles</option>'; toast(error.message); });
loadRuns();
