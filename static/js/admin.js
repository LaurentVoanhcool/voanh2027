/* VOANH 2027 — admin : clés, paramètres, membres */
async function api(url,opts={}){const r=await fetch(url,{headers:{'Content-Type':'application/json'},...opts});const j=await r.json().catch(()=>({detail:'Erreur'}));if(!r.ok)throw new Error(j.detail||'Erreur');return j;}

async function refreshKeys(){
  const keys=await api('/api/keys');
  const tb=document.querySelector('#keys-table tbody');
  tb.innerHTML=keys.map(k=>`<tr>
    <td>${k.id}</td><td>${k.label||''}</td>
    <td><span class="tag ${k.active?'ok':'ko'}">${k.active?'OUI':'NON'}</span></td>
    <td>${k.requests_total||0}</td><td>${k.requests_ok||0}</td><td>${k.requests_fail||0}</td>
    <td><span class="tag ${k.quarantined?'warn':'ok'}">${k.quarantined?'OUI':'NON'}</span></td>
    <td class="row gap">
      <button class="btn sm ghost" onclick="toggleKey(${k.id})"><i class="ti ti-toggle-left"></i></button>
      <button class="btn sm danger" onclick="delKey(${k.id})"><i class="ti ti-trash"></i></button>
    </td></tr>`).join('')||'<tr><td colspan="8" class="muted">Aucune clé.</td></tr>';
}

document.getElementById('key-form').onsubmit=async e=>{
  e.preventDefault();
  const fd=new FormData(e.target);
  try{
    await api('/api/keys',{method:'POST',body:JSON.stringify({api_key:fd.get('api_key'),label:fd.get('label')})});
    toast('✅ Clé ajoutée'); e.target.reset(); refreshKeys();
  }catch(err){ toast('Erreur : '+err.message,'error'); }
};

async function toggleKey(id){ await api(`/api/keys/${id}/toggle`,{method:'POST'}); refreshKeys(); }
async function delKey(id){ if(!confirm('Supprimer cette clé ?')) return; await api(`/api/keys/${id}`,{method:'DELETE'}); refreshKeys(); }

async function refreshSettings(){
  const settings=await api('/api/settings');
  const form=document.getElementById('settings-form');
  form.innerHTML=settings.map(s=>`<label>${s.key}<input name="${s.key}" value="${s.value}"></label>`).join('');
}
document.getElementById('settings-save').onclick=async e=>{
  const form=document.getElementById('settings-form');
  const values={};
  new FormData(form).forEach((v,k)=>values[k]=v);
  try{ await api('/api/settings',{method:'POST',body:JSON.stringify(values)}); toast('✅ Paramètres enregistrés'); }
  catch(err){ toast('Erreur : '+err.message,'error'); }
};

async function refreshUsers(){
  const users=await api('/api/users');
  document.querySelector('#users-table tbody').innerHTML=users.map(u=>`<tr>
    <td>${u.id}</td><td>${u.username}</td><td>${u.email||''}</td>
    <td><span class="tag ${u.role==='admin'?'warn':'ok'}">${u.role}</span></td>
    <td>${u.onboarding_done?'✅':'—'}</td><td class="small">${u.created_at}</td></tr>`).join('');
}
refreshKeys(); refreshSettings(); refreshUsers();
