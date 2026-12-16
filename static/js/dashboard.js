/* VOANH 2027 — dashboard expert */
async function api(url){ const r=await fetch(url); const j=await r.json(); if(!r.ok) throw new Error(j.detail); return j; }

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
  </tr>`).join('')||'<tr><td colspan="10" class="muted">Aucune clé — passez par l'Admin.</td></tr>';

  try{
    const evo=await api('/api/evolution');
    document.getElementById('evolution').innerHTML=evo.length
      ?evo.map(e=>`<div><span class="tag ok">${e.kind}</span> ${e.content} <span class="muted small">${e.created_at}</span></div>`).join('')
      :'<span class="muted">Rien encore — l\'IA n\'a pas encore appris.</span>';
  }catch(e){}
}
refresh(); setInterval(refresh,15000);
