/* SOCIO — console de recherche temps réel (SSE) */
const ROSTER = [
  'CENTRE SOCIO',
  'DIRECTEUR DE RECHERCHE',
  'SOCILOGUE DES CATASTROPHES',
  'JURISTE DE LA JUSTICE ENVIRONNEMENTALE',
  'ÉCONOMISTE DE LA TRANSITION',
  'META-PROGRAMMEUR',
  'PLANIFICATEUR',
  'OUVRIERS SOCIOLOGUES',
  'VÉRIFICATEUR',
  'RÉPARATEUR',
  'VÉRIFICATEUR GLOBAL',
  'ÉDITEUR',
  'BUREAU — REPROGRAMMATION',
  'ILLUSTRATEUR',
];
const PHASE_ORDER = ['bureau', 'programme', 'production', 'coherence', 'termine'];

let missionId = null;
let es = null;

const $ = (id) => document.getElementById(id);

/* ---------------- roster ---------------- */
function renderRoster(states) {
  const roster = $('roster');
  roster.innerHTML = '';
  for (const name of ROSTER) {
    const st = (states && states[name]) || { state: 'idle', note: '' };
    const card = document.createElement('div');
    card.className = 'agent-card ' + st.state;
    card.innerHTML = `<span class="agent-dot"></span>
      <div><div class="agent-name">${name}</div>
      <div class="agent-note">${escapeHtml(st.note || '—')}</div></div>`;
    roster.appendChild(card);
  }
}

/* ---------------- phases / progression ---------------- */
function renderStats(stats) {
  $('st-done').textContent = stats.done;
  $('st-total').textContent = stats.total;
  $('st-score').textContent = stats.avg_score || '—';
  $('st-repaired').textContent = stats.repaired;
  $('st-failed').textContent = stats.failed;
  const pct = stats.total ? Math.min(100, (stats.done / stats.total) * 100) : 0;
  $('progress-fill').style.width = pct + '%';

  const idx = PHASE_ORDER.indexOf(stats.phase);
  document.querySelectorAll('.phase').forEach((el, i) => {
    el.classList.toggle('active', i === idx);
    el.classList.toggle('done', i < idx || stats.phase === 'termine');
  });
  renderRoster(stats.agents);
  renderKeys(stats.keys);
  if (stats.status === 'done') {
    $('export-btn').classList.remove('hidden');
  }
}

function renderKeys(keys) {
  if (!keys || !Object.keys(keys).length) return;
  const list = $('keys-list');
  list.innerHTML = '';
  for (const [keyId, k] of Object.entries(keys)) {
    const pct = Math.min(100, (k.used / k.rpm) * 100);
    const cls = pct >= 100 ? 'full' : pct >= 70 ? 'hot' : '';
    const row = document.createElement('div');
    row.className = 'key-row';
    row.innerHTML = `
      <span class="key-label">Clé ${keyId}</span>
      <div class="key-gauge ${cls}"><div style="width:${pct}%"></div></div>
      <span class="small muted">${k.used}/${k.rpm}</span>
      <input class="key-rpm" type="number" min="1" max="240" value="${k.rpm}"
             data-key="${keyId}" title="RPM individuel de la clé">`;
    list.appendChild(row);
  }
  list.querySelectorAll('.key-rpm').forEach((input) => {
    input.addEventListener('change', async () => {
      await fetch(`/socio/api/keys/${input.dataset.key}/rpm`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rpm: parseInt(input.value || '12', 10) }),
      });
      toast(`RPM de la clé ${input.dataset.key} réglé sur ${input.value}`, 'ok');
    });
  });
}

