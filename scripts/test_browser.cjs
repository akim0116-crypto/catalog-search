const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const row=(id,title,maker,fields,parts,status,extra={})=>({id,title,maker,fields,parts,status,kinds:['製品カタログ'],size:100,link:'https://example.com/'+id,...extra});
const data=[row('a','AFO 小児','Össur',['短下肢装具'],['対象：小児'],'最新',{aliases:['オズール','OtherName'],brands:['Push','あゆみ'],publishers:['啓愛'],makerReading:'おずーる',companyGroups:[{id:'pub',role:'publisher',name:'啓愛',reading:'けいあい'}]}),row('b','KAFO 成人','Ottobock',['長下肢装具'],['対象：成人'],'最新'),row('c','AFO 小児 旧版','Össur',['短下肢装具'],['対象：小児'],'旧版')];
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
    if(url.pathname.endsWith('/company.js'))return route.fulfill({contentType:'application/javascript',body:fs.readFileSync('company.js','utf8')});
    if(url.pathname==='/'+app+'/index.html')return route.fulfill({contentType:'text/html',body:fs.readFileSync(app+'/index.html','utf8')});
    if(url.pathname.endsWith('/catalogs.js'))return route.fulfill({contentType:'application/javascript',body:'window.CATALOGS='+JSON.stringify(data)+';'});
    return route.fulfill({status:404,body:''});
   });
   await page.goto('https://catalog.test/'+app+'/index.html');
   let total=app==='dev'?data.length:2;
   const count=async n=>{await page.waitForFunction(({n,total})=>document.getElementById('count').textContent===n+'件 / 登録 '+total+'件',{n,total},{timeout:5000});};
   await count(2);
   assert.equal(await page.locator('#status').count(),app==='dev'?1:0);
   assert.equal(await page.locator('.publishername').count(),app==='dev'?1:0);
   assert.equal(await page.locator('#maker option[value="company:pub"]').count(),app==='dev'?1:0);
   for(const term of ['OtherName','あゆみ','Ｐｕｓｈ','けいあい']){
    await page.locator('#q').fill(term); await count(app==='dev'?1:0);
   }
   for(const q of ['ossur 小児','おずーる AFO','啓愛','KAFO','AFO']){
    await page.locator('#q').fill(q);await count(app==='live'&&q==='啓愛'?0:1);
   }
   await page.locator('#clear').click();await count(2);
   await page.locator('#q').fill('不存在');await count(0);
   await page.locator('#clear').click();await count(2);
   if(app==='dev'){
    await page.locator('#advanced summary').click();
    await page.locator('#maker').selectOption('unknown:össur');await count(1);
    await page.locator('#status').selectOption('');await count(2);
    await page.locator('#target').selectOption('対象：成人');await count(1);
    assert.equal(await page.locator('#maker').inputValue(),'');
    assert.equal(await page.locator('#maker option[value="unknown:ottobock"]').count(),1);
    await page.locator('#clear').click();await count(2);
    await page.locator('#q').fill('KAFO');await count(1);
    assert.equal(await page.locator('#maker option[value="unknown:össur"]').count(),0);
    await page.locator('#clear').click();await count(2);
   }else{
    await page.locator('#basicMakerSelect').selectOption('unknown:össur');await count(1);
    await page.locator('#cats').selectOption('長下肢装具');await count(1);
    await page.locator('#clear').click();await count(2);
   }
   if(app==='dev'){
    const grouped=[row('d','徳武産業総合カタログ','徳武産業',['靴'],[],'最新',{brands:['あゆみ','あゆみシューズ'],aliases:['AYUMI','TOKUTAKE'],companyGroups:[{id:'tokutake',name:'徳武産業',reading:'とくたけさんぎょう',role:'manufacturer'}]}),row('e','あゆみ旧版','あゆみ',['靴'],[],'旧版',{companyGroups:[{id:'tokutake',name:'徳武産業',reading:'とくたけさんぎょう',role:'manufacturer'}]}),row('f','旧版専用','旧版専用',['靴'],[],'旧版'),row('g','装具資料','Alpha',['靴'],[],'最新',{companyGroups:[{id:'tazawa',name:'田沢製作所',reading:'たざわ',role:'publisher',aliases:['TAZAWA'],brands:['Push']},{id:'alpha',name:'Alpha',role:'manufacturer'}]}),row('h','田沢未確認資料','田沢製作所',['靴'],[],'最新'),row('i','English A','Beta',['靴'],[],'最新',{companyGroups:[{id:'beta',name:'Beta',reading:'あ',role:'manufacturer'},{id:'beta',name:'Beta',role:'publisher'}]})];
    await page.unroute('**/*');
    await page.route('**/*',async route=>{
      const url=new URL(route.request().url());
      if(url.origin!=='https://catalog.test')return route.abort();
    if(url.pathname.endsWith('/company.js'))return route.fulfill({contentType:'application/javascript',body:fs.readFileSync('company.js','utf8')});
      if(url.pathname.endsWith('/index.html'))return route.fulfill({contentType:'text/html',body:fs.readFileSync('dev/index.html','utf8')});
      if(url.pathname.endsWith('/catalogs.js'))return route.fulfill({contentType:'application/javascript',body:'window.CATALOGS='+JSON.stringify(grouped)+';'});
      return route.fulfill({status:404,body:''});
    });
    total=grouped.length;
    await page.reload();
    await page.locator('#clear').click();
    await count(4);
    assert.deepEqual(await page.locator('#results .publishername').allTextContents(),['取扱元・発行元：田沢製作所']);
    assert.deepEqual(await page.locator('#maker option').evaluateAll(es=>es.map(e=>e.value)),['','company:beta','company:tazawa','company:tokutake','company:alpha']);
    if(!await page.locator('#advanced').evaluate(e=>e.open))await page.locator('#advanced summary').click();
    await page.locator('#maker').selectOption('company:tazawa');await count(2);
    const notes=page.locator('#results .publishername');
    assert.deepEqual(await notes.allTextContents(),['取扱元・発行元：田沢製作所']);
    for(const q of ['田沢製作所','タザワ','tazawa','Ｐｕｓｈ','Push 装具']){
      await page.locator('#clear').click();
      await page.locator('#q').fill(q);await count(['田沢製作所','タザワ'].includes(q)?2:1);
      assert.deepEqual(await notes.allTextContents(),['取扱元・発行元：田沢製作所']);
    }
    for(const q of ['Alpha','Beta','とくたけさんぎょう']){
      await page.locator('#q').fill(q);await count(1);
      assert.equal(await notes.count(),q==='Alpha'?1:0);
    }
    await page.locator('#clear').click();
    assert.equal(await page.locator('#maker option[value="company:tokutake"]').count(),1);
    assert.equal(await page.locator('#maker option[value="unknown:旧版専用"]').count(),0);
    if(!await page.locator('#advanced').evaluate(e=>e.open))await page.locator('#advanced summary').click();
    await page.locator('#maker').selectOption('company:tokutake');await count(1);
    await page.locator('#status').selectOption('');await count(2);
    for(const q of ['あゆみ','AYUMI','徳武産業','TOKUTAKE']){
      await page.locator('#clear').click();await page.locator('#q').fill(q);await count(app==='live'&&q==='啓愛'?0:1);
    }
   }
   assert.deepEqual(errors,[]);
   await context.close();
   console.log('Browser search passed:',engine,app,width);
  }
 }
 }finally{await browser.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
