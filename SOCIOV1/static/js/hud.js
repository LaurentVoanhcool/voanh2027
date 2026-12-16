let seenTexts = new Set();

async function pollState() {
  try {
    const r = await fetch(`/api/campaign/${window.CAMPAIGN_ID}/state`);
    if (!r.ok) return;
    render(await r.json());
  } catch (e) { /* réseau local, on retente au prochain cycle */ }
}

function render(s) {
  const c = s.counts;
  const pct = c.total ? (c.done / c.total) * 100 : 0;
  const gauge = document.getElementById("gauge");
  if (gauge) {
    gauge.style.setProperty("--pct", pct.toFixed(1));
    document.getElementById("gauge-text").textContent = `${c.done}/${c.total}`;
    document.getElementById("count-done").textContent = `${c.done} validés`;
    document.getElementById("count-flagged").textContent = `${c.flagged} à revoir`;
    document.getElementById("count-writing").textContent = `${c.writing} en écriture`;
    document.getElementById("phase").textContent = s.campaign.phase;
  }

  const rpm = document.getElementById("rpm-list");
  if (rpm) {
    rpm.innerHTML = s.rpm.map(k => {
      const p = Math.min(100, (k.rpm_used / k.rpm_limit) * 100);
      return `<div class="rpm-line ${k.quarantined ? "quarantined" : ""}">
        <span>${esc(k.label)}</span>
        <span class="rpm-bar"><i style="width:${p}%"></i></span>
        <span>${k.rpm_used}/${k.rpm_limit}${k.quarantined ? " ⚠" : ""}</span></div>`;
    }).join("") || "<p class='hint'>Aucune clé active.</p>";
  }

  const exp = document.getElementById("experts-list");
  if (exp) {
    exp.innerHTML = s.experts.map((e, i) => {
      const w = s.workers[i];
      const busy = w && w.current;
      return `<div class="agent-line ${busy ? "busy" : "ok"}"><span class="dot"></span>
        <div><b>${esc(e.name)}</b> <small>(${esc(e.domain)})</small><br>
        <small>${busy ? `écrit n°${w.current.n} : ${esc(w.current.title)}` : esc(e.angle)}</small></div></div>`;
    }).join("") || "<p class='hint'>Le RECRUTEUR compose le comité…</p>";
  }

  const reg = document.getElementById("registre-list");
  if (reg) {
    reg.innerHTML = Object.entries(s.registre).map(([family, items]) =>
      `<div class="var-line"><b>${esc(family)}</b> — ${items.length} entrée(s)<small>` +
      items.slice(0, 4).map(i => `${esc(i.value)} (x${i.count})`).join(" · ") +
      `</small></div>`
    ).join("") || "<p class='hint'>Le registre se remplit pendant la production…</p>";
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
        chip.className = "text-chip";
        chip.id = `chip-${t.n}`;
        chip.onclick = () => openText(t.n);
        chip.innerHTML = `<span class="score">${t.score ?? "?"}/10${t.flagged ? " ⚠" : ""}</span>
          <b>n°${t.n}</b> ${esc(t.title)} <span class="tw">${esc(t.expert)}</span>
          <span class="tail">${esc((t.summary || "").slice(0, 120))}</span>`;
        stream.prepend(chip);
        if (stream.children.length > 14) stream.lastChild.remove();
      }
    });
  }

  renderQcm(s.qcm);

  const audit = document.getElementById("audit-block");
  if (audit && s.audit) {
    audit.classList.remove("hidden");
    audit.innerHTML = `<b>Audit :</b> similarité moy. ${s.audit.similarite?.moyenne ?? "—"} ·
      ${s.audit.contradictions?.length ?? 0} contradiction(s) ·
      ${s.audit.manquants?.length ?? 0} angle(s) manquant(s)`;
  }

  if (s.campaign.status === "done" && s.campaign.titre_revue && window.STATUS !== "done") {
    window.STATUS = "done";
    setTimeout(() => window.location = `/revue/${window.CAMPAIGN_ID}`, 2500);
  }
}

function renderQcm(qcm) {
  const block = document.getElementById("qcm-block");
  if (!block) return;
  if (!qcm || !qcm.length) { block.classList.add("hidden"); return; }
  block.classList.remove("hidden");
  const form = document.getElementById("qcm-form");
  if (form.dataset.rendered) return;
  form.dataset.rendered = "1";
  form.innerHTML = qcm.map(q => `
    <div class="qcm-question"><p><b>${esc(q.question)}</b></p>
      ${q.options.map((o, i) => `
        <label class="qcm-opt"><input type="radio" name="answer_${q.idx}" value="${esc(o)}" ${i === 0 ? "" : ""}> ${esc(o)}</label>`).join("")}
    </div>`).join("") + `<button type="submit">Valider et continuer</button>`;
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(form);
    await fetch(`/campaign/${window.CAMPAIGN_ID}/qcm`, { method: "POST", body: fd });
    form.dataset.rendered = "";
    block.classList.add("hidden");
  };
}

async function openText(n) {
  const r = await fetch(`/api/campaign/${window.CAMPAIGN_ID}/text/${n}`);
  if (!r.ok) return;
  const t = await r.json();
  document.getElementById("modal-title").textContent = `${t.n}. ${t.title}`;
  document.getElementById("modal-meta").textContent =
    `${t.expert} — ${t.note || t.score + "/10"} — similarité ${t.similarity ?? "—"} — sources ${t.sources}`;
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
pollState();
setInterval(pollState, 2000);
