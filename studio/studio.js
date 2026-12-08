const $ = (selector) => document.querySelector(selector);
const state = { runs: [], selectedRun: null, toastTimer: null, providers: {}, configs: [], apiKeys: { openai: '', gemini: '' } };
const capabilityLabels = {
  crossing_junction_discrimination: 'Crossing vs junction',
  multi_hop_connectivity: 'Multi-hop route reasoning',
  constrained_reachability: 'Constrained route reasoning',
  compositional_logic: 'Compositional reasoning',
  instrument_control_tracing: 'Instrument and control tracing',
};

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
}

async function api(url, options = {}) {
  const response = await fetch(url, { ...options, headers: { ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(options.headers || {}) } });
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
function freshSeed() {
  const values = new Uint32Array(1);
  if (globalThis.crypto?.getRandomValues) globalThis.crypto.getRandomValues(values);
  else values[0] = Math.floor(Math.random() * 0x80000000);
  return values[0] & 0x7fffffff;
}

async function loadConfigs() {
  state.configs = await api('/api/configs');
  $('#config').innerHTML = state.configs.map((config) => `<option value="${escapeHtml(config.id)}">${escapeHtml(config.label)}</option>`).join('');
  updateConfigControls();
}

function updateConfigControls() {
  const config = state.configs.find((item) => item.id === $('#config').value) || state.configs[0];
  if (!config) return;
  $('#config').value = config.id;
  const count = $('#count');
  count.max = String(config.max_count);
  count.value = String(config.default_count);
  $('#config-description').textContent = config.description;
  $('#count-description').textContent = `Choose 1–${config.max_count} tasks. Each accepted task creates one diagram and one question; larger runs take longer.`;
}

async function loadStatus() {
  state.providers = await api('/api/status');
  const openaiReady = state.providers.openai_configured || Boolean(state.apiKeys.openai);
  const geminiReady = state.providers.gemini_configured || Boolean(state.apiKeys.gemini);
  const hasKeys = openaiReady || geminiReady;
  $('#provider-status').innerHTML = `<i></i> ${hasKeys ? 'AI key entered' : 'AI key needed'}`;
  $('#provider-status').title = hasKeys ? 'Provider access is checked when you run an evaluation.' : 'Add an optional provider key above to run AI evaluation.';
  $('#provider-status').classList.toggle('configured', openaiReady || geminiReady);
  const selector = $('#model-choice');
  if (selector) {
    const selected = selector.value;
    selector.querySelectorAll('option').forEach((item) => {
      const [provider, model] = item.value.split('|');
      const available = state.providers[`${provider}_configured`] || Boolean(state.apiKeys[provider]);
      item.textContent = `${model}${provider === 'gemini' ? ' · free tier if eligible' : ' · paid'}${available ? ' · key available' : ' · add key'}`;
    });
    selector.value = selected;
  }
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
  const emptyRunMessage = state.providers.sample_status === 'failed' ? 'The starter sample could not be prepared. You can still start a new generation.' : 'Preparing the validated judge sample…';
  $('#recent-runs').innerHTML = runs.length ? runs.slice(0, 4).map((run) => `<div class="recent-item" data-open-run="${escapeHtml(run.name)}" role="button" tabindex="0"><span class="run-glyph">◷</span><div><div class="recent-name">${escapeHtml(run.name)}</div><div class="recent-meta">${escapeHtml(run.task_count)} tasks · seed ${escapeHtml(run.seed ?? '—')} · ${escapeHtml(run.created_at)}</div></div><span class="recent-chevron">→</span></div>`).join('') : `<div class="empty-inline">${emptyRunMessage}</div>`;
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
    $('#comparison-chart').innerHTML = '<div class="chart-empty"><div><strong>No scored evaluations in this run</strong>Select a model in the run details and run an evaluation to compare actual saved results.</div></div>';
    return;
  }
  $('#comparison-chart').innerHTML = evaluations.map((item) => `<div class="chart-row"><span class="chart-name" title="${escapeHtml(item.model || item.label || item.name)}">${escapeHtml(item.model || item.label || item.name)}</span><div class="bar-track"><div class="bar-fill" style="width:${Math.max(0, Math.min(100, num(item.accuracy_scored) * 100))}%"></div></div><span class="chart-value">${percent(item.accuracy_scored)}</span></div>`).join('');
}

