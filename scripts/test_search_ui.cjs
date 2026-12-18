const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const app=process.argv[2]||'dev';
const html=fs.readFileSync(app+'/index.html','utf8');
const script=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
class Element {
 constructor(){this.value='';this.children=[];this.classList={toggle(){},add(){}};}
 append(...items){this.children.push(...items)}
 add(item){this.append(item)}
 replaceChildren(...items){this.children=items}
 setAttribute(){}
 get options(){return this.children}
 get lastChild(){return this.children.at(-1)}
}
const elements=new Map();
const el=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id)};
el('status').value='current';el('sort').value='default';
const row=(id,title,maker,fields,parts,status,extra={})=>({id,title,maker,fields,parts,status,kinds:['製品カタログ'],size:100,link:'https://example.com/'+id,...extra});
const data=[row('a','AFO 小児','Össur',['短下肢装具'],['対象：小児','部位：足関節'],'最新',{aliases:['オズール'],publishers:['啓愛'],makerReading:'おずーる',companyGroups:[{id:'ossur',name:'Össur',role:'manufacturer'},{id:'keiai',name:'啓愛',role:'publisher',aliases:['KEIAI']}]}),row('b','KAFO 成人','Ottobock',['長下肢装具'],['対象：成人'],'最新'),row('c','AFO 小児 旧版','Össur',['短下肢装具'],['対象：小児'],'旧版')];
const storage=new Map();
const context={window:{CATALOGS:data,addEventListener(){}},document:{getElementById:el,querySelector:el,createElement:()=>new Element(),addEventListener(){}},localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},sessionStorage:{getItem:()=>null},navigator:{},Option:class{constructor(text,value){this.text=text;this.value=value}},console};
vm.createContext(context);vm.runInContext(fs.readFileSync("company.js","utf8"),context);vm.runInContext(script,context);
const count=n=>assert.equal(el('count').textContent,n+'件 / 登録 '+(app==='dev'?3:2)+'件');
const query=q=>{el('q').value=q;el('q').oninput()};
count(2);assert.equal(el('results').children[0].children.some(e=>e.textContent==='取扱元・発行元：啓愛'),app==='dev');query('KEIAI');count(app==='dev'?1:0);el('clear').onclick();count(2);if(app==='dev'){assert.ok(el('maker').children.flatMap(g=>g.children||[g]).some(o=>o.value==='company:ossur'));}else{assert.equal(el('maker').options[1].value,'company:ossur');}query('ossur 小児');count(1);query('おずーる AFO');count(1);query('啓愛');count(app==='dev'?1:0);query('KAFO');count(1);query('AFO');count(1);
if(app==='live'){
 el('clear').onclick();el('basicMakerSelect').value='unknown:ottobock';el('basicMakerSelect').onchange();count(1);
 el('clear').onclick();count(2);
 el('cats').value='長下肢装具';el('cats').onchange();count(1);
 query('AFO');count(0);el('clear').onclick();count(2);
 console.log('Employee search UI simulation passed');process.exit(0);
}
el('status').value='';el('status').onchange();count(2);
el('target').value='対象：成人';el('target').onchange();count(0);
el('clear').onclick();count(2);assert.equal(el('q').value,'');assert.equal(el('target').value,'');
el('results').children[0].children[0].lastChild.onclick();el('tabs').children[1].onclick();count(1);
el('clear').onclick();count(2);el('list').onclick();assert.equal(storage.get('devLayout'),'list');
console.log('Search UI simulation passed');
