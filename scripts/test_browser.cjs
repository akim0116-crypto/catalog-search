const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const row=(id,title,maker,fields,parts,status,extra={})=>({id,title,maker,fields,parts,status,kinds:['製品カタログ'],size:100,link:'https://example.com/'+id,...extra});
const data=[row('a','AFO 小児','Össur',['短下肢装具'],['対象：小児'],'最新',{aliases:['オズール'],publishers:['啓愛'],makerReading:'おずーる'}),row('b','KAFO 成人','Ottobock',['長下肢装具'],['対象：成人'],'最新'),row('c','AFO 小児 旧版','Össur',['短下肢装具'],['対象：小児'],'旧版')];
(async()=>{
 for(const [engine,launcher] of [['chromium',chromium],['webkit',webkit]]){
 const browser=await launcher.launch({headless:true});
 try{
 for(const app of ['dev','live']){
  for(const width of [390,1024]){
   const context=await browser.newContext({viewport:{width,height:844},hasTouch:width===390,serviceWorkers:'block'});
   const page=await context.newPage();
   const errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',async route=>{
    const url=new URL(route.request().url());
    if(url.origin!=='https://catalog.test')return route.abort();
    if(url.pathname==='/'+app+'/index.html')return route.fulfill({contentType:'text/html',body:fs.readFileSync(app+'/index.html','utf8')});
    if(url.pathname.endsWith('/catalogs.js'))return route.fulfill({contentType:'application/javascript',body:'window.CATALOGS='+JSON.stringify(data)+';'});
    return route.fulfill({status:404,body:''});
   });
   await page.goto('https://catalog.test/'+app+'/index.html');
   const count=async n=>{await page.waitForFunction(n=>document.getElementById('count').textContent===n+'件 / 登録 3件',n,{timeout:5000});};
   await count(2);
   for(const q of ['ossur 小児','おずーる AFO','啓愛','KAFO','AFO']){
    await page.locator('#q').fill(q);await count(1);
   }
   await page.locator('#clear').click();await count(2);
   await page.locator('#q').fill('不存在');await count(0);
   await page.locator('#clear').click();await count(2);
   if(app==='dev'){
    await page.locator('#advanced summary').click();
    await page.locator('#maker').selectOption('Össur');await count(1);
    await page.locator('#status').selectOption('');await count(2);
    await page.locator('#target').selectOption('対象：成人');await count(0);
    await page.locator('#clear').click();await count(2);
   }else{
    await page.locator('#basicMakerSelect').selectOption('Össur');await count(1);
    await page.locator('#cats').selectOption('長下肢装具');await count(0);
    await page.locator('#clear').click();await count(2);
   }
   assert.deepEqual(errors,[]);
   await context.close();
   console.log('Browser search passed:',engine,app,width);
  }
 }
 }finally{await browser.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
