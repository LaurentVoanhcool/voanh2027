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
  if(meta.image){
    const img=document.createElement('img');
    img.src=meta.image.startsWith('/')?meta.image:('/'+meta.image);
    img.className='msg-image'; img.loading='lazy';
    div.appendChild(img);
    if(meta.auto){ const tag=document.createElement('div'); tag.className='meta'; tag.textContent='🖼️ image générée automatiquement'; div.appendChild(tag); }
  }
  if(meta.image && !content){ scrollBottom(); box.appendChild(div); return div; }
  if(animate && role==='assistant'){ typeInto(div,content, meta.image?0:8); } else {
    const span=document.createElement('span'); span.textContent=content; div.appendChild(span);
  }
  if(meta.qcm && meta.options){
    const opts=document.createElement('div'); opts.className='qcm-opts';
    meta.options.forEach(o=>{
      const b=document.createElement('button'); b.className='btn sm ghost'; b.textContent=o;
      b.onclick=()=>{ document.getElementById('chat-text').value=o; document.getElementById('chat-form').requestSubmit(); };
      opts.appendChild(b);
    });
    div.appendChild(opts);
  }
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

let pendingImage=null;
function clearImage(){ pendingImage=null; document.getElementById('chat-image').value=''; document.getElementById('img-preview').classList.add('hidden'); }
document.getElementById('chat-image').onchange=e=>{
  const f=e.target.files[0]; if(!f) return;
  const reader=new FileReader();
  reader.onload=()=>{
    pendingImage=reader.result;
    document.getElementById('img-preview-src').src=pendingImage;
    document.getElementById('img-preview').classList.remove('hidden');
  };
  reader.readAsDataURL(f);
};

async function makeQcm(){
  if(!currentDrawer) return;
  toast('📋 Génération du QCM…');
  try{
    const j=await api(`/api/drawers/${currentDrawer}/qcm`,{method:'POST',body:JSON.stringify({})});
    addMessage('assistant', j.qcm.question, {qcm:true, options:j.qcm.options}, false);
  }catch(e){ toast('Erreur : '+e.message,'error'); }
}

async function loadTools(){
  const tools=await api('/api/presets?category=tool');
  const sel=document.getElementById('tool-select');
  sel.innerHTML='<option value="">Outil…</option>'+tools.map(t=>`<option value="${t.slug}" title="${t.description||''}">${t.name}</option>`).join('');
}

/* ----- Agents (création manuelle + proposition IA) ----- */
async function loadAgents(){
  try{
    const list=await api('/api/agents');
    document.getElementById('side-agents').innerHTML=list.map(a=>
      `<div class="kpi"><span title="${a.persona||''}">${a.name} <span class="muted small">(${a.role})</span></span>
       <button class="btn sm danger" onclick="delAgent(${a.id})">✕</button></div>`).join('')
      ||'<span class="muted small">Aucun agent — crée-les ou demande à l\'IA.</span>';
  }catch(e){}
}
async function delAgent(id){ await api(`/api/agents/${id}`,{method:'DELETE'}); loadAgents(); }
async function aiProposeAgents(){
  const need=prompt('Besoin / mission pour la nouvelle escadrille d\'agents :');
  if(!need) return;
  toast('🤖 L\'IA conçoit ton escadrille…');
  try{
    const j=await api('/api/agents/ai-propose',{method:'POST',body:JSON.stringify({need})});
    toast(`✅ ${j.agents.length} agent(s) créés : `+j.agents.map(a=>a.name).join(', '));
    loadAgents();
  }catch(e){ toast('Erreur : '+e.message,'error'); }
}

/* ----- Conscience humaine : catalogage de thèmes ----- */
async function knowledgeTheme(){
  const theme=prompt('Thème de connaissance humaine à cataloguer (art, science, philosophie…) :');
  if(!theme) return;
  toast('🌍 L\'IA catalogue : '+theme);
  try{
    const seed=await api('/api/knowledge/seed',{method:'POST',body:JSON.stringify({})});
    await api(`/api/knowledge/${seed.drawer_id}/theme`,{method:'POST',body:JSON.stringify({theme})});
    toast(`✅ « ${theme} » catalogué (tiroir Conscience humaine)`);
    loadDrawers(); loadMemory();
  }catch(e){ toast('Erreur : '+e.message,'error'); }
}

