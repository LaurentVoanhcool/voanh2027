/* VOANH 2027 LIGHT — chat unique, routing automatique par l'IA */
const USER=document.getElementById('user-name').textContent;
let drawers=[], currentDrawer=null, relChart=null, pendingImage=null, lastQuery='';

async function api(url,opts={}){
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
document.getElementById('drawer-select').onchange=e=>{ currentDrawer=+e.target.value; loadMessages(); loadMemory(); };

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
    if(meta.auto){ const t=document.createElement('div'); t.className='meta'; t.textContent='Image générée automatiquement'; div.appendChild(t); }
  }
  if(meta.image && !content){ box.appendChild(div); scrollBottom(); return div; }
  if(meta.html){
    div.innerHTML=content;
  }else if(animate && role==='assistant'){
    typeInto(div,content);
  }else{
    const span=document.createElement('span'); span.textContent=content; div.appendChild(span);
  }
  if(meta.pattern && meta.pattern!=='simple'){
    const m=document.createElement('div'); m.className='meta';
    m.textContent='Workflow : '+meta.pattern+' · '+((meta.steps||[]).length)+' étape(s)';
    div.appendChild(m);
  }
  box.appendChild(div);
  scrollBottom();
  return div;
}

function typeInto(el,text,speed=8){
  el.textContent=''; let i=0;
  const iv=setInterval(()=>{ el.textContent=text.slice(0,i+=3); if(i>=text.length){el.textContent=text; clearInterval(iv);} },speed);
}
function scrollBottom(){
  const box=document.getElementById('messages');
  box.scrollTop=box.scrollHeight;
}
function escapeHtml(s){ const d=document.createElement('div'); d.textContent=s; return d.innerHTML; }

/* ----- Pièce jointe image ----- */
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

/* ----- Envoi : ask → propositions → execute ----- */
document.getElementById('chat-form').onsubmit=async e=>{
  e.preventDefault();
  const input=document.getElementById('chat-text');
  const text=input.value.trim();
  if((!text&&!pendingImage)||!currentDrawer) return;
  input.value='';
  const img=pendingImage; clearImage();
  lastQuery=text;
  addMessage('user', text||'(image jointe)', {}, false);
  showProposals('<div class="msg assistant thinking"><span class="hud-loader"></span> L\'IA analyse ta requête et vérifie ses patterns, presets et outils…</div>');
  try{
    const j=await api('/api/light/ask',{method:'POST',body:JSON.stringify({
      drawer_id:currentDrawer, message:text, image:img||null})});
    renderProposals(j);
  }catch(err){
    showProposals('');
    addMessage('assistant','Erreur : '+err.message,{},{animate:false});
  }
  loadMemory();
};

function showProposals(html){
  const p=document.getElementById('proposals');
  p.innerHTML=html;
  p.classList.toggle('hidden', !html);
}

let currentProposals=[];
function renderProposals(j){
  if(j.image_path){
    addMessage('assistant','',{image:j.image_path},false);
  }
  currentProposals=j.proposals||[];
  let html=`<div class="msg assistant"><b>Analyse :</b> ${escapeHtml(j.analyse||'')}</div>
    <div class="msg assistant"><b>5 meilleurs workflows — clique pour exécuter :</b><div class="qcm-opts">`;
  currentProposals.forEach((p,i)=>{
    html+=`<button class="btn sm ghost" onclick="executeAt(${i})">
      ${i+1}. ${escapeHtml(p.name||p.slug)} <span class="muted small">(${escapeHtml(p.kind)} — ${escapeHtml(p.why||'')})</span></button>`;
  });
  html+='</div></div>';
  showProposals(html);
  const p=document.getElementById('proposals');
  p.scrollIntoView({behavior:'smooth', block:'end'});
}