function renderRuns() {
  const runs = state.runs;
  if (!state.selectedRun && runs.length) state.selectedRun = runs[0].name;
  $('#run-count').textContent = runs.length;
  const emptyRunMessage = state.providers.sample_status === 'failed' ? 'The starter sample could not be prepared. Try creating a new run.' : 'Preparing the validated judge sample. This can take a short while after a fresh restart.';
  $('#run-list').innerHTML = runs.length ? runs.map((run) => `<button class="run-option ${run.name === state.selectedRun ? 'selected' : ''}" data-select-run="${escapeHtml(run.name)}"><strong>${escapeHtml(run.name)}</strong><small>${escapeHtml(run.task_count)} tasks · seed ${escapeHtml(run.seed ?? '—')} · ${escapeHtml(run.created_at)}</small><span class="run-tags"><i class="tiny-tag">${escapeHtml(run.profile)}</i><i class="tiny-tag ${run.validation_status === 'passed' ? 'ok' : run.validation_status === 'failed' ? 'failed' : ''}">${run.validation_status === 'passed' ? 'validated' : run.validation_status === 'failed' ? 'validation failed' : 'not validated'}</i><i class="tiny-tag">${(run.evaluations || []).length} evaluations</i></span></button>`).join('') : `<div class="empty-inline">${emptyRunMessage}</div>`;
  document.querySelectorAll('[data-select-run]').forEach((button) => button.addEventListener('click', () => { state.selectedRun = button.dataset.selectRun; renderRuns(); renderRunDetail(); }));
  renderRunDetail();
}

async function renderRunDetail() {
  const run = state.runs.find((item) => item.name === state.selectedRun);
  if (!run) {
    $('#run-detail').innerHTML = '<div class="empty-state"><div class="empty-mark">↗</div><h2>Select a run to inspect</h2><p>Questions, diagrams, validation status, and saved evaluation scores appear here.</p></div>';
    return;
  }
  const models = state.providers.models || [];
  const preferred = models.find((model) => model.id === 'gemini-2.5-flash');
  const alternatives = models.filter((model) => model !== preferred);
  const option = (model) => `<option value="${escapeHtml(model.provider)}|${escapeHtml(model.id)}">${escapeHtml(model.label)}${model.available || state.apiKeys[model.provider] ? ' · key available' : ' · add key'}</option>`;
  const options = `${preferred ? `<optgroup label="Recommended · lower-cost Gemini">${option(preferred)}</optgroup>` : ''}<optgroup label="Other available models">${alternatives.map(option).join('')}</optgroup>`;
  $('#run-detail').innerHTML = `<div class="detail-top"><div><div class="eyebrow">GENERATION RUN · ${escapeHtml(run.profile)}</div><h2>${escapeHtml(run.name)}</h2><p>Created ${escapeHtml(run.created_at)} · configured seed ${escapeHtml(run.seed ?? '—')}</p></div><div class="detail-actions"><button class="small-button" data-action="validate">✓ Validate saved run</button><select id="model-choice" aria-label="Select AI model">${options}</select><select id="eval-count" aria-label="Evaluation task count"><option value="1">1 question · recommended</option><option value="3">3 questions</option><option value="5">5 questions</option></select><button class="small-button cloud-action" data-action="live">Run AI evaluation</button></div></div><div class="provider-note"><strong>Recommended first:</strong> Gemini 2.5 Flash is available on eligible Google projects; quota and billing eligibility vary. GPT-5.4 is the supported OpenAI option and uses low reasoning effort. Choose one question for a quick first check. Each live evaluation has a $0.25 estimated-cost cap. Keys entered above stay in this page and take precedence over server keys; blank fields use a configured server key. Results are real provider outputs.</div><div class="detail-stats"><div class="detail-stat"><span>Accepted tasks</span><strong>${escapeHtml(run.task_count)}</strong></div><div class="detail-stat"><span>Saved validation</span><strong>${run.validation_status === 'passed' ? 'Passed' : run.validation_status === 'failed' ? 'Failed' : 'Not run'}</strong></div><div class="detail-stat"><span>Evaluation runs</span><strong>${(run.evaluations || []).length}</strong></div></div><div class="eval-heading">Evaluation comparison</div><div id="detail-evaluations"></div><div class="task-browser-title"><strong>Questions, diagrams &amp; per-question results</strong><span>Reveal reference answer when ready</span></div><div id="run-tasks" class="task-grid compact"><div class="empty-inline">Loading saved tasks…</div></div>`;
  if (preferred) $('#model-choice').value = `${preferred.provider}|${preferred.id}`;
  renderEvaluationRows(run);
  document.querySelectorAll('[data-action]').forEach((button) => button.addEventListener('click', () => runAction(button.dataset.action, run.name, button)));
  try {
    const tasks = await api(`/api/runs/${encodeURIComponent(run.name)}/tasks`);
    if (state.selectedRun !== run.name) return;
    const evaluationCount = $('#eval-count');
    const currentCount = Number(evaluationCount.value) || 1;
    const availableCounts = Array.from({ length: Math.min(tasks.length, 5) }, (_, index) => index + 1);
    evaluationCount.innerHTML = availableCounts.map((count) => `<option value="${count}">${count} ${count === 1 ? 'question' : 'questions'}${count === 1 ? ' · recommended' : ''}</option>`).join('');
    evaluationCount.disabled = availableCounts.length === 0;
    evaluationCount.value = String(availableCounts.includes(currentCount) ? currentCount : 1);
    $('#run-detail [data-action="live"]').disabled = availableCounts.length === 0;
    $('#run-tasks').innerHTML = tasks.map(renderTaskCard).join('') || '<div class="empty-inline">No task records are available.</div>';
    attachTaskCardBehaviors(run.name);
  } catch (error) { $('#run-tasks').innerHTML = `<div class="empty-inline">Could not load tasks: ${escapeHtml(error.message)}</div>`; }
}

