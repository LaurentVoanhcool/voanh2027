/* VOANH 2027 — forge d'images (mono, bulk, galerie paginée, re-prompt) */
async function api(url,opts={}){const r=await fetch(url,{headers:{'Content-Type':'application/json'},...opts});const j=await r.json().catch(()=>({detail:'Erreur'}));if(!r.ok)throw new Error(j.detail||'Erreur');return j;}

let page=0;

async function generate(e){
  e.preventDefault();
  const fd=new FormData(e.target);
  const total=+fd.get('total')||1;
  const btn=document.getElementById('img-btn'); loaderOn(btn);
  const prog=document.getElementById('img-progress');
  try{
    if(total===1){
      const j=await api('/api/images/generate',{method:'POST',body:JSON.stringify({
        prompt:fd.get('prompt'),style:fd.get('style')||null,size:fd.get('size')})});
      toast('✅ Image générée');
      loadGallery(0);
    } else {
      const j=await api('/api/images/bulk',{method:'POST',body:JSON.stringify({
        prompt:fd.get('prompt'),style:fd.get('style')||null,size:fd.get('size'),total})});
      toast(`🚀 Job #${j.job_id} lancé (${total} images)`);
      watchJob(j.job_id,total);
    }
  }catch(err){ toast('Erreur : '+err.message,'error'); }
  loaderOff(btn);
}

let watcher=null;
function watchJob(jobId,total){
  document.getElementById('img-progress').classList.remove('hidden');
  if(watcher) clearInterval(watcher);
  watcher=setInterval(async()=>{
    try{
      const jobs=await api('/api/images/jobs');
      const job=jobs.find(j=>j.id===jobId);
      if(!job) return;
      const pct=Math.round(100*(job.done+job.failed)/job.total);
      document.getElementById('img-bar').style.width=pct+'%';
      document.getElementById('img-ptext').textContent=`${job.done}/${job.total} (${job.failed} échecs) — ${job.status}`;
      if(job.status==='done'||job.status==='error'||job.status==='cancelled'){
        clearInterval(watcher); watcher=null;
        toast(job.status==='done'?'✅ Bulk terminé':'⚠️ Bulk : '+job.status);
        loadGallery(0);
      }
    }catch(e){}
  },2500);
}

async function loadGallery(p){
  page=p;
  const g=await api(`/api/images/gallery?page=${page}&per_page=24`);
  const box=document.getElementById('gallery');
  const tpl=document.getElementById('img-card-tpl');
  box.innerHTML='';
  g.items.forEach(it=>{
    const node=tpl.content.cloneNode(true);
    const img=node.querySelector('img');
    img.src='/'+it.file_path; img.alt=it.prompt;
    node.querySelector('.img-prompt').textContent=it.prompt;
    node.querySelector('.dl').href='/'+it.file_path;
    node.querySelector('.regen').onclick=async()=>{
      loaderOn(node.querySelector('.regen'));
      try{ const j=await api(`/api/images/${it.id}/regenerate`,{method:'POST',body:JSON.stringify({})});
        toast('✅ Régénérée'); loadGallery(page);
      }catch(e){ toast('Erreur : '+e.message,'error'); }
    };
    node.querySelector('.re-prompt').onclick=()=>{
      const np=prompt('Nouveau prompt (laisser vide = identique) :',it.prompt);
      if(np===null) return;
      api(`/api/images/${it.id}/regenerate`,{method:'POST',body:JSON.stringify({prompt:np})})
        .then(()=>{toast('✅ Nouvelle image');loadGallery(page);})
        .catch(e=>toast('Erreur : '+e.message,'error'));
    };
    box.appendChild(node);
  });
  const pager=document.getElementById('pager');
  pager.innerHTML='';
  for(let i=0;i<Math.min(g.pages,12);i++){
    const b=document.createElement('button');
    b.className='btn sm'+(i===page?' primary':' ghost');
    b.textContent=i+1; b.onclick=()=>loadGallery(i);
    pager.appendChild(b);
  }
}

document.getElementById('img-form').onsubmit=generate;
loadGallery(0);
