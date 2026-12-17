const {chromium,webkit}=require('playwright');
const fs=require('node:fs');
const assert=require('node:assert/strict');
const companies=require("../company.js");
const data=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const employee=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
assert.deepEqual(employee,data.filter(companies.current));
const group=r=>(r.companyGroups||[]).find(g=>g.name==='田沢製作所'&&g.role==='publisher');
const makerAudits = {};
// Read-only audit of the actual candidate, not the committed baseline.
for (const [app,rows,extended] of [['dev',data.filter(companies.current),true],['live',employee,false]]) {
 const model=companies.create(app==='dev'?data:employee,extended);
 const options=model.options(rows);
 const counts=new Map();
 for(const row of rows) for(const g of model.index.get(row.id)) counts.set(g.key,(counts.get(g.key)||0)+1);
 const labels=new Map();
 for(const g of options) {const k=companies.key(g.name);labels.set(k,(labels.get(k)||0)+1);}
 makerAudits[app]={app,rows:rows.length,options:options.length,noMaker:rows.filter(r=>!model.index.get(r.id).length).length,noMakerRows:rows.filter(r=>!model.index.get(r.id).length).map(r=>({id:r.id,maker:r.maker,title:r.title,name:r.name,companyGroups:r.companyGroups})),duplicates:[...labels].filter(x=>x[1]>1),items:options.map(g=>({name:g.name,reading:g.reading,conflict:!!g.conflict,count:counts.get(g.key)}))};
}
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
     if(url.pathname.endsWith('/company.js'))return route.fulfill({contentType:'application/javascript',body:fs.readFileSync('company.js','utf8')});
     if(url.pathname.endsWith('/index.html'))return route.fulfill({contentType:'text/html',body:fs.readFileSync(app+'/index.html','utf8')});
     if(url.pathname.endsWith('/catalogs.js'))return route.fulfill({contentType:'application/javascript',body:'window.CATALOGS='+JSON.stringify(app==='dev'?data:employee)+';'});
     return route.fulfill({status:404,body:''});
    });
    await page.goto('https://catalog.test/'+app+'/index.html');
    for(const width of [390,1024]){
      await page.setViewportSize({width,height:844});
      const stats=await page.evaluate(fs.readFileSync('scripts/test_company_ui.js','utf8')+'('+JSON.stringify(app)+')');
      assert.equal(stats.total,data.filter(companies.current).length);
    }
    if(app==='live'){
      assert.equal(await page.locator('#status,.publishername').count(),0);
      assert.equal(await page.evaluate(()=>data.length),data.filter(companies.current).length);
      const maker=employee.find(r=>r.companyGroups?.some(g=>g.role==='manufacturer'));
      const manufacturer=maker.companyGroups.find(g=>g.role==='manufacturer');
      const value='company:'+manufacturer.id;
      await page.locator('#basicMakerSelect').selectOption(value);
      const expectedRows=employee.filter(r=>r.companyGroups?.some(g=>g.role==='manufacturer'&&g.id===manufacturer.id));
      assert.ok(parseInt(await page.locator('#count').innerText())>=expectedRows.length);
      assert.equal(await page.locator('.publishername').count(),0);
      results.push({engine,app,current:employee.length,...(engine==='chromium'?{makerAudit:makerAudits[app]}:{})});
      await page.close();
      continue;
    }
    const key='company:'+group(expected[0]).id;
    if(app==='dev')await page.locator('#advanced summary').click();
    await page.locator(app==='dev'?'#maker':'#basicMakerSelect').selectOption(key);
    const current=expected.filter(companies.current);
    const count=await page.locator('#results article').count();
    assert.equal(count,current.length);
    const names=await page.locator('#results .publishername').allTextContents();
    const distinct=current.filter(r=>r.maker.trim().normalize('NFKC').toLowerCase()!=='田沢製作所'&&!(r.companyGroups||[]).some(g=>g.role==='manufacturer'&&g.id===group(r).id));
    assert.equal(names.filter(n=>n==='取扱元・発行元：田沢製作所').length,distinct.length);
    results.push({engine,app,current:count,all:expected.length,labels:distinct.length,...(engine==='chromium'?{makerAudit:makerAudits[app]}:{})});
    await page.close();
   }
  }finally{await browser.close();}
 }
 console.log(JSON.stringify(results));
})().catch(()=>{process.exitCode=1;});
