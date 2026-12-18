// Run inside the loaded application with a fresh session.
(app => {
  function check(ok, message) { if(!ok) throw new Error(message); }
  const live=app==='live', maker=el(live?'basicMakerSelect':'maker');
  const count=()=>parseInt(el('count').textContent,10);
  const select=(input,value)=>{
    input.value=value;
    input.dispatchEvent(new Event(input.id==='q'?'input':'change'));
  };
  el('clear').click();
  const total=count(), list=[...maker.options].slice(1).map(o=>[o.value,o.text]);
  check(total>0 && list.length>0,'empty catalog');
  check(document.documentElement.scrollWidth<=innerWidth,'horizontal overflow');
  check(new Set(list.map(([,n])=>CatalogCompanies.key(n))).size===list.length,'duplicate option');
  if(live) {
    check(!el('status') && !document.querySelector('.publishername'),'employee control or label');
    check(data.every(CatalogCompanies.current),'historical employee row');
  }
  for(const [value] of list) {
    select(maker,value);
    check(maker.value===value && count()>0,'empty or reset selection');
  }
  el('clear').click();
  select(el('sort'),'maker');
  const sorted=matchingRows().sort((a,b)=>companies.compareRows(a.r,b.r)||a.r.title.localeCompare(b.r.title,'ja'));
  const visible=[...document.querySelectorAll('.makername')];
  check(visible.length===Math.min(total,60),'card count');
  visible.forEach((p,i)=>check(p.textContent===(sorted[i].r.maker||'メーカー未登録'),'card order'));
  if(!live){
    select(el('status'),'旧版');
    check(count()===data.length-total,'reference filter');
    select(el('status'),'');
    check(count()===data.length,'all rows');
    el('clear').click();
  }
  const queries={};
  for(const q of ['あゆみ','Push','田沢製作所','オットーボック','ＡＦＯ']){
    select(el('q'),q);
    queries[q]=count();
    if(live){
      check(!document.querySelector('.publishername'),'employee publisher');
      if(['あゆみ','Push','田沢製作所'].includes(q)){
        // Every employee hit must also be attributable to a first-release field.
        for(const {r} of matchingRows()){
          const makers=(r.companyGroups||[]).filter(g=>g.role==='manufacturer');
          const fields=[r.title,...r.fields,...r.parts,...r.kinds,r.status,...makers.map(g=>g.name)];
          if(!makers.length && companies.index.get(r.id).length)fields.push(r.maker);
          check(fields.some(v=>norm(v).includes(norm(q))),'secondary-only match');
        }
      }
    }
  }
  el('clear').click();
  check(count()===total,'reset');
  return {total,options:list.length,queries,width:innerWidth};
})