function renderEvaluationRows(run) {
  const evaluations = run.evaluations || [];
  $('#detail-evaluations').innerHTML = evaluations.length ? evaluations.map((item) => { const errors = num(item.state_counts?.request_error); const invalid = num(item.state_counts?.invalid_response); const scored = num(item.denominators?.scored); const detail = [invalid ? `${invalid} malformed` : '', errors ? `${errors} errors` : ''].filter(Boolean).join(' · '); const value = item.accuracy_scored == null ? `${scored} scored${detail ? ` · ${detail}` : ''}` : `${percent(item.accuracy_scored)}${detail ? ` · ${detail}` : ''}`; return `<div class="eval-row"><span title="${escapeHtml(item.model || item.label || item.name)}">${escapeHtml(item.model || item.label || item.name)}</span><div class="eval-track"><i style="width:${Math.max(0, Math.min(100, num(item.accuracy_scored) * 100))}%"></i></div><span class="chart-value">${escapeHtml(value)}</span></div>`; }).join('') : '<div class="empty-inline">No evaluation metrics saved yet.</div>';
}

function renderTaskCard(task) {
  const complexity = task.complexity || {};
  const facts = [
    Number.isFinite(Number(complexity.component_count)) ? `${complexity.component_count} components` : null,
    Number.isFinite(Number(complexity.process_edge_count)) ? `${complexity.process_edge_count} process links` : null,
    Number.isFinite(Number(task.difficulty?.hops)) ? `${task.difficulty.hops} route hops` : null,
    Number.isFinite(Number(task.difficulty?.structural_complexity)) ? `structural complexity ${task.difficulty.structural_complexity}` : null,
  ].filter(Boolean);
  const capabilities = (task.capabilities || []).map((id) => capabilityLabels[id] || id.replaceAll('_', ' '));
  const evaluations = task.evaluations || [];
  const evaluationRows = evaluations.length ? evaluations.map((item) => {
    const answer = item.answer == null ? 'No parsed answer' : typeof item.answer === 'string' ? item.answer : JSON.stringify(item.answer);
    const tokens = item.token_usage || {};
    const details = [
      Number.isFinite(Number(item.latency_ms)) ? `${(Number(item.latency_ms) / 1000).toFixed(1)} s` : null,
      Number.isFinite(Number(tokens.input)) || Number.isFinite(Number(tokens.output)) ? `${num(tokens.input)} in / ${num(tokens.output)} out tokens` : null,
    ].filter(Boolean).join(' · ');
    return `<div class="task-evaluation"><div><strong>${escapeHtml(item.model)}</strong><span class="eval-state ${escapeHtml(item.state)}">${escapeHtml(item.state.replaceAll('_', ' '))}</span></div><p>Model answer: <b>${escapeHtml(answer)}</b></p>${details ? `<small>${escapeHtml(details)}</small>` : ''}</div>`;
  }).join('') : '<small class="no-evaluation">No AI evaluation saved for this question yet.</small>';
  return `<article class="task-card"><button class="diagram-zoom" type="button" data-image="${escapeHtml(task.image)}" data-alt="P&amp;ID diagram for ${escapeHtml(task.task_id)}" aria-label="Open full-resolution diagram"><img src="${escapeHtml(task.image)}" loading="lazy" alt="Generated process diagram for ${escapeHtml(task.task_id)}"><span>Open full-size diagram ↗</span></button><div class="task-card-body"><div class="task-kicker">${escapeHtml(task.task_id)} · ${escapeHtml(task.family)} question</div><p class="task-question">${escapeHtml(task.question)}</p>${capabilities.length ? `<div class="capability-tags">${capabilities.map((label) => `<span>${escapeHtml(label)}</span>`).join('')}</div>` : ''}<div class="difficulty-factors">${facts.map((fact) => `<span>${escapeHtml(fact)}</span>`).join('') || 'Structural measurements not recorded'}</div><div class="task-evaluations"><strong>Model responses</strong>${evaluationRows}</div><details class="answer-reveal" data-task-id="${escapeHtml(task.task_id)}"><summary>Reveal ground-truth answer &amp; solution</summary><div class="answer-content"><p><strong>Reference answer</strong><span data-answer-text>Loading…</span></p><p><strong>Oracle explanation</strong><span data-solution-text></span></p></div></details></div></article>`;
}

