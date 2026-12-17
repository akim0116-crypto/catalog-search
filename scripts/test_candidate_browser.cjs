const {chromium,webkit}=require('playwright');
const fs=require('node:fs');
const assert=require('node:assert/strict');
const data=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const group=r=>(r.companyGroups||[]).find(g=>g.name==='田沢製作所'&&g.role==='publisher');
const expected=data.filter(group);
assert.ok(expected.length>0);
(async()=>{
 const results=[];
 for(const [engine,launcher] of [['chromium',chromium],['webkit',webkit]]){
  const browser=await launcher.launch();
  try{
   for(const app of ['dev','live']){
    const page=await browser.newPage({viewport:{width:390,height:844},serviceWorkers:'block'});
    await page.route('**/*',async route=>{
     const url=new URL(route.request().url());
     if(url.origin!=='https://catalog.test')return route.abort();
     if(url.pathname.endsWith('/index.html'))return route.fulfill({contentType:'text/html',body:fs.readFileSync(app+'/index.html','utf8')});
     if(url.pathname.endsWith('/catalogs.js'))return route.fulfill({contentType:'application/javascript',body:'window.CATALOGS='+JSON.stringify(data)+';'});
     return route.fulfill({status:404,body:''});
    });
    await page.goto('https://catalog.test/'+app+'/index.html');
    const key='company:'+group(expected[0]).id;
    if(app==='dev')await page.locator('#advanced summary').click();
    await page.locator(app==='dev'?'#maker':'#basicMakerSelect').selectOption(key);
    const current=expected.filter(r=>r.status!=='旧版');
    const count=await page.locator('#results article').count();
    assert.equal(count,current.length);
    const names=await page.locator('#results .publishername').allTextContents();
    const distinct=current.filter(r=>r.maker.trim().normalize('NFKC').toLowerCase()!=='田沢製作所'&&!(r.companyGroups||[]).some(g=>g.role==='manufacturer'&&g.id===group(r).id));
    assert.equal(names.filter(n=>n==='取扱元・発行元：田沢製作所').length,distinct.length);
    results.push({engine,app,current:count,all:expected.length,labels:distinct.length});
    await page.close();
   }
  }finally{await browser.close();}
 }
 console.log(JSON.stringify(results));
})().catch(()=>{process.exitCode=1;});