/* ---------------- flux ---------------- */
function feedText(payload, agent, isWarn) {
  const feed = $('feed');
  const empty = $('feed-empty');
  if (empty) empty.remove();
  const card = document.createElement('div');
  const edited = payload.edited;
  card.className = 'text-card' + (isWarn ? ' warn' : edited ? ' editor' : '');
  if (isWarn) {
    card.innerHTML = `<div class="text-head"><span class="text-meta">
      <i class="ti ti-alert-triangle"></i> ${escapeHtml(agent)} — ${escapeHtml(payload)}</div></div>`;
    feed.prepend(card);
    trimFeed();
    return;
  }
  const scoreCls = payload.score !== null && payload.score !== undefined && payload.score < 8 ? 'low' : '';
  const scoreHtml = payload.score !== null && payload.score !== undefined
    ? `<span class="score-badge ${scoreCls}">${payload.score}/10</span>` : '';
  card.innerHTML = `
    <div class="text-head">
      <span class="text-n">#${payload.n}</span>
      <span class="text-title">${escapeHtml(payload.title || '')}</span>
      ${scoreHtml}
    </div>
    <div class="text-meta">${escapeHtml(payload.axis || '')} · ${escapeHtml(payload.persona || '')}
      ${payload.repaired ? ' · <span style="color:var(--pink)">réparé</span>' : ''}
      ${edited ? ' · <span style="color:var(--pink)">édité (cohérence)</span>' : ''}
      · ${escapeHtml(agent)}</div>
    <div class="text-body clamp">${escapeHtml(payload.content || '')}</div>
    <span class="text-expand">tout afficher ▾</span>`;
  card.querySelector('.text-expand').addEventListener('click', (ev) => {
    const body = card.querySelector('.text-body');
    const open = body.classList.toggle('clamp');
    ev.target.textContent = open ? 'tout afficher ▾' : 'replier ▴';
  });
  feed.prepend(card);
  trimFeed();
}

function trimFeed() {
  const feed = $('feed');
  while (feed.children.length > 80) feed.lastChild.remove();
}

function feedAgent(agent, message) {
  const feed = $('feed');
  const empty = $('feed-empty');
  if (empty) empty.remove();
  const card = document.createElement('div');
  card.className = 'text-card';
  card.innerHTML = `<div class="text-head">
    <span class="text-meta"><i class="ti ti-microphone"></i> <b style="color:var(--cyan)">${escapeHtml(agent)}</b></span></div>
    <div class="text-body clamp">${escapeHtml(message)}</div>
    <span class="text-expand">tout afficher ▾</span>`;
  card.querySelector('.text-expand').addEventListener('click', (ev) => {
    const body = card.querySelector('.text-body');
    const open = body.classList.toggle('clamp');
    ev.target.textContent = open ? 'tout afficher ▾' : 'replier ▴';
  });
  feed.prepend(card);
  trimFeed();
}

function feedImage(payload, agent) {
  const gallery = $('gallery');
  const p = gallery.querySelector('p');
  if (p) p.remove();
  const fig = document.createElement('figure');
  fig.innerHTML = `<img src="${payload.url}" alt="${escapeHtml(payload.msg || '')}" loading="lazy">
    <figcaption>${escapeHtml(payload.msg || '')} — ${escapeHtml(agent)}</figcaption>`;
  gallery.prepend(fig);
}

function renderVariables(variables) {
  if (!variables) return;
  const wrap = $('variables');
  const empty = $('var-empty');
  if (empty) empty.remove();
  wrap.innerHTML = '';
  const groups = [
    ['axes', 'Axes de recherche'], ['angles', "Angles d'attaque"],
    ['tons', 'Registres'], ['publics', 'Publics'], ['figures', 'Ouvertures imposées'],
    ['mots_ancres', 'Mots-ancre'], ['interdits', 'Interdits'],
  ];
  for (const [key, label] of groups) {
    const values = variables[key];
    if (!Array.isArray(values) || !values.length) continue;
    const group = document.createElement('div');
    group.className = 'var-group var-new';
    group.innerHTML = `<div class="var-group-title">${label}</div>
      <div class="chips">${values.map((v) => `<span class="chip">${escapeHtml(v)}</span>`).join('')}</div>`;
    wrap.appendChild(group);
  }
  if (Array.isArray(variables.directives) && variables.directives.length) {
    const group = document.createElement('div');
    group.className = 'var-group var-new';
    group.innerHTML = `<div class="var-group-title">Directives à chaud</div>
      <div class="chips">${variables.directives.map((v) => `<span class="chip">${escapeHtml(v)}</span>`).join('')}</div>`;
    wrap.appendChild(group);
  }
}