function attachTaskCardBehaviors(runName) {
  document.querySelectorAll('.diagram-zoom').forEach((button) => button.addEventListener('click', () => {
    $('#diagram-dialog-image').src = button.dataset.image;
    $('#diagram-dialog-image').alt = button.dataset.alt;
    $('#diagram-dialog').showModal();
  }));
  document.querySelectorAll('.answer-reveal').forEach((details) => details.addEventListener('toggle', async () => {
    if (!details.open || details.dataset.loaded) return;
    details.dataset.loaded = 'loading';
    const answer = details.querySelector('[data-answer-text]');
    const solution = details.querySelector('[data-solution-text]');
    try {
      const data = await api(`/api/runs/${encodeURIComponent(runName)}/tasks/${encodeURIComponent(details.dataset.taskId)}/answer`);
      answer.textContent = String(data.answer);
      solution.textContent = data.solution || 'No separate explanation was recorded.';
      details.dataset.loaded = 'true';
    } catch (error) {
      answer.textContent = `Could not load reference answer: ${error.message}`;
      solution.textContent = '';
      delete details.dataset.loaded;
    }
  }));
}

async function watchJob(jobId, onComplete, timeoutMs = 15 * 60 * 1000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const job = await api(`/api/jobs/${jobId}`);
    if (job.state === 'complete') { onComplete(job); return; }
    if (job.state === 'failed') throw new Error(job.message || 'The operation failed.');
    await new Promise((resolve) => setTimeout(resolve, 1200));
  }
  throw new Error('This operation is taking longer than expected. Refresh the run list before trying again.');
}

