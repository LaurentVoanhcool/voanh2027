/* VOANH 2027 — blocs réutilisables */
async function api(url,opts={}){const r=await fetch(url,{headers:{'Content-Type':'application/json'},...opts});const j=await r.json().catch(()=>({detail:'Erreur'}));if(!r.ok)throw new Error(j.detail||'Erreur');return j;}
let currentBlock=null;

async function refresh(){
  const blocks=await api('/api/blocks');
  const tb=document.querySelector('#blocks-table tbody');
  tb.innerHTML=blocks.map(b=>`<tr>
    <td>${b.id}</td><td>${b.name}</td><td>${b.lang}</td>
    <td class="small">${b.variables_json}</td>
    <td><button class="btn sm ghost" onclick="openBlock(${b.id},'${b.name}')"><i class="ti ti-eye"></i> Ouvrir</button></td>
  </tr>`).join('')||'<tr><td colspan="5" class="muted">Aucun bloc.</td></tr>';
}

document.getElementById('block-form').onsubmit=async e=>{
  e.preventDefault();
  const fd=new FormData(e.target);
  try{
    await api('/api/blocks',{method:'POST',body:JSON.stringify({
      name:fd.get('name'),lang:fd.get('lang'),template:fd.get('template')})});
    toast('✅ Bloc créé'); e.target.reset(); refresh();
  }catch(err){ toast('Erreur : '+err.message,'error'); }
};

async function openBlock(id,name){
  currentBlock=id;
  document.getElementById('block-detail').classList.remove('hidden');
  document.getElementById('bd-title').textContent=`Bloc #${id} — ${name}`;
  document.getElementById('bd-output').textContent='';
  await testBlock();
}

async function testBlock(){
  if(!currentBlock) return;
  try{
    const j=await api(`/api/blocks/${currentBlock}/preview`);
    document.getElementById('bd-output').textContent=
      `Variables : ${j.variables.join(', ')||'aucune'}\nRendu à vide (${j.render_length} car.) :\n\n`+
      '(le test auto passe ✓)';
  }catch(e){ toast('Erreur : '+e.message,'error'); }
}

document.getElementById('bd-test').onclick=testBlock;
document.getElementById('bd-fill').onclick=async()=>{
  if(!currentBlock) return;
  const btn=document.getElementById('bd-fill'); loaderOn(btn);
  try{
    const j=await api(`/api/blocks/${currentBlock}/ai-fill`,{method:'POST',
      body:JSON.stringify({brief:document.getElementById('bd-brief').value})});
    document.getElementById('bd-output').textContent=j.rendered;
    toast("✅ Variables remplies par l'IA");
  }catch(e){ toast('Erreur : '+e.message,'error'); }
  loaderOff(btn);
};
refresh();
