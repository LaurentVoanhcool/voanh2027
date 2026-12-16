let seenTexts = new Set();

async function pollState() {
  try {
    const r = await fetch(`/api/campaign/${window.CAMPAIGN_ID}/state`);
    if (!r.ok) return;
    render(await r.json());
  } catch (e) { /* réseau local : on retente au prochain cycle */ }
}

function render(s) {
  const c = s.counts;
  const pct = c.total ? (c.done / c.total) * 100 : 0;
  const gauge = document.getElementById("gauge");
  if (gauge) {
    gauge.style.setProperty("--pct", pct.toFixed(1));
    document.getElementById("gauge-text").textContent = `${c.done}/${c.total}`;
    document.getElementById("count-done").textContent = `${c.done} validés`;
    document.getElementById("count-writing").textContent = `${c.writing} en écriture`;
    document.getElementById("count-pending").textContent = `${c.pending} en attente`;
    document.getElementById("phase").textContent = s.campaign.phase;
  }

  const rpm = document.getElementById("rpm-list");
  if (rpm) {
    rpm.innerHTML = s.rpm.map(k => {
      const pct = Math.min(100, (k.rpm_used / k.rpm_limit) * 100);
      return `<div class="rpm-line ${k.quarantined ? "quarantined" : ""}">
        <span>${k.label}</span>
        <span class="rpm-bar"><i style="width:${pct}%"></i></span>
        <span>${k.rpm_used}/${k.rpm_limit}${k.quarantined ? " ⚠" : ""}</span></div>`;
    }).join("") || "<p class='hint'>Aucune clé active.</p>";
  }

  const vars = document.getElementById("vars-list");
  if (vars) {
    vars.innerHTML = s.variables.map(v =>
      `<div class="var-line"><b>${esc(v.name)}</b> = ${esc(v.value)}<small>par ${esc(v.updated_by)}</small></div>`
    ).join("") || "<p class='hint'>Le PLANIFICATEUR écrit ses variables…</p>";
  }

  const agents = document.getElementById("agents-list");
  if (agents) {
    const pipeline = ["PLANIFICATEUR", "SUPERVISEUR", "DISPATCHEUR",
      "VÉRIFICATEUR", "ACCÉLÉRATEUR", "SYNTHÉTISEUR"];
    const busyPipeline = new Set(s.events.slice(0, 6).map(e => e.agent));
    let html = pipeline.map(a =>
      `<div class="agent-line ${busyPipeline.has(a) ? "busy" : ""}"><span class="dot"></span>${a}</div>`
    ).join("");
    html += s.workers.map(w =>
      `<div class="agent-line ${w.current ? "busy" : "ok"}"><span class="dot"></span>
       ${esc(w.name)} — ${w.current ? `écrit n°${w.current.n} : ${esc(w.current.title)}` : "en attente"}</div>`
    ).join("");
    agents.innerHTML = html;
  }

  const feed = document.getElementById("event-feed");
  if (feed) {
    feed.innerHTML = s.events.map(e =>
      `<div class="feed-line ${e.level}"><span class="ts">${e.ts.slice(11, 19)}</span><span class="ag">${esc(e.agent)}</span>${esc(e.message)}</div>`
    ).join("");
  }

  const stream = document.getElementById("text-stream");
  if (stream) {
    s.texts.forEach(t => {
      if (!seenTexts.has(t.n)) {
        seenTexts.add(t.n);
        const chip = document.createElement("div");
        chip.className = "text-chip typing";
        chip.id = `chip-${t.n}`;
        chip.onclick = () => openText(t.n);
        chip.innerHTML = `<span class="score">${t.score || "?"}/10</span>
          <b>n°${t.n}</b> ${esc(t.title)}
          <span class="tw">${esc(t.worker)}</span>
          <span class="tail"></span>`;
        stream.prepend(chip);
        typewrite(chip.querySelector(".tail"), t.tail, () => chip.classList.remove("typing"));
        if (stream.children.length > 14) stream.lastChild.remove();
      }
    });
  }

  const syn = document.getElementById("synthesis-block");
  if (syn && s.campaign.synthesis) {
    syn.classList.remove("hidden");
    document.getElementById("synthesis-text").textContent = s.campaign.synthesis;
  }
}

function typewrite(el, text, done) {
  if (!text) { done && done(); return; }
  let i = 0;
  const step = Math.max(1, Math.round(text.length / 40));
  const timer = setInterval(() => {
    i += step;
    el.textContent = text.slice(0, i);
    if (i >= text.length) { clearInterval(timer); done && done(); }
  }, 40);
}

async function openText(n) {
  const r = await fetch(`/api/campaign/${window.CAMPAIGN_ID}/text/${n}`);
  if (!r.ok) return;
  const t = await r.json();
  document.getElementById("modal-title").textContent = `${t.n}. ${t.title}`;
  document.getElementById("modal-meta").textContent =
    `${t.worker} — ${t.note || `score ${t.score ?? "?"}/10`} — statut ${t.status}`;
  document.getElementById("modal-body").textContent = t.content || "(en cours d'écriture)";
  document.getElementById("text-modal").classList.remove("hidden");
}

function closeModal() {
  document.getElementById("text-modal").classList.add("hidden");
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g,
    c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

document.addEventListener("keydown", e => { if (e.key === "Escape") closeModal(); });
if (document.getElementById("gauge") || document.getElementById("text-modal")) {
  pollState();
  setInterval(pollState, 2000);
}
