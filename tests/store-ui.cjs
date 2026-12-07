// Browser response fixtures only: no real customer data, email or database write.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const dist=path.join(__dirname,'../dist');
const SHOTS='/tmp/dsgn/r30/shots';fs.mkdirSync(SHOTS,{recursive:true});
const SLUGS=[['content-review','工业级内容审核','Industrial-grade content review'],['storyboard','商品分镜','Product storyboard'],['data-collect','外部数据采集','External data collection'],['ad-diagnosis','广告诊断','Ad diagnosis'],['viral-remake','爆款复刻','Viral video remake']];
const MIME={'.html':'text/html','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.webp':'image/webp','.json':'application/json'};
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 const context=await browser.newContext({permissions:['clipboard-read','clipboard-write']});
 const page=await context.newPage();page.setDefaultTimeout(5000);
 const errors=[];page.on('pageerror',error=>errors.push(error.message));
 let authenticated=false,productUpdates=true,signups={},statuses=Object.fromEntries(SLUGS.map(([slug])=>[slug,'preparing'])),signupAttempts=0,lastSignup=null,rateLimited=false;
 const session=()=>({authenticated,user:authenticated?{id:'fixture-user',display_name:'Fixture user'}:null,csrf_token:'fixture-csrf'});
 const workflows=()=>({authenticated,product_updates:authenticated?productUpdates:null,items:SLUGS.map(([slug,zh,en])=>({slug,status:statuses[slug],name_zh:zh,name_en:en,signup:signups[slug]||null}))});
 await page.route('**/*',route=>{
  const req=route.request(),url=new URL(req.url()),json=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
  if(url.pathname==='/api/auth/session')return json(session());
  if(url.pathname==='/api/store/workflows')return json(workflows());
  if(url.pathname==='/api/store/signups'){
   signupAttempts++;lastSignup=req.postDataJSON();assert.equal(req.headers()['x-csrftoken'],'fixture-csrf','signup sends the CSRF token');
   if(rateLimited)return json({error:{code:'RATE_LIMITED',message:'请求较频繁，请稍后重试。'},request_id:'fixture'},429);
   signups[lastSignup.workflow]={notify:lastSignup.notify,created_at:'2026-12-05T10:00:00+00:00'};
   return json({workflow:lastSignup.workflow,notify:lastSignup.notify,created_at:signups[lastSignup.workflow].created_at,created:true},201);
  }
  if(url.pathname==='/api/account/profile')return json({display_name:'Fixture user',email:'fixture@example.test',avatar_url:null});
  if(url.pathname==='/api/account/preferences')return json({product_updates:productUpdates});
  if(url.pathname==='/api/account/sessions')return json({items:[],next_offset:null});
  if(url.pathname==='/api/account/deletion-eligibility')return json({available:false,eligible:false,blockers:[],policy_version:'fixture-policy',request:null});
  if(url.pathname.startsWith('/api/'))return json({error:{code:'NOT_FOUND'}},404);
  const file=path.join(dist,decodeURIComponent(url.pathname));
  if(fs.existsSync(file)&&fs.statSync(file).isFile())return route.fulfill({contentType:MIME[path.extname(file)]||'application/octet-stream',body:fs.readFileSync(file)});
  return route.fulfill({status:200,body:''});
 });
 const shot=name=>page.screenshot({path:path.join(SHOTS,name),fullPage:true});
 // Catalog, Chinese.
 await page.setViewportSize({width:1440,height:1000});
 await page.goto('http://127.0.0.1/pages/store.html');
 await page.locator('.store-card').first().waitFor();
 assert.equal(await page.locator('.store-card').count(),5,'catalog lists five workflows');
 assert.equal(await page.locator('.store-card--ask').count(),0,'no ask card');
 assert.equal(await page.locator('.store-card__src, #store-filter-src').count(),0,'no source rows or source filter');
 assert.equal((await page.locator('.store-tabs span[aria-disabled="true"]').count()),2,'two disabled tabs');
 assert.equal(await page.locator('.store-tabs a[href="#"]').count(),0,'disabled tabs are not placeholder links');
 await page.locator('#store-count').filter({hasText:'共 5 条 · 0 条已上架'}).waitFor();
 await page.locator('#store-search-input').fill('分镜');
 await page.locator('#store-count').filter({hasText:'共 1 条 · 0 条已上架'}).waitFor();
 assert.equal(await page.locator('.store-card:visible').count(),1,'search narrows the grid');
 await page.locator('#store-search-input').fill('');
 const pick=async(key,label)=>{await page.locator(`button[aria-controls="store-filter-${key}-menu"]`).click();await page.locator(`#store-filter-${key}-menu [role="option"]`,{hasText:label}).first().click();assert.equal(await page.locator(`#store-filter-${key}-menu`).isHidden(),true,'menu closes after a choice');};
 assert.equal(await page.locator('.store-filters .sage-select__toggle').count(),3,'native selects are replaced by menus');assert.equal(await page.locator('.store-filters select').evaluateAll(list=>list.every(node=>node.parentElement.classList.contains('sage-select')&&getComputedStyle(node).opacity==='0')),true,'native selects stay only as hidden value sources');
 await pick('status','已上架');
 await page.locator('#store-empty').waitFor({state:'visible'});
 await page.locator('#store-count').filter({hasText:'共 0 条 · 0 条已上架'}).waitFor();
 assert.equal(await page.locator('#store-filter-status-menu [aria-selected="true"]').innerText(),'已上架','chosen option is marked');
 await pick('status','全部');
 await page.locator('button[aria-controls="store-filter-scene-menu"]').focus();
 await page.keyboard.press('ArrowDown');await page.keyboard.press('ArrowDown');await page.keyboard.press('ArrowDown');await page.keyboard.press('Enter');
 assert.equal(await page.locator('#store-filter-scene').inputValue(),'内容与社媒 · 社媒与广告素材','keyboard picks a scene');
 assert.equal(await page.locator('.store-card:visible').count(),2,'scene filter narrows the grid');
 await page.locator('button[aria-controls="store-filter-scene-menu"]').click();await page.keyboard.press('Escape');
 assert.equal(await page.locator('#store-filter-scene-menu').isHidden(),true,'Escape closes the menu');
 await pick('scene','全部场景');
 await shot('store-zh-1440.png');
 await page.setViewportSize({width:390,height:844});await page.waitForTimeout(200);await shot('store-zh-390.png');
 await page.setViewportSize({width:1440,height:1000});
 const before=page.url();
 await page.locator('#store-copy-prompt').click();
 assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),'请阅读 https://store.sagegogo.com/install/market.md ，按里面的步骤把 Sage Store 接入你自己。','prompt copied');
 await page.locator('#store-copy-prompt').filter({hasText:'已复制'}).waitFor();
 assert.equal(page.url(),before,'copy never navigates');
 await page.locator('.store-tabs span[aria-disabled="true"]').first().click({force:true});
 assert.equal(page.url(),before,'disabled tab never navigates');
 // Catalog, English.
 await page.setViewportSize({width:1440,height:1000});
 await page.goto('http://127.0.0.1/pages/store-en.html');
 await page.locator('#store-count').filter({hasText:'5 workflows · 0 listed'}).waitFor();
 assert.equal(await page.locator('.store-card[href="store-viral-remake-en.html"]').count(),1,'English cards link to English details');
 await page.locator('#store-search-input').fill('storyboard');
 await page.locator('#store-count').filter({hasText:'1 workflows · 0 listed'}).waitFor();
 await shot('store-en-1440.png');
 // Detail, anonymous: the signup button leads to sign-in with a return to this page.
 await page.goto('http://127.0.0.1/pages/store-viral-remake.html');
 await page.locator('[data-store-signup-button]').waitFor();
 assert.equal(await page.locator('[data-store-updates-off]').isHidden(),true,'updates-off hint hidden for anonymous visitors');
 assert.equal(await page.locator('[data-store-login-hint]').isVisible(),true,'anonymous visitors see the sign-in hint');
 await shot('detail-zh-anonymous-1440.png');
 await Promise.all([page.waitForURL('**/auth.html?return=*'),page.locator('[data-store-signup-button]').click()]);
 assert.ok(decodeURIComponent(page.url()).includes('auth.html?return=/pages/store-viral-remake.html'),'anonymous signup returns to the detail page after sign-in: '+page.url());
 // Detail, signed in: register with notify on.
 authenticated=true;productUpdates=true;
 await page.goto('http://127.0.0.1/pages/store-viral-remake.html');
 await page.locator('[data-store-signup-button]').click();
 await page.locator('.store-status').filter({hasText:'已记录你的需求。'}).waitFor();
 assert.deepEqual(lastSignup,{workflow:'viral-remake',notify:true},'signup posts the workflow and notify flag');
 await page.locator('.store-status').filter({hasText:'发短信到你绑定的手机号'}).waitFor();
 await page.locator('.button.is-done').filter({hasText:'已登记需求'}).waitFor();
 assert.equal(await page.locator('[data-store-signup-button]').count(),0,'done state replaces the signup form');
 await shot('detail-zh-done-1440.png');
 // Done state persists from the API on the next visit.
 await page.goto('http://127.0.0.1/pages/store-viral-remake.html');
 await page.locator('.button.is-done').filter({hasText:'已登记需求'}).waitFor();
 assert.equal(signupAttempts,1,'an existing signup is not posted again');
 // Notify off: quiet done state.
 signups={};await page.goto('http://127.0.0.1/pages/store-storyboard.html');
 await page.locator('[data-store-notify]').uncheck();
 await page.locator('[data-store-signup-button]').click();
 await page.locator('.store-status').filter({hasText:'已记录你的需求。'}).waitFor();
 assert.deepEqual(lastSignup,{workflow:'storyboard',notify:false},'notify opt-out is posted');
 assert.ok(!(await page.locator('.store-status').textContent()).includes('手机号'),'quiet done state makes no notification promise');
 // Product updates off: the hint links to the notification settings.
 signups={};productUpdates=false;
 await page.goto('http://127.0.0.1/pages/store-data-collect.html');
 const hint=page.locator('[data-store-updates-off]');
 await hint.waitFor({state:'visible'});
 assert.equal(await page.locator('[data-store-login-hint]').isHidden(),true,'signed-in visitors do not see the sign-in hint');
 assert.ok((await hint.textContent()).includes('产品动态'),'updates-off hint explains the consequence');
 assert.equal(await hint.locator('a').getAttribute('href'),'profile.html#notifications','hint links to the notification settings');
 await shot('detail-zh-updates-off-1440.png');
 // The settings link lands on the renamed notification switch.
 await Promise.all([page.waitForURL('**/profile.html#notifications'),hint.locator('a').click()]);
 const toggle=page.getByRole('switch',{name:'产品动态'});await toggle.waitFor();
 assert.equal(await toggle.isChecked(),false,'the switch shows product updates off');
 assert.equal(await page.getByText('产品更新与使用技巧').count(),0,'old switch name is gone');
 await page.waitForFunction(()=>{const box=document.getElementById('notifications').getBoundingClientRect();return box.top>=0&&box.top<innerHeight;});
 assert.equal(await page.locator('[data-profile-view="information"][aria-current="page"]').count()>0,true,'personal information stays the current settings view');
 await shot('profile-notifications-zh-1440.png');
 await page.goto('http://127.0.0.1/pages/store-data-collect.html');await hint.waitFor({state:'visible'});
 // Rate limited signup keeps the form and shows the error.
 productUpdates=true;rateLimited=true;
 await page.locator('[data-store-signup-button]').click();
 await page.locator('[data-store-status]').filter({hasText:'请求较频繁，请稍后重试。'}).waitFor();
 assert.equal(await page.locator('[data-store-signup-button]').isVisible(),true,'rate limit keeps the signup form');
 rateLimited=false;
 // Listed workflows hide the signup box.
 statuses['data-collect']='listed';
 await page.goto('http://127.0.0.1/pages/store-data-collect.html');
 await page.waitForTimeout(300);
 assert.equal(await page.locator('[data-store-signup]').isHidden(),true,'listed workflows take no signups');
 statuses['data-collect']='preparing';
 // English detail: full signup flow in English.
 signups={};authenticated=true;
 await page.goto('http://127.0.0.1/pages/store-ad-diagnosis-en.html');
 await page.locator('[data-store-signup-button]').filter({hasText:'Register interest'}).click();
 await page.locator('.store-status').filter({hasText:'Your request has been recorded.'}).waitFor();
 assert.deepEqual(lastSignup,{workflow:'ad-diagnosis',notify:true});
 await page.locator('.button.is-done').filter({hasText:'Interest registered'}).waitFor();
 await shot('detail-en-done-1440.png');
 await page.setViewportSize({width:390,height:844});
 await page.goto('http://127.0.0.1/pages/store-content-review.html');
 await page.locator('[data-store-signup-button]').waitFor();await page.waitForTimeout(200);
 await shot('detail-zh-anonymous-390.png');
 assert.deepEqual(errors,[],'no page errors: '+errors.join(' | '));
 await browser.close();
 // Static release checks: no internal source names; store pages stay out of search results.
 for(const file of fs.readdirSync(path.join(dist,'pages')).filter(name=>/^store.*\.html$/.test(name))){
  const html=fs.readFileSync(path.join(dist,'pages',file),'utf8');
  for(const term of ['SV-Agent','AD Agent','<h2>来源</h2>','<h2>Source</h2>','store-card__src'])assert.ok(!html.includes(term),file+' has no '+term);
 }
 for(const name of ['store','store-en','store-viral-remake','store-viral-remake-en']){
  const html=fs.readFileSync(path.join(dist,'pages',name+'.html'),'utf8');
  assert.ok(html.includes('<meta name="robots" content="noindex,nofollow">'),name+': noindex');
 }
 assert.ok(!fs.readFileSync(path.join(dist,'sitemap.xml'),'utf8').includes('store'),'store stays out of the sitemap');
 console.log('Store UI contracts passed: catalog, filters, copy prompt, signup states, English parity, noindex');
})().catch(error=>{console.error(error);process.exit(1);});
