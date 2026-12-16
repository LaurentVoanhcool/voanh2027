/* VOANH 2027 — chat multi-agent */
let drawers=[], currentDrawer=null, relChart=null;

async function api(url, opts={}){
  const res=await fetch(url,{headers:{'Content-Type':'application/json'},...opts});
  const j=await res.json().catch(()=>({detail:'Erreur réseau'}));
  if(!res.ok) throw new Error(j.detail||'Erreur');
  return j;
}

async function loadDrawers(){
  drawers=await api('/api/drawers');
  const sel=document.getElementById('drawer-select');
  sel.innerHTML=drawers.map(d=>`<option value="${d.id}">${d.name} (${d.msg_count})</option>`).join('');
  if(drawers.length){ currentDrawer=drawers[0].id; sel.value=currentDrawer; loadMessages(); loadMemory(); }
}

async function newDrawer(){
  const name=prompt('Nom du tiroir :'); if(!name) return;
  const j=await api('/api/drawers',{method:'POST',body:JSON.stringify({name})});
  await loadDrawers(); currentDrawer=j.id; document.getElementById('drawer-select').value=j.id;
  document.getElementById('messages').innerHTML='';
}

async function loadMessages(){
  if(!currentDrawer) return;
  const msgs=await api(`/api/drawers/${currentDrawer}/messages`);
  const box=document.getElementById('messages');
  box.innerHTML='';
  msgs.forEach(m=>addMessage(m.role,m.content,m.meta_json?JSON.parse(m.meta_json):{},false));
  scrollBottom();
}

function addMessage(role,content,meta={},animate=true){
  const box=document.getElementById('messages');
  const div=document.createElement('div');
  div.className='msg '+role;
  if(animate && role==='assistant'){ typeInto(div,content); } else { div.textContent=content; }
  if(meta.pattern && meta.pattern!=='single'){
    const metaEl=document.createElement('div'); metaEl.className='meta';
    const steps=(meta.steps||[]).length;
    metaEl.textContent=`⚙️ ${meta.pattern} · ${steps} étapes`+(meta.avg_score?` · score ${meta.avg_score}`:'');
    div.appendChild(metaEl);
  }
  box.appendChild(div);
  scrollBottom();
  return div;
}

function scrollBottom(){
  const box=document.getElementById('messages');
  box.scrollTop=box.scrollHeight;
}

async function loadMemory(){
  if(!currentDrawer) return;
  try{
    const m=await api(`/api/drawers/${currentDrawer}/memory`);
    document.getElementById('side-memory').innerHTML =
      `<b>Résumé :</b> ${m.summary?escapeHtml(m.summary):'—'}<br><br><b>Leçons :</b><br>`+
      (m.lessons.length?m.lessons.map(l=>`• ${escapeHtml(l)}`).join('<br>'):'—');
  }catch(e){}
}

function escapeHtml(s){ const d=document.createElement('div'); d.textContent=s; return d.innerHTML; }

async function loadPresets(){
  const presets=await api('/api/presets?category=agent');
  const sel=document.getElementById('preset-select');
  sel.innerHTML='<option value="">Preset…</option>'+presets.map(p=>`<option value="${p.slug}">${p.name}</option>`).join('');
}

async function loadSide(){
  try{
    const stats=await api('/api/stats');
    document.getElementById('side-user').innerHTML=
      `<div class="kpi"><span>Pseudo</span><b>${USER}</b></div>
       <div class="kpi"><span>Requêtes</span><b>${stats.totals.req||0}</b></div>
       <div class="kpi"><span>Images</span><b>${stats.images}</b></div>
       <div class="kpi"><span>Tokens</span><b>${stats.totals.tokens||0}</b></div>`;
    document.getElementById('side-ai').innerHTML=
      `<div class="kpi"><span>Modèle</span><b>agnes-3.0-flash</b></div>
       <div class="kpi"><span>Clés actives</span><b>${stats.keys.filter(k=>k.active).length}/10</b></div>
       <div class="kpi"><span>Latence moy.</span><b>${Math.round(stats.totals.latency||0)} ms</b></div>`;
    const labels=stats.daily.map(d=>d.day).reverse();
    const data=stats.daily.map(d=>d.n).reverse();
    if(relChart) relChart.destroy();
    relChart=new Chart(document.getElementById('rel-chart'),{type:'line',
      data:{labels,datasets:[{label:'Échanges',data:data,borderColor:'#37e6d4',tension:.4,pointRadius:2}]},
      options:{plugins:{legend:{display:false}},scales:{x:{ticks:{color:'#9aa3b2',font:{size:9}}},y:{ticks:{color:'#9aa3b2'}}}}});
    document.getElementById('side-rel').textContent=
      `Vous et l'IA échangez depuis peu. Chaque conversation affine la mémoire : l'IA apprend vos préférences.`;
  }catch(e){}
}

async function learn(){
  if(!currentDrawer) return;
  toast('🧠 Extraction de leçons en cours…');
  try{
    const j=await api(`/api/drawers/${currentDrawer}/learn`,{method:'POST'});
    toast(`✅ ${j.lessons.length} leçon(s) mémorisée(s)`);
    loadMemory();
  }catch(e){ toast('Erreur : '+e.message,'error'); }
}

document.getElementById('chat-form').onsubmit=async e=>{
  e.preventDefault();
  const input=document.getElementById('chat-text');
  const text=input.value.trim(); if(!text||!currentDrawer) return;
  input.value='';
  addMessage('user',text);
  const thinking=addMessage('assistant thinking',"⏳ L'escadrille d'agents réfléchit…",{},{animate:false});
  const btn=document.getElementById('send-btn'); btn.disabled=true;
  try{
    const j=await api('/api/chat',{method:'POST',body:JSON.stringify({
      drawer_id:currentDrawer,message:text,
      pattern:document.getElementById('pattern-select').value,
      preset:document.getElementById('preset-select').value||null,
    })});
    thinking.remove();
    addMessage('assistant',j.reply,{pattern:j.pattern,steps:j.steps,avg_score:j.avg_score});
    loadDrawers(); loadMemory();
  }catch(err){ thinking.remove(); addMessage('assistant','❌ '+err.message); }
  btn.disabled=false;
};

document.getElementById('chat-text').addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!e.shiftKey){ e.preventDefault(); document.getElementById('chat-form').requestSubmit(); }
});
document.getElementById('drawer-select').onchange=e=>{ currentDrawer=+e.target.value; loadMessages(); loadMemory(); };

const USER=document.querySelector('.nav-user .chip')?.textContent.trim()||'';
loadDrawers(); loadPresets(); loadSide();