/* ----- Blocs à la volée : l'IA remplit avec le contexte du tiroir ----- */
async function loadSideBlocks(){
  try{
    const blocks=await api('/api/blocks');
    document.getElementById('side-blocks').innerHTML=blocks.slice(0,6).map(b=>
      `<button class="btn sm ghost full-w" onclick="applyBlock(${b.id})"><i class="ti ti-puzzle"></i> ${b.name}</button>`).join('')
      ||'<span class="muted small">Aucun bloc — crée-les dans Blocs.</span>';
  }catch(e){}
}
async function applyBlock(id){
  const brief=prompt('Brief (vide = contexte du tiroir) :')||'';
  toast('🧩 Remplissage du bloc par l\'IA…');
  try{
    const j=await api(`/api/drawers/${currentDrawer}/blocks/${id}/apply`,
      {method:'POST',body:JSON.stringify({brief})});
    addMessage('assistant',j.rendered,{},{animate:false});
    toast('✅ Bloc rempli et inséré dans la conversation');
  }catch(e){ toast('Erreur : '+e.message,'error'); }
}

/* ----- Auto-amélioration : propositions validables ----- */
async function improveSelf(){
  if(!currentDrawer) return;
  toast('🚀 L\'IA analyse ses limites…');
  try{
    const j=await api(`/api/drawers/${currentDrawer}/improve`,{method:'POST',body:JSON.stringify({})});
    addMessage('assistant','🔧 Propositions d\'amélioration :\n'+j.proposals.map((p,i)=>`${i+1}. ${p}`).join('\n')
      +'\n\n(Valide-les dans Dashboard → Journal d\'évolution)',{},{animate:false});
    toast('✅ '+j.proposals.length+' proposition(s) — à valider dans le Dashboard');
  }catch(e){ toast('Erreur : '+e.message,'error'); }
}

/* ----- Paramètres du tiroir ----- */
async function drawerSettings(){
  if(!currentDrawer) return;
  const m=await api(`/api/drawers/${currentDrawer}/memory`).catch(()=>({}));
  const persona=prompt('Persona de l\'IA pour ce tiroir :')??null;
  if(persona===null) return;
  const temp=prompt('Température (0.0 - 2.0) :','0.7');
  const model=prompt('Modèle (vide = agnes-3.0-flash) :')||null;
  const auto=confirm('Générer des images automatiquement dans ce tiroir ?');
  try{
    await api(`/api/drawers/${currentDrawer}`,{method:'PATCH',body:JSON.stringify({
      persona:persona||null, temperature:temp?parseFloat(temp):null, model, auto_image:auto})});
    toast('✅ Tiroir paramétré');
  }catch(e){ toast('Erreur : '+e.message,'error'); }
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
  const text=input.value.trim();
  if((!text&&!pendingImage)||!currentDrawer) return;
  input.value='';
  if(pendingImage){ addMessage('user',text||'(image jointe)',{image:pendingImage},{animate:false}); }
  else addMessage('user',text);
  const image=pendingImage; clearImage();
  const thinking=addMessage('assistant thinking',"⏳ L'escadrille d'agents réfléchit…",{},{animate:false});
  const btn=document.getElementById('send-btn'); btn.disabled=true;
  try{
    const j=await api('/api/chat',{method:'POST',body:JSON.stringify({
      drawer_id:currentDrawer,message:text,image:image||null,
      pattern:document.getElementById('pattern-select').value,
      preset:document.getElementById('preset-select').value||null,
      tool:document.getElementById('tool-select').value||null,
    })});
    thinking.remove();
    addMessage('assistant',j.reply,{pattern:j.pattern,steps:j.steps,avg_score:j.avg_score});
    if(j.auto_image){ addMessage('assistant','',{image:j.auto_image,auto:true},{animate:false}); }
    loadDrawers(); loadMemory();
  }catch(err){ thinking.remove(); addMessage('assistant','❌ '+err.message); }
  btn.disabled=false;
};

document.getElementById('chat-text').addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!e.shiftKey){ e.preventDefault(); document.getElementById('chat-form').requestSubmit(); }
});
document.getElementById('drawer-select').onchange=e=>{ currentDrawer=+e.target.value; loadMessages(); loadMemory(); };

const USER=document.querySelector('.nav-user .chip')?.textContent.trim()||'';
loadDrawers(); loadPresets(); loadTools(); loadSide(); loadAgents(); loadSideBlocks();