async function runAction(action, runName, button) {
  const original = button.textContent;
  button.disabled = true;
  button.textContent = action === 'validate' ? 'Validating…' : 'Evaluating…';
  try {
    const live = action === 'live';
    const endpoint = action === 'validate' ? '/api/validate' : action === 'evaluate' ? '/api/evaluate' : '/api/evaluate-model';
    const [provider, model] = live ? $('#model-choice').value.split('|') : [];
    if (live && !state.apiKeys[provider] && !state.providers[`${provider}_configured`]) throw new Error(`No ${provider.toUpperCase()} key is configured. Add your optional key above or ask the owner to configure the server.`);
    if (live && location.protocol !== 'https:') throw new Error('AI evaluation requires HTTPS.');
    const { job_id } = await api(endpoint, { method: 'POST', body: JSON.stringify({ run: runName, ...(live ? { provider, model, count: Number($('#eval-count').value), api_key: state.apiKeys[provider] } : {}) }) });
    await watchJob(job_id, async (job) => { await loadRuns(); const metrics = job.result?.result; const failures = num(metrics?.state_counts?.request_error); const invalid = num(metrics?.state_counts?.invalid_response); const scored = num(metrics?.denominators?.scored); if (action === 'validate') toast('Saved artifact validation completed.'); else if (failures && !scored) toast(`${provider.toUpperCase()} evaluation failed. Check key, model access, or quota.`); else toast(`${model} evaluation finished · ${scored} scored · ${invalid} malformed · ${failures} request errors.`); });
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
      const result = job.result || {};
      state.selectedRun = result.run;
      await loadRuns();
      const families = Object.entries(result.family_counts || {}).map(([family, count]) => `${family} ${count}`).join(' · ');
      $('#generation-result').innerHTML = `<div class="result-head"><span class="result-check">${result.validated === true ? '✓' : '!'}</span><div><h2>${result.validated === true ? 'Run generated and validated' : 'Run generated · validation needs review'} · ${escapeHtml(result.accepted ?? payload.count)} tasks</h2><p>${escapeHtml(result.attempts ?? '—')} generation attempts · seed ${escapeHtml(payload.seed)}${families ? ` · question families: ${escapeHtml(families)}` : ''}</p></div></div><div class="result-links"><button class="small-button" id="inspect-new-run">Inspect questions, diagrams &amp; comparisons</button></div><div id="new-task-gallery" class="task-grid"></div>`;
      $('#inspect-new-run').addEventListener('click', () => { state.selectedRun = result.run; showView('runs'); });
      const tasks = await api(`/api/runs/${encodeURIComponent(result.run)}/tasks`);
      $('#new-task-gallery').innerHTML = tasks.map(renderTaskCard).join('');
      attachTaskCardBehaviors(result.run);
      toast(`Generation complete: ${result.accepted ?? payload.count} tasks saved and validated.`);
      $('#seed').value = String(freshSeed());
    }, 2 * 60 * 60 * 1000);
  } catch (error) {
    $('#generation-result').hidden = false;
    $('#generation-result').innerHTML = `<div class="result-head"><span class="result-check" style="background:#f9ece8;color:#b56350">!</span><div><h2>Generation needs attention</h2><p>${escapeHtml(error.message)}</p></div></div>`;
    toast(error.message);
  } finally { button.disabled = false; button.innerHTML = 'Generate diagrams &amp; questions <span>→</span>'; }
}

document.querySelectorAll('[data-view]').forEach((button) => button.addEventListener('click', () => showView(button.dataset.view)));
document.querySelectorAll('[data-goto]').forEach((button) => button.addEventListener('click', () => showView(button.dataset.goto)));
$('#openai-key').addEventListener('input', (event) => { state.apiKeys.openai = event.target.value; loadStatus(); });
$('#gemini-key').addEventListener('input', (event) => { state.apiKeys.gemini = event.target.value; loadStatus(); });
$('#chart-run').addEventListener('change', renderChart);
$('#config').addEventListener('change', updateConfigControls);
$('#diagram-dialog').addEventListener('click', (event) => { if (event.target === $('#diagram-dialog')) $('#diagram-dialog').close(); });
$('#generate-form').addEventListener('submit', generate);
$('#refresh').addEventListener('click', loadRuns);
$('#run-refresh').addEventListener('click', loadRuns);
loadStatus().catch((error) => toast(error.message)).finally(loadRuns);
loadConfigs().catch((error) => { $('#config').innerHTML = '<option value="">Could not load profiles</option>'; toast(error.message); });
$('#seed').value = String(freshSeed());
setInterval(() => { if (!state.runs.length) { loadStatus(); loadRuns(); } }, 12000);
