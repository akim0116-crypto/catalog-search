const assert=require('node:assert/strict');
const fs=require('node:fs');
const C=require('../company.js');
const example=[
  {id:'1',maker:'株式会社 アルファ',makerReading:'あルふぁ',status:'最新'},
  {id:'2',maker:'ｱﾙﾌｧ（株）',status:'最新'},
  {id:'3',maker:'XYZ',makerReading:'あいう',status:'最新'},
  {id:'4',maker:'ABC',status:'最新',brands:['あゆみ'],aliases:['Alias'],
   companyGroups:[{id:'p',role:'publisher',name:'配給社',reading:'はいきゅう',brands:['Push']}]},
  {id:'5',maker:'配給社',publishers:['配給社'],status:'最新'},
  {id:'6',maker:'あゆみ',brands:['あゆみ'],status:'最新'},
  {id:'7',maker:'参考',status:'要確認',referenceOnly:true}
];
const live=C.create(example.filter(C.current),false), dev=C.create(example,true);
assert.deepEqual(live.options(example.filter(C.current)).map(g=>g.name),['XYZ','株式会社 アルファ','ABC']);
assert.equal(live.index.get('1')[0].key,live.index.get('2')[0].key);
assert.deepEqual(live.terms(example[3]),['ABC']);
for(const term of ['あゆみ','Alias','配給社','はいきゅう','Push'])assert.ok(dev.terms(example[3]).includes(term));
assert.deepEqual(live.publishers(example[3]),[]);
assert.deepEqual(dev.publishers(example[3]),['配給社']);
assert.equal(C.key('（株）ＡＢＣ'),C.key('abc'));
assert.equal(C.key('ｶﾌﾞｼｷｶﾞｲｼｬ ｱﾙﾌｧ'),C.key('あるふぁ'));
assert.ok(!C.current(example[6]));
assert.deepEqual(C.order({name:'ソルボ',reading:'さんしんこうさん'}),[0,'そるぼ']);
assert.deepEqual(C.order({name:'シラック・ジャパン',reading:'しらっく'}),[0,'しらっく・じゃぱん']);
assert.deepEqual(C.order({name:'田沢製作所',reading:'たざわせいさくしょ'}),[0,'たざわせいさくしょ']);
assert.deepEqual(C.order({name:'Ottobock',reading:''}),[1,'ottobock']);
global.window={};
require('../dev/catalogs.js');
const rows=window.CATALOGS, active=rows.filter(C.current);
const lines=['# メーカー一覧の確認','', '基点 dc362c4 のスナップショット。整理区分が未収録のため現行件数は暫定。読みは登録値のみ。表の件数は選択時の該当数で、複数社に該当する資料を含む。',''];
for(const [label,data,selected,extended] of [
  ['社員用',active,active,false],['開発用（現行）',rows,active,true],['開発用（全件）',rows,rows,true]
]){
 const c=C.create(data,extended), opts=c.options(selected);
 assert.equal(new Set(opts.map(o=>C.key(o.name))).size,opts.length);
 const unresolved=selected.filter(r=>!c.index.get(r.id).length);
 console.log(label,selected.length,opts.length,'missing',opts.filter(g=>!g.reading).length,'no role',unresolved.length);
 lines.push('## '+label+'　'+opts.length+'社','', 'メーカー選択肢なし '+unresolved.length+'件。'+[...new Set(unresolved.map(r=>r.maker))].join('、'),'','|順|表示名|読み仮名|件数|確認点|','|--:|---|---|--:|---|');
 opts.forEach((g,i)=>{
   const count=selected.filter(r=>c.index.get(r.id).some(m=>m.key===g.key)).length;
   assert.ok(count>0);
   if(i)assert.ok(C.compare(opts[i-1],g)<0);
   const issue=g.conflict?'読み競合':g.name==='要確認'?'名称要確認':!g.reading?(/[一-龯々]/.test(g.name)?'漢字の読み不足':C.order(g)[0]?'英字末尾':'表記順'):g.name==='ソルボ'?'表記と読みの対応を確認':'';
   lines.push('|'+[i+1,g.name,g.reading||'未登録',count,issue].join('|')+'|');
 });
 lines.push('');
}
if(process.argv.includes('--report'))fs.writeFileSync('MAKERS.md',lines.join('\n'));