async function executeAt(i){
  const p=currentProposals[i];
  if(!p) return;
  showProposals('<div class="msg assistant thinking"><span class="hud-loader"></span> Exécution du workflow « '+escapeHtml(p.name||p.slug)+' »…</div>');
  const size=document.getElementById('size-select').value;
  const withImage=document.getElementById('auto-image').checked;
  try{
    const j=await api('/api/light/execute',{method:'POST',body:JSON.stringify({
      drawer_id:currentDrawer, kind:p.kind, slug:p.slug, message:lastQuery,
      size:size, image_enabled:withImage})});
    showProposals('');
    await loadMessages();
    const box=document.getElementById('messages');
    box.scrollIntoView({behavior:'smooth', block:'end'});
    toast('Workflow '+j.pattern+' terminé'+(j.image?' + image':''));
  }catch(err){
    showProposals('');
    addMessage('assistant','Erreur : '+err.message,{},{animate:false});
  }
  loadMemory();
}

/* ----- Panneau latéral ----- */
async function loadSide(){
  try{
    const stats=await api('/api/stats');
    document.getElementById('side-user').innerHTML=
      `<div class="kpi"><span>Pseudo</span><b>${escapeHtml(USER)}</b></div>
       <div class="kpi"><span>Requêtes</span><b>${stats.totals.req||0}</b></div>
       <div class="kpi"><span>Images</span><b>${stats.images}</b></div>
       <div class="kpi"><span>Tokens</span><b>${stats.totals.tokens||0}</b></div>`;
    document.getElementById('side-ai').innerHTML=
      `<div class="kpi"><span>Modèle</span><b>agnes-3.0-flash</b></div>
       <div class="kpi"><span>Clés actives</span><b>${stats.keys.filter(k=>k.active).length}/${stats.keys.length}</b></div>
       <div class="kpi"><span>Latence moy.</span><b>${Math.round(stats.totals.latency||0)} ms</b></div>`;
    const labels=stats.daily.map(d=>d.day).reverse();
    const data=stats.daily.map(d=>d.n).reverse();
    if(relChart) relChart.destroy();
    relChart=new Chart(document.getElementById('rel-chart'),{type:'line',
      data:{labels,datasets:[{label:'Échanges',data:data,borderColor:'#37e6d4',tension:.4,pointRadius:2}]},
      options:{plugins:{legend:{display:false}},scales:{x:{ticks:{color:'#9aa3b2',font:{size:9}}},y:{ticks:{color:'#9aa3b2'}}}}});
    document.getElementById('side-rel').textContent=
      'Chaque échange affine la mémoire du tiroir : l\'IA apprend tes préférences et répond de mieux en mieux.';
  }catch(e){}
}

async function loadMemory(){
  if(!currentDrawer) return;
  try{
    const m=await api(`/api/drawers/${currentDrawer}/memory`);
    document.getElementById('side-memory').innerHTML =
      `<b>Résumé :</b> ${m.summary?escapeHtml(m.summary):'—'}<br><br><b>Leçons :</b><br>`+
      (m.lessons.length?m.lessons.map(l=>'• '+escapeHtml(l)).join('<br>'):'—');
  }catch(e){}
}

async function improveSelf(){
  if(!currentDrawer) return;
  toast("L'IA analyse ses limites…");
  try{
    const j=await api(`/api/drawers/${currentDrawer}/improve`,{method:'POST',body:JSON.stringify({})});
    addMessage('assistant','Propositions d\'amélioration :\n'+j.proposals.map((p,i)=>`${i+1}. ${p}`).join('\n')
      +'\n\n(Valide-les dans Dashboard → Journal d\'évolution)',{},{animate:false});
    toast(j.proposals.length+' proposition(s) — à valider dans le Dashboard');
  }catch(e){ toast('Erreur : '+e.message,'error'); }
}

async function drawerSettings(){
  if(!currentDrawer) return;
  const persona=prompt('Persona de l\'IA pour ce tiroir :')??null;
  if(persona===null) return;
  const temp=prompt('Température (0.0 - 2.0) :','0.7');
  const model=prompt('Modèle (vide = agnes-3.0-flash) :')||null;
  const auto=confirm('Générer des images automatiquement dans ce tiroir ?');
  try{
    await api(`/api/drawers/${currentDrawer}`,{method:'PATCH',body:JSON.stringify({
      persona:persona||null, temperature:temp?parseFloat(temp):null, model, auto_image:auto})});
    toast('Tiroir paramétré');
  }catch(e){ toast('Erreur : '+e.message,'error'); }
}

loadDrawers(); loadSide();
