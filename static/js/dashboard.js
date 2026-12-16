/* VOANH 2027 — dashboard expert */
async function api(url,opts={}){const r=await fetch(url,{headers:{'Content-Type':'application/json'},...opts});const j=await r.json().catch(()=>({detail:'Erreur réseau'}));if(!r.ok)throw new Error(j.detail||'Erreur');return j;}

async function refresh(){
  const s=await api('/api/stats');
  document.getElementById('st-req').textContent=s.totals.req||0;
  document.getElementById('st-ok').textContent=(s.totals.req?Math.round(100*(s.totals.ok||0)/s.totals.req):0)+'%';
  document.getElementById('st-lat').textContent=Math.round(s.totals.latency||0)+' ms';
  document.getElementById('st-tok').textContent=s.totals.tokens||0;
  document.getElementById('st-img').textContent=s.images;

  new Chart(document.getElementById('chart-daily'),{type:'bar',
    data:{labels:s.daily.map(d=>d.day).reverse(),
      datasets:[{label:'Requêtes',data:s.daily.map(d=>d.n).reverse(),backgroundColor:'#1fb9ac'},
                {label:'Échecs',data:s.daily.map(d=>(d.n-(d.ok||0))).reverse(),backgroundColor:'#ff5d5d'}]},
    options:{scales:{x:{ticks:{color:'#9aa3b2',font:{size:9}}},y:{ticks:{color:'#9aa3b2'}}},plugins:{legend:{labels:{color:'#f2f4f8'}}}}});

  new Chart(document.getElementById('chart-models'),{type:'doughnut',
    data:{labels:s.by_model.map(m=>m.model||'?'),
      datasets:[{data:s.by_model.map(m=>m.n),backgroundColor:['#37e6d4','#ff4f9a','#ffc857','#4ade80','#9aa3b2']}]},
    options:{plugins:{legend:{labels:{color:'#f2f4f8'}}}}});

  const tb=document.querySelector('#keys-table tbody');
  tb.innerHTML=s.keys.map(k=>`<tr>
    <td>${k.id}</td><td>${k.label||''}</td>
    <td><span class="tag ${k.active?'ok':'ko'}">${k.active?'OUI':'NON'}</span></td>
    <td>${k.requests_total||0}</td><td>${k.requests_ok||0}</td><td>${k.requests_fail||0}</td>
    <td>${k.tokens_total||0}</td><td>${k.images_total||0}</td>
    <td>${k.in_flight||0}</td>
    <td><span class="tag ${k.quarantined?'warn':'ok'}">${k.quarantined?'QUARANTAINE':'PRÊTE'}</span></td>
  </tr>`).join('')||'<tr><td colspan="10" class="muted">Aucune clé — passez par l\'Admin.</td></tr>';

  try{
    const evo=await api('/api/evolution');
    document.getElementById('evolution').innerHTML=evo.length
      ?evo.map(e=>`<div><span class="tag ${e.status==='applied'?'ok':(e.kind==='proposal'?'warn':'ok')}">${e.kind}${e.status==='applied'?' ✓':''}</span> ${e.content} <span class="muted small">${e.created_at}</span>${e.kind==='proposal'&&e.status!=='applied'?` <button class="btn sm primary" onclick="applyProposal(${e.id})">✅ Appliquer</button>`:''}</div>`).join('')
      :`<span class="muted">Rien encore — l\\'IA n\\'a pas encore appris.</span>`;
  }catch(e){}
}
async function applyProposal(id){
  try{ await api(`/api/evolution/${id}/apply`,{method:'POST'}); toast('✅ Proposition appliquée à la mémoire du tiroir'); refresh(); }
  catch(e){ toast('Erreur : '+e.message,'error'); }
}
refresh(); setInterval(refresh,15000);

async function refreshMyKeys(){
  try{
    const keys=await api('/api/my/keys');
    const mine=keys.filter(k=>k.user_id);
    const tb=document.querySelector('#mykeys-table tbody');
    tb.innerHTML=mine.map(k=>`<tr>
      <td>${k.id}</td><td>${k.label||''}</td>
      <td><span class="tag ${k.active?'ok':'ko'}">${k.active?'OUI':'NON'}</span></td>
      <td>${k.requests_total||0}</td><td>${k.requests_ok||0}</td><td>${k.requests_fail||0}</td>
      <td>${k.images_total||0}</td>
      <td><span class="tag ${k.quarantined?'warn':'ok'}">${k.quarantined?'QUARANTAINE':'PRÊTE'}</span></td>
      <td><button class="btn sm danger" onclick="delMyKey(${k.id})"><i class="ti ti-trash"></i></button></td>
    </tr>`).join('')||`<tr><td colspan="9" class="muted">Aucune clé personnelle — colle-en ci-dessus (les clés partagées par l'Admin sont aussi utilisées).</td></tr>`;
  }catch(e){}
}
document.getElementById('mykeys-form').onsubmit=async e=>{
  e.preventDefault();
  const fd=new FormData(e.target);
  try{
    const j=await api('/api/my/keys',{method:'POST',body:JSON.stringify({keys:fd.get('keys')})});
    toast(`✅ ${j.added} clé(s) ajoutée(s)`); e.target.reset(); refreshMyKeys();
  }catch(err){ toast('Erreur : '+err.message,'error'); }
};
async function delMyKey(id){ if(!confirm('Supprimer cette clé ?')) return; await api(`/api/my/keys/${id}`,{method:'DELETE'}); refreshMyKeys(); }
refreshMyKeys();