function setReport(text) {
  if (!text) return;
  $('report').innerHTML = escapeHtml(text);
}

function escapeHtml(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

/* ---------------- SSE ---------------- */
function listen(mid) {
  if (es) es.close();
  missionId = mid;
  es = new EventSource(`/socio/api/missions/${mid}/stream`);
  const handlers = {
    stats: (d) => renderStats(d),
    phase: (d) => { feedAgent(d.agent || d.kind, d.message); },
    agent: (d) => feedAgent(d.agent, d.message),
    text: (d) => feedText(d.payload, d.agent, false),
    image: (d) => feedImage({ url: d.payload.url, msg: d.message }, d.agent),
    variable: (d) => { renderVariables(d.payload); feedAgent(d.agent, d.message); },
    program: (d) => feedAgent(d.agent, d.message),
    warn: (d) => feedText(d.message, d.agent, true),
    done: (d) => { feedAgent(d.agent, d.message); $('export-btn').classList.remove('hidden'); },
    close: () => { es.close(); es = null; },
  };
  for (const [event, fn] of Object.entries(handlers)) {
    es.addEventListener(event, (ev) => {
      try { fn(JSON.parse(ev.data)); } catch (e) { /* ignore */ }
    });
  }
}

/* ---------------- missions ---------------- */
async function loadMissions() {
  const missions = await fetch('/socio/api/missions').then((r) => r.json());
  const list = $('missions-list');
  list.innerHTML = '';
  for (const m of missions) {
    const row = document.createElement('div');
    row.className = 'mission-row';
    row.innerHTML = `<span class="mission-subject" title="${escapeHtml(m.subject)}">
      #${m.id} — ${escapeHtml(m.subject)}</span>
      <span class="st ${m.status}">${m.status} · ${m.phase}</span>`;
    row.addEventListener('click', () => {
      listen(m.id);
      fetch(`/socio/api/missions/${m.id}/texts?limit=20`)
        .then((r) => r.json())
        .then((texts) => {
          for (const t of texts.reverse()) {
            feedText({ n: t.n, title: t.title, content: t.content, score: t.score,
                       repaired: t.repaired, axis: t.axis, persona: t.persona },
                     'historique', false);
          }
        });
      fetch(`/socio/api/keys`).then((r) => r.json()).then(renderKeyConfig);
      toast(`Mission #${m.id} reconnectée`, 'ok');
    });
    list.appendChild(row);
  }
}

function renderKeyConfig(keys) {
  const map = {};
  for (const k of keys) map[k.id] = { rpm: k.rpm, used: 0 };
  renderKeys(map);
}

$('mission-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  $('mission-err').textContent = '';
  const body = {
    subject: $('f-subject').value,
    total: parseInt($('f-total').value || '200', 10),
    with_images: $('f-images').checked,
  };
  const res = await fetch('/socio/api/missions', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) { $('mission-err').textContent = data.detail || 'Erreur'; return; }
  $('feed').innerHTML = '';
  $('gallery').innerHTML = '<p class="muted small">Une image par axe, générée pendant la production.</p>';
  $('report').innerHTML = '<p class="muted small">Le VÉRIFICATEUR GLOBAL lira les 200 textes en fin de mission.</p>';
  renderRoster({});
  listen(data.mission_id);
  loadMissions();
  toast(`Mission #${data.mission_id} lancée — les agents se réveillent`, 'ok');
});

$('directive-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  $('directive-err').textContent = '';
  if (!missionId) { $('directive-err').textContent = 'Aucune mission active.'; return; }
  const res = await fetch(`/socio/api/missions/${missionId}/directive`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ directive: $('directive-input').value }),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    $('directive-err').textContent = data.detail || 'Erreur';
    return;
  }
  $('directive-input').value = '';
  toast('Directive injectée — les ouvriers l\'appliquent dès le prochain texte', 'ok');
});

$('export-btn').addEventListener('click', () => {
  if (missionId) window.open(`/socio/api/missions/${missionId}/export`, '_blank');
});

/* ---------------- init ---------------- */
renderRoster({});
loadMissions();
fetch('/socio/api/keys').then((r) => r.json()).then(renderKeyConfig).catch(() => {});
