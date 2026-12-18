// Company names stay unchanged for display. Only lookup and collation use these keys.
const CatalogCompanies = (() => {
  const kana = s => String(s || '').normalize('NFKC').toLowerCase()
    .replace(/[ァ-ヶ]/g, c => String.fromCharCode(c.charCodeAt(0)-96)).trim();
  const legal = /^(?:株式会社|有限会社|合同会社|一般社団法人|公益社団法人|一般財団法人|医療法人|かぶしきがいしゃ|ゆうげんがいしゃ|ごうどうがいしゃ|\([株有合]\))|(?:株式会社|有限会社|合同会社|かぶしきがいしゃ|ゆうげんがいしゃ|ごうどうがいしゃ|\([株有合]\))$/g;
  const key = s => kana(s).replace(/\s+/g,'')
    .replace(legal,'');
  const ja = new Intl.Collator('ja', {numeric:true});
  const en = new Intl.Collator('en', {numeric:true,sensitivity:'base'});
  const japanese = s => /[ぁ-ゖ々\p{Script=Han}]/u.test(s);
  function order(g) {
    const reading = key(g.reading), name = key(g.name);
    const kanaDisplay = /^[ぁ-ゖー・･\-]+$/u.test(name);
    const word = kanaDisplay ? name : japanese(reading) ? reading : name;
    return [japanese(word) ? 0 : 1, word];
  }
  function compare(a,b) {
    const [aGroup,x] = order(a), [bGroup,y] = order(b);
    return aGroup-bGroup || (aGroup ? en : ja).compare(x,y) || ja.compare(a.name,b.name);
  }
  const current = r => !r.referenceOnly && ['最新','要確認'].includes(r.status);
  const groups = r => (r.companyGroups || []).filter(g => g.id && g.name);
  function create(data, extended) {
    const names = new Map(), readings = new Map();
    function learn(name, reading) {
      if (!reading) return;
      const k = key(name);
      if (!readings.has(k)) readings.set(k,new Map());
      readings.get(k).set(key(reading),reading);
    }
    for (const r of data) {
      for (const g of groups(r)) {
        if (g.role==='publisher') {
          // Only another record's explicit manufacturer can expose this reading.
          if (!extended) { learn(g.name,g.reading); continue; }
        } else if (g.role!=='manufacturer') continue;
        const k=key(g.name);
        if (!names.has(k) || g.role==='manufacturer') names.set(k,g);
        learn(g.name,g.reading);
      }
      if (extended || !secondaryOnly(r)) learn(r.maker,r.makerReading);
    }
    // The same company may manufacture one item and distribute another.
    function secondaryOnly(r) {
      const other=[...(r.brands||[]),...(r.publishers||[])];
      for(const g of groups(r)) if(g.role==='publisher')
        other.push(g.name,...(g.aliases||[]),...(g.brands||[]));
      return other.some(n=>key(n)===key(r.maker));
    }
    const cache=new Map();
    function option(name) {
      const k=key(name), g=names.get(k), values=readings.get(k);
      if(cache.has(k)) return cache.get(k);
      const item={name:g?.name||name||'メーカー未登録', key:g?'company:'+g.id:'unknown:'+k,
        reading:values?.size===1 ? values.values().next().value : '', conflict:values?.size>1};
      cache.set(k,item);
      return item;
    }
    const index = new Map(), primary = new Map();
    for (const r of data) {
      const all=groups(r), makers=all.filter(g=>g.role==='manufacturer').map(g=>option(g.name));
      const k=key(r.maker);
      if (!makers.length && k && (extended || !secondaryOnly(r))) makers.push(option(r.maker));
      primary.set(r.id,makers[0]||option(r.maker));
      if (extended) for (const g of all) if (g.role==='publisher') makers.push(option(g.name));
      index.set(r.id,[...new Map(makers.map(g=>[g.key,g])).values()]);
    }
    function options(rows) {
      const result=new Map();
      for (const r of rows) for (const g of index.get(r.id)) result.set(g.key,g);
      return [...result.values()].sort(compare);
    }
    function terms(r) {
      const words=index.get(r.id).flatMap(g=>[g.name,g.reading]);
      if (extended) words.push(r.maker,r.makerReading,...(r.aliases||[]),...(r.brands||[]),
        ...(r.publishers||[]),...groups(r).flatMap(g=>[g.name,g.reading,...(g.aliases||[]),...(g.brands||[])]));
      return words.filter(Boolean);
    }
    function publishers(r) {
      if (!extended) return [];
      const all=groups(r);
      return [...new Set(all.filter(g=>g.role==='publisher' && key(g.name)!==key(r.maker) &&
        !all.some(m=>m.role==='manufacturer' && (m.id===g.id || key(m.name)===key(g.name)))).map(g=>g.name))];
    }
    function populate(selects,rows) {
      const selected=selects[0].value, list=options(rows);
      for (const select of selects) {
        select.replaceChildren(new Option('すべてのメーカー',''));
        for(const g of list) select.add(new Option(g.name,g.key));
        select.value=list.some(g=>g.key===selected)?selected:'';
      }
    }
    return {index,options,terms,publishers,populate,compareRows:(a,b)=>compare(primary.get(a.id),primary.get(b.id))};
  }
  return {create,current,compare,key,order};
})();
if (typeof module!=='undefined') module.exports=CatalogCompanies;
