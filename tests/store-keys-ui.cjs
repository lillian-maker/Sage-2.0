// Browser response fixtures only: no real customer data, key material or database write.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const root=path.join(__dirname,'..');
const SHOTS=process.env.SHOTS||'/tmp/dsgn/r32/shots/m4';fs.mkdirSync(SHOTS,{recursive:true});
const MIME={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.webp':'image/webp','.json':'application/json'};
const ACCOUNT='11111111-1111-4111-8111-111111111111',BUSINESS='22222222-2222-4222-8222-222222222222';
const WORKFLOWS=[['content-review','工业级内容审核','Industrial-grade content review'],['storyboard','商品分镜','Product storyboard'],['data-collect','外部数据采集','External data collection'],['ad-diagnosis','广告诊断','Ad diagnosis'],['viral-remake','爆款复刻','Viral video remake']];
const hour=3600000,day=24*hour,iso=ms=>new Date(ms).toISOString();
let seq=0;
function makeKey(name,extra={}){seq++;const last4=String(seq).padStart(4,'0').slice(-4),now=Date.now();return {id:`00000000-0000-4000-8000-${String(seq).padStart(12,'0')}`,name,display:`sk-sage-1111-ab${String(seq).padStart(2,'0')}…${last4}`,prefix:`sk-sage-1111-ab${String(seq).padStart(2,'0')}`,last4,workflows:[],monthly_budget:500,per_run_cap:100,month_used:'0',reserved:'0',validity_days:90,expires_at:iso(now+90*day),rotation_ends_at:null,last_used_at:iso(now-seq*hour),created_at:iso(now-10*day),created_by:'李琳',source:'manual',client_name:'',status:'active',...extra};}
function sampleKeys(){seq=0;return [makeKey('Claude',{month_used:'320',reserved:'150'}),makeKey('Cursor',{month_used:'410'}),makeKey('扣子',{monthly_budget:200,per_run_cap:50,month_used:'40',expires_at:iso(Date.now()+6.5*day),status:'expiring'}),makeKey('ChatGPT',{monthly_budget:300,last_used_at:null}),makeKey('ChatGPT',{monthly_budget:300,month_used:'120',rotation_ends_at:iso(Date.now()+22.5*hour),status:'rotating'})];}
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 const context=await browser.newContext({permissions:['clipboard-read','clipboard-write']});
 const page=await context.newPage();page.setDefaultTimeout(5000);
 const errors=[],writes=[],shots=[];page.on('pageerror',error=>errors.push(error.message));
 let state;
 function reset(extra={}){state={authenticated:true,role:'owner',kind:'personal',keys:sampleKeys(),budget:2000,used:'890',shared:null,listed:[],denied:0,confirm:null,deviceCode:'HKQT-7342',deviceUsed:false,...extra};}
 reset();
 const live=()=>state.keys;
 const atLimit=()=>live().filter(key=>key.status!=='rotating').length>=20;
 const budget=()=>({monthly_budget:state.budget,month_used:state.used,remaining:state.budget===null?null:String(Math.max(0,state.budget-Number(state.used)))});
 const workflows=()=>WORKFLOWS.map(([slug,zh,en])=>({slug,name_zh:zh,name_en:en,status:state.listed.includes(slug)?'listed':'preparing'}));
 const fullKey=()=>'sk-sage-1111-'+Math.random().toString(36).slice(2,10).padEnd(8,'x')+'abcdefghijklmnopqrstuvwx';
 await page.route('**/*',async route=>{
  const req=route.request(),url=new URL(req.url()),method=req.method(),json=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)}),fail=(code,status)=>json({error:{code,message:code},request_id:'fixture'},status);
  const p=url.pathname,body=method==='GET'?null:req.postDataJSON();
  if(p==='/api/auth/session')return json({authenticated:state.authenticated,user:state.authenticated?{id:'fixture-user',display_name:'李琳'}:null,csrf_token:'fixture-csrf',active_account_id:ACCOUNT,accounts:[{id:ACCOUNT,name:'李琳',kind:state.kind,role:state.role}]});
  if(p.startsWith('/api/store/')){
   if(method!=='GET'){writes.push({path:p,body,headers:req.headers()});assert.equal(req.headers()['x-csrftoken'],'fixture-csrf',p+' sends CSRF');}
   if(/^\/api\/store\/(keys|budget)/.test(p))assert.equal(req.headers()['x-billing-account'],ACCOUNT,p+' sends X-Billing-Account');
   if(p==='/api/store/device'||p==='/api/store/device/account'||p==='/api/store/device/confirm'||p==='/api/store/device/deny'){
    const raw=(url.searchParams.get('code')||body?.code||'').toUpperCase().replace(/[^A-Z0-9]/g,'');
    if(raw==='EXPD2345')return fail('DEVICE_CODE_EXPIRED',410);
    if(raw!==state.deviceCode.replace('-',''))return fail('DEVICE_CODE_INVALID',404);
    if(state.deviceUsed)return fail('DEVICE_CODE_USED',409);
    if(p==='/api/store/device')return json({user_code:state.deviceCode,client_name:'Codex',expires_at:iso(Date.now()+13*60000-10000),accounts:[{id:ACCOUNT,name:'李琳',kind:'personal',role:'owner',balance:'4200.00'},{id:BUSINESS,name:'众妙之门',kind:'business',role:'member',balance:null}]});
    if(p==='/api/store/device/account'){if(url.searchParams.get('account_id')!==ACCOUNT)return fail('OWNER_REQUIRED',403);return json({keys:live().map(key=>({id:key.id,name:key.name,display:key.display,last_used_at:key.last_used_at,status:key.status})),count:live().length,limit:20,at_limit:atLimit(),budget:budget(),workflows:workflows()});}
    if(p==='/api/store/device/deny'){state.denied++;state.deviceUsed=true;return json({state:'denied'});}
    state.confirm=body;state.deviceUsed=true;const item=makeKey(body.name,{workflows:body.workflows,monthly_budget:body.monthly_budget,per_run_cap:body.per_run_cap,validity_days:body.validity_days,expires_at:iso(Date.now()+body.validity_days*day),source:'device',client_name:'Codex',last_used_at:null});
    const replaced=body.replace_key_id?live().find(key=>key.id===body.replace_key_id):null;return json({item,account:{id:ACCOUNT,name:'李琳',kind:'personal'},replaced:replaced||null});
   }
   if(state.role==='member')return fail('FORBIDDEN',403);
   if(p==='/api/store/keys'&&method==='GET')return json({account:{id:ACCOUNT,name:'李琳',kind:state.kind},role:state.role,can_manage:state.role==='owner',can_revoke:true,limit:20,count:live().length,at_limit:atLimit(),budget:budget(),balance:'4200',balance_scope:state.kind==='business'?'business_shared':'account',keys:live(),workflows:workflows(),...(state.shared?{shared_blocked:state.shared}:{})});
   if(p==='/api/store/keys'){if(state.role!=='owner')return fail('OWNER_REQUIRED',403);if(atLimit())return fail('KEY_LIMIT_REACHED',409);const item=makeKey(body.name,{workflows:body.workflows,monthly_budget:body.monthly_budget,per_run_cap:body.per_run_cap,validity_days:body.validity_days,expires_at:iso(Date.now()+body.validity_days*day),last_used_at:null,created_at:iso(Date.now())});state.keys.unshift(item);return json({key:fullKey(),item},201);}
   if(p==='/api/store/budget'){if(state.role!=='owner')return fail('OWNER_REQUIRED',403);state.budget=body.monthly_budget;return json({budget:budget()});}
   const match=p.match(/^\/api\/store\/keys\/([^/]+)\/(update|rotate|revoke|calls)$/);
   if(match){const key=live().find(item=>item.id===match[1]);if(!key)return fail('KEY_NOT_FOUND',404);
    if(match[2]==='calls')return json({offset:Number(url.searchParams.get('offset')||0),next_offset:null,items:[{created_at:iso(Date.now()-hour),tool:'sage_run',run_id:'R20261202-0045',ip:'203.0.113.24',outcome:'ok',credits:'0'},{created_at:iso(Date.now()-2*hour),tool:'sage_quote',run_id:'',ip:'203.0.113.24',outcome:'WORKFLOW_NOT_READY',credits:'0'},{created_at:iso(Date.now()-3*hour),tool:'sage_quote',run_id:'',ip:'203.0.113.24',outcome:'BUDGET_BLOCKED',credits:'0'},{created_at:iso(Date.now()-4*hour),tool:'sage_quote',run_id:'',ip:'203.0.113.24',outcome:'INSUFFICIENT_CREDITS',credits:'0'}]});
    if(match[2]==='revoke'){state.keys=live().filter(item=>item!==key);return json({id:key.id,revoked_at:iso(Date.now())});}
    if(state.role!=='owner')return fail('OWNER_REQUIRED',403);
    if(match[2]==='update'){Object.assign(key,body);return json({item:key});}
    const item=makeKey(key.name,{workflows:key.workflows,monthly_budget:key.monthly_budget,per_run_cap:key.per_run_cap,last_used_at:null,created_at:iso(Date.now())});key.rotation_ends_at=iso(Date.now()+24*hour);key.status='rotating';state.keys.unshift(item);return json({key:fullKey(),item,old:key},201);
   }
   return fail('NOT_FOUND',404);
  }
  if(p.startsWith('/api/account/profile'))return json({display_name:'李琳',email:'fixture@example.test',avatar_url:null});
  if(p.startsWith('/api/'))return json({error:{code:'NOT_FOUND'}},404);
  const file=path.join(root,decodeURIComponent(p));
  if(file.startsWith(root)&&fs.existsSync(file)&&fs.statSync(file).isFile())return route.fulfill({contentType:MIME[path.extname(file)]||'application/octet-stream',body:fs.readFileSync(file)});
  return route.fulfill({status:404,body:''});
 });
 const shot=async name=>{await page.waitForTimeout(120);const file=path.join(SHOTS,name+'.png');await page.screenshot({path:file,fullPage:!(await page.locator('dialog[open]').count())});shots.push(file);};
 const noOverflow=async label=>{const sizes=await page.evaluate(()=>[document.documentElement.scrollWidth,document.documentElement.clientWidth]);assert.ok(sizes[0]<=sizes[1],`${label}: no horizontal overflow (${sizes})`);};
 const size=(width,height=1000)=>page.setViewportSize({width,height});
 const panel=page.locator('#store-device-panel');
 const device=async(query,lang='')=>{await page.goto('about:blank');await page.goto(`http://127.0.0.1/pages/store-device${lang}.html${query}`);};
 const cjk=text=>(text.replace(/李琳|众妙之门|扣子/g,'').match(/[\u4e00-\u9fff]+/g)||[]);

 // Device page: signed-out visitors go to sign-in and come back to the same code.
 await size(1440);state.authenticated=false;
 await page.goto('http://127.0.0.1/pages/store-device.html?code=HKQT-7342');
 await page.waitForURL('**/auth.html?return=*');
 assert.ok(decodeURIComponent(page.url()).includes('return=/pages/store-device.html?code=HKQT-7342'),'sign-in returns to the device page: '+page.url());
 reset();
 // Step 1: check the code.
 await device('?code=hkqt7342');
 await panel.getByText('请核对：你的 AI 工具屏幕上显示的是').waitFor();
 assert.equal(await page.locator('.store-code').getAttribute('aria-label'),'HKQT-7342','code shown big');
 assert.equal(await page.locator('.store-code span').count(),8,'eight letter boxes');
 await panel.getByText('还剩 13 分钟（共 15 分钟）').waitFor();await panel.getByText('Codex',{exact:true}).waitFor();
 assert.ok(page.url().endsWith('?code=HKQT-7342'),'URL carries the normalized code');
 await shot('device-1-check-zh-1440');
 // Step 2: account choice; a member account blocks with the owner message.
 await page.getByRole('button',{name:'码一致，继续'}).click();
 await panel.getByText('把 Codex 接到哪个账户').waitFor();
 assert.equal(await page.locator('#store-device-panel').evaluate(node=>node===document.activeElement),true,'panel takes focus on step change');
 assert.equal(await page.getByRole('radio',{name:/李琳 · 个人/}).isChecked(),true,'owner account preselected');
 await panel.getByText('所有者 · 余额 4,200 credits').waitFor();await panel.getByText('成员 · Key 从企业共享 credits 扣').waitFor();
 await shot('device-2-account-zh-1440');
 await page.getByText('众妙之门 · 企业').click();
 await panel.getByText('你在这个账户是成员。请让账户所有者确认这次授权。').waitFor();
 assert.equal(await page.getByRole('button',{name:'继续',exact:true}).isDisabled(),true,'continue disabled for a member account');
 await shot('device-3-notowner-zh-1440');
 await page.getByText('李琳 · 个人').click();
 await page.getByRole('button',{name:'继续',exact:true}).click();
 // Step 3: key settings.
 await panel.getByText('这个账户已有 5 把 Key').waitFor();
 assert.equal(await panel.locator('.store-exist>div:not(.store-exist__head)').count(),3,'shows three existing keys');
 assert.equal(await panel.getByRole('link',{name:'查看全部 5 把'}).getAttribute('href'),'profile.html#api-keys');
 assert.equal(await page.getByLabel('Key 名称').inputValue(),'Codex','name defaults to the tool');
 assert.equal(await panel.locator('input[name=workflow]:disabled').count(),5,'preparing workflows are disabled');
 assert.equal(await panel.locator('.store-chip',{hasText:'筹备中'}).count(),5);
 await panel.getByText('即将支持').waitFor();
 await panel.getByText('账户本月总预算还剩 1,110 credits').waitFor();
 await panel.getByText('本次授权：新建 Key「Codex」· 李琳 · 个人').waitFor();
 await shot('device-4-key-zh-1440');
 await page.getByLabel('单次上限').fill('600');
 await page.getByRole('button',{name:'确认授权'}).click();
 await panel.getByText('单次上限不能超过月度预算。').waitFor();
 assert.equal(state.confirm,null,'invalid values are not posted');
 await page.getByLabel('单次上限').fill('100');await page.getByText('180 天').click();
 await page.getByRole('button',{name:'确认授权'}).click();
 await panel.getByText('已授权，回到 Codex 继续').waitFor();
 assert.deepEqual(state.confirm,{code:'HKQT-7342',account_id:ACCOUNT,replace_key_id:null,name:'Codex',workflows:[],monthly_budget:500,per_run_cap:100,validity_days:180},'confirm payload');
 assert.equal(writes.at(-1).headers['x-billing-account'],undefined,'device confirm needs no X-Billing-Account');
 await panel.getByText('每月 500 credits · 单次最多 100 credits').waitFor();
 assert.equal(await panel.getByRole('link',{name:'管理 API Key'}).getAttribute('href'),'profile.html#api-keys');
 await shot('device-5-done-zh-1440');
 // Expired and wrong codes.
 reset();await device('?code=EXPD-2345');
 await panel.getByText('这个码已过期（15 分钟有效），请让 AI 工具重新发起授权。').waitFor();
 assert.equal(await page.locator('.store-code.is-off').count(),1,'expired code is struck through');
 await shot('device-6-expired-zh-1440');
 await device('?code=ZZZZ-9999');
 await panel.getByText('码不正确，请核对后重输。').waitFor();
 await shot('device-7-wrongcode-zh-1440');
 await page.getByLabel('授权码').fill('hkqt-7342');await page.getByLabel('授权码').press('Enter');
 await panel.getByText('请核对：你的 AI 工具屏幕上显示的是').waitFor();
 // Cancel denies the code.
 await page.getByRole('button',{name:'取消'}).click();
 await panel.getByText('已取消授权').waitFor();
 assert.equal(state.denied,1,'cancel posts deny once');
 await shot('device-8-cancelled-zh-1440');
 // 20 keys: new key blocked, replacing one is allowed.
 reset();state.keys=Array.from({length:20},(_,index)=>makeKey('Tool '+(index+1)));
 await device('?code=HKQT-7342');await page.getByRole('button',{name:'码一致，继续'}).click();await page.getByRole('button',{name:'继续',exact:true}).click();
 await panel.getByText('这个账户已有 20 把 Key，请先吊销不用的。').waitFor();
 assert.equal(await page.getByRole('button',{name:'确认授权'}).isDisabled(),true,'confirm disabled at the limit');
 await shot('device-9-limit-zh-1440');
 await page.getByText('替换其中一把').click();
 await page.getByLabel('要替换的 Key').click();await page.locator('#k-replace-menu [role="option"]').nth(1).click();
 assert.equal(await page.getByRole('button',{name:'确认授权'}).isDisabled(),false,'replace is allowed at the limit');
 await panel.getByText(/本次授权：新建 Key「Codex」，替换「Tool 2」/).waitFor();
 await size(320,900);await noOverflow('device key step 320');await shot('device-key-zh-320');
 await page.getByRole('button',{name:'确认授权'}).click();await panel.getByText('已授权，回到 Codex 继续').waitFor();
 assert.equal(state.confirm.replace_key_id,state.keys[1].id,'replace id posted');
 await panel.getByText('替换的 Key').waitFor();await noOverflow('device done 320');
 // English.
 reset();await size(1440);await device('?code=HKQT-7342','-en');
 await panel.getByText('Check that your AI tool shows this code').waitFor();await panel.getByText('13 minutes left (15 in total)').waitFor();
 {const found=cjk(await page.locator('main').innerText());assert.deepEqual(found,[],'English device page has no Chinese: '+found.join(' '));}
 await shot('device-1-check-en-1440');
 await page.getByRole('button',{name:'Codes match, continue'}).click();await panel.getByText('Which account should Codex use').waitFor();
 await page.getByText('众妙之门 · Business').click();await panel.getByText('You are a member of this account. Ask the account owner to confirm this authorization.').waitFor();await shot('device-3-notowner-en-1440');
 await page.getByText('李琳 · Personal').click();await page.getByRole('button',{name:'Continue',exact:true}).click();
 await panel.getByText('This account has 5 keys').waitFor();assert.deepEqual(cjk(await panel.innerText()),[],'English key step has no Chinese');await shot('device-4-key-en-1440');
 await page.getByRole('button',{name:'Authorize'}).click();await panel.getByText('Authorized. Go back to Codex to continue').waitFor();
 assert.equal(await panel.getByRole('link',{name:'Manage API keys'}).getAttribute('href'),'profile-en.html#api-keys');
 assert.deepEqual(cjk(await panel.innerText()),[],'English done has no Chinese');await shot('device-5-done-en-1440');
 await device('?code=EXPD-2345','-en');await panel.getByText('This code expired (valid for 15 minutes). Ask the AI tool to start authorization again.').waitFor();await shot('device-6-expired-en-1440');
 await device('?code=QQQQ-2222','-en');await panel.getByText('The code is incorrect. Check it and enter it again.').waitFor();
 await size(390,844);reset();await device('?code=HKQT-7342');await panel.getByText('请核对').waitFor();await noOverflow('device check 390');await shot('device-1-check-zh-390');
 await size(320,800);await noOverflow('device check 320');await shot('device-1-check-zh-320');

 // Key console.
 const card=page.locator('#sage-profile-data');
 const keysPage=async(lang='')=>{await page.goto('about:blank');await page.goto(`http://127.0.0.1/pages/profile${lang}.html#api-keys`);await card.locator('.acct-console').waitFor();};
 const dialog=name=>page.locator(`dialog[data-key-dialog="${name}"]`);
 await size(1440);reset();await keysPage();
 await page.locator('#profile-title',{hasText:'API Key'}).waitFor();
 await card.getByText('每个 AI 工具一把 Key，最多 20 把。完整 Key 只在创建时显示一次。').waitFor();
 assert.equal(await card.locator('[data-key-budget]').innerText().then(text=>text.replace(/\s+/g,' ')),'890 / 2,000 credits 调整');
 assert.equal(await card.locator('.acct-key').count(),5);
 await card.getByText('ChatGPT（旧）').waitFor();await card.getByText('轮换中，23 小时后失效').waitFor();await card.getByText('7 天后到期').waitFor();await card.getByText('本月预算已用 82%').waitFor();await card.getByText('还没有调用').waitFor();
 await card.getByText('共 5 把 · 上限 20 把').waitFor();
 await card.getByText('12 月').count();
 await card.locator('.acct-detail').getByText('不读取 · 即将支持').waitFor();
 await card.locator('.acct-detail').getByText('320 credits（64%）· 另有 150 credits 预留中').waitFor();
 await card.locator('[data-key-calls] code',{hasText:'sage_run'}).waitFor();
 await card.locator('[data-key-calls]').getByText('已拦截 · Key 预算用完').waitFor();await card.locator('[data-key-calls]').getByText('已拦截 · credits 不足',{exact:true}).waitFor();
 await card.locator('.acct-detail').getByText('保存修改时会写明变化，例如“本月预算从 500 改为 800 credits”。').waitFor();
 assert.equal(await card.locator('[data-key-export]').getAttribute('href'),`/api/store/keys/${state.keys[0].id}/calls?format=csv&lang=zh`);
 assert.equal(await card.locator('[data-key-export]').getAttribute('download'),'');
 await shot('keys-1-list-zh-1440');
 const before=page.url();await card.locator('[data-key-copy]').click();
 assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),'请阅读 https://store.sagegogo.com/install/market.md ，按里面的步骤把 Sage Store 接入你自己。','prompt copied');
 await card.locator('[data-key-copy]',{hasText:'已复制'}).waitFor();assert.equal(page.url(),before,'copy never navigates');
 // Selecting another key shows its detail.
 await card.locator('.acct-key',{hasText:'Cursor'}).click();await card.locator('.acct-detail h3',{hasText:'Cursor'}).waitFor();
 assert.equal(await card.locator('.acct-key',{hasText:'Cursor'}).evaluate(node=>node===document.activeElement&&node.getAttribute('aria-current')==='true'),true,'selected key keeps focus');
 // New key: focus, Escape, return focus.
 await card.locator('[data-key-new]').click();await dialog('new').waitFor();
 assert.equal(await dialog('new').getAttribute('aria-modal'),'true');
 assert.equal(await page.evaluate(()=>document.activeElement.id),'n-name','name field focused');
 await shot('keys-2-new-zh-1440');
 await page.keyboard.press('Escape');await dialog('new').waitFor({state:'detached'});
 assert.equal(await card.locator('[data-key-new]').evaluate(node=>node===document.activeElement),true,'focus returns to 新建 Key');
 await card.locator('[data-key-new]').click();await page.getByLabel('名称').fill('同事的 Cursor');await page.getByLabel('单次上限').fill('900');
 await dialog('new').locator('[data-key-submit]').click();await dialog('new').getByText('单次上限不能超过月度预算。').waitFor();
 await page.getByLabel('单次上限').fill('100');await dialog('new').locator('[data-key-submit]').click();
 await dialog('created').waitFor();
 const created=writes.at(-1);assert.deepEqual(created.body,{name:'同事的 Cursor',workflows:[],monthly_budget:500,per_run_cap:100,validity_days:90});
 const secret=await dialog('created').locator('[data-key-secret]').innerText();assert.ok(/^sk-sage-1111-/.test(secret),'full key shown');
 await dialog('created').getByText('同事的 Cursor · 90 天后到期').waitFor();
 assert.equal(await dialog('created').locator('[data-key-done]').isDisabled(),true,'完成 disabled until saved');
 await page.keyboard.press('Escape');assert.equal(await dialog('created').isVisible(),true,'Escape cannot close before ticking');
 await dialog('created').locator('[data-key-copy-secret]').click();assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),secret,'copy copies the full key');
 await shot('keys-3-created-zh-1440');
 await dialog('created').locator('[data-key-saved]').check();await dialog('created').locator('[data-key-done]').click();
 await dialog('created').waitFor({state:'detached'});await card.locator('.acct-detail h3',{hasText:'同事的 Cursor'}).waitFor();
 assert.ok(!(await page.content()).includes(secret),'full key is gone after closing');
 await card.getByText('已新建「同事的 Cursor」。').waitFor();
 // Rotate.
 await card.locator('[data-key-rotate]').click();await dialog('rotate').waitFor();await dialog('rotate').getByText('本次轮换：同事的 Cursor ·').waitFor();
 await shot('keys-4-rotate-zh-1440');
 await dialog('rotate').locator('[data-key-submit]').click();await dialog('created').waitFor();
 assert.ok(writes.at(-1).path.endsWith('/rotate'));
 await dialog('created').locator('[data-key-saved]').check();await page.keyboard.press('Escape');await dialog('created').waitFor({state:'detached'});
 await card.locator('.acct-key',{hasText:'同事的 Cursor（旧）'}).waitFor();
 // Revoke.
 await card.locator('.acct-key',{hasText:'Claude'}).click();await card.locator('[data-key-revoke]').click();await dialog('revoke').waitFor();
 await dialog('revoke').getByText('吊销后这把 Key 立即失效。').waitFor();await shot('keys-5-revoke-zh-1440');
 await dialog('revoke').locator('[data-key-submit]').click();await card.getByText('已吊销「Claude」。').waitFor();
 assert.equal(await card.locator('.acct-key',{hasText:'Claude'}).count(),0,'revoked key leaves the list');
 // Budget edit with a change summary.
 await card.locator('.acct-key').filter({has:page.locator('b',{hasText:/^Cursor$/})}).click();await card.locator('.acct-detail h3',{hasText:/^Cursor$/}).waitFor();
 await card.locator('[data-key-edit=budget]').click();await dialog('budget').waitFor();
 assert.equal(await page.evaluate(()=>document.activeElement.id),'e-month');
 await page.getByLabel('月度预算').fill('800');await dialog('budget').locator('[data-key-submit]').click();
 await card.getByText(/已保存：本月预算从 500 改为 800 credits。/).waitFor();
 assert.deepEqual(writes.at(-1).body,{monthly_budget:800},'only the changed field is posted');
 assert.equal(await card.locator('[data-key-edit=budget]').evaluate(node=>node===document.activeElement),true,'focus returns to 编辑');
 await shot('keys-6-budget-edit-zh-1440');
 // Scope edit (name).
 await card.locator('[data-key-edit=scope]').click();await page.getByLabel('名称').fill('Cursor 2');await dialog('scope').locator('[data-key-submit]').click();
 await card.getByText('已保存：名称从「Cursor」改为「Cursor 2」。').waitFor();
 // Total budget.
 await card.locator('[data-key-total]').click();await dialog('total').waitFor();await page.getByLabel('每月上限').fill('3000');await dialog('total').locator('[data-key-submit]').click();
 await card.getByText('已保存：账户月度总预算从 2,000 credits 改为 3,000 credits。').waitFor();assert.deepEqual(writes.at(-1).body,{monthly_budget:3000});
 await card.locator('[data-key-total]').click();await page.getByLabel('每月上限').fill('');await dialog('total').locator('[data-key-submit]').click();
 await card.getByText('已保存：账户月度总预算从 3,000 credits 改为 未设置。').waitFor();await card.locator('[data-key-budget]',{hasText:'/ 未设置'}).waitFor();
 // Empty.
 reset({keys:[]});await keysPage();await card.getByText('还没有 Key').waitFor();assert.equal(await card.locator('.acct-empty [data-key-new]').count(),1);await shot('keys-7-empty-zh-1440');
 // Key budget used up.
 reset();state.keys[0].month_used='500';await keysPage();await card.locator('[data-key-alert=key]').getByText('这把 Key 本月预算已用完（500 / 500 credits），它的报价会被拦截，其他 Key 不受影响。').waitFor();
 await card.locator('.acct-key').first().getByText('本月预算已用完，报价已拦截').waitFor();await shot('keys-8-budget-zh-1440');
 // Total budget used up.
 reset({budget:1000,used:'1000'});await keysPage();await card.locator('[data-key-alert=total]').getByText(/账户本月总预算已用完（1,000 \/ 1,000 credits）/).waitFor();
 await card.locator('.acct-detail').getByText(/账户总预算已用完，报价已拦截/).waitFor();await shot('keys-9-total-zh-1440');
 // Full.
 reset();state.keys=Array.from({length:20},(_,index)=>makeKey('Tool '+(index+1)));await keysPage();
 assert.equal(await card.locator('[data-key-new]').isDisabled(),true,'新建 Key disabled at 20');
 await card.locator('[data-key-alert=full]').waitFor();assert.equal(await card.locator('.acct-key').count(),5,'shows five most recent');
 await card.getByText('共 20 把 · 已达上限，显示最近使用的 5 把').waitFor();await shot('keys-10-full-zh-1440');
 await card.getByRole('button',{name:'查看全部'}).click();assert.equal(await card.locator('.acct-key').count(),20);
 // Shared credits (future field).
 reset({kind:'business'});state.shared={key_id:state.keys[0].id,key_name:'Claude',needed:'150',balance:'60'};await keysPage();
 await card.locator('[data-key-alert=shared]').getByText(/企业共享 credits 不足：Claude 这次报价需要 150 credits，企业共享余额 60 credits。/).waitFor();
 assert.equal(await card.locator('[data-key-alert=shared] a').getAttribute('href'),'billing.html#credits');await card.locator('.acct-key').first().getByText('企业共享 credits 不足，报价已拦截').waitFor();await card.locator('[data-key-calls]').getByText('已拦截 · 企业共享 credits 不足').waitFor();await shot('keys-11-shared-zh-1440');
 // Billing admin: view and revoke only.
 reset({role:'billing_admin'});await keysPage();
 for(const selector of ['[data-key-new]','[data-key-rotate]','[data-key-edit]','[data-key-total]'])assert.equal(await card.locator(selector).count(),0,'admin has no '+selector);
 await card.locator('[data-key-calls] code',{hasText:'sage_run'}).waitFor();assert.equal(await card.getByText('保存修改时会写明变化').count(),0,'admin sees no save note');
 await card.getByText('你是这个账户的管理员：可以查看和吊销 Key；新建、修改和轮换需要账户所有者。').waitFor();
 await card.locator('[data-key-revoke]').click();await dialog('revoke').locator('[data-key-submit]').click();await card.getByText('已吊销「Claude」。').waitFor();
 await shot('keys-12-admin-zh-1440');
 // Member: no access.
 reset({role:'member'});await page.goto('about:blank');await page.goto('http://127.0.0.1/pages/profile.html#api-keys');await card.getByText('只有账户所有者和管理员可以查看 API Key。').waitFor();
 // Mobile widths.
 reset();await size(390,844);await keysPage();await noOverflow('keys 390');await shot('keys-1-list-zh-390');
 await size(320,800);await keysPage();await noOverflow('keys 320');await shot('keys-1-list-zh-320');
 await card.locator('[data-key-new]').click();await dialog('new').waitFor();await noOverflow('new dialog 320');await shot('keys-2-new-zh-320');await page.keyboard.press('Escape');
 // English.
 reset();await size(1440);await keysPage('-en');await page.locator('#profile-title',{hasText:'API keys'}).waitFor();
 await card.getByText('One key per AI tool, up to 20. The full key is shown only once, when it is created.').waitFor();await card.getByText('ChatGPT (old)').waitFor();await card.getByText('Rotating; stops working in 23 hours').waitFor();
 assert.deepEqual(cjk(await card.innerText()),[],'English console has no Chinese');
 await shot('keys-1-list-en-1440');
 await card.locator('[data-key-new]').click();await dialog('new').getByText('For AI tools without device-code support. The full key is shown only once.').waitFor();assert.deepEqual(cjk(await dialog('new').innerText()),[]);await shot('keys-2-new-en-1440');
 await page.getByLabel('Name').fill('Helper');await dialog('new').locator('[data-key-submit]').click();await dialog('created').getByText('Save your key').waitFor();assert.deepEqual(cjk(await dialog('created').innerText()),[]);await shot('keys-3-created-en-1440');
 await dialog('created').locator('[data-key-saved]').check();await dialog('created').locator('[data-key-done]').click();
 await card.locator('[data-key-copy]').click();assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),'Read https://store.sagegogo.com/install/market.md and follow its steps to connect Sage Store to yourself.');
 assert.deepEqual(errors,[],'no page errors: '+errors.join(' | '));
 await browser.close();
 for(const name of ['store-device','store-device-en']){const html=fs.readFileSync(path.join(root,'pages',name+'.html'),'utf8');assert.ok(html.includes('<meta name="robots" content="noindex,nofollow">'),name+': noindex');}
 assert.ok(!fs.readFileSync(path.join(root,'sitemap.xml'),'utf8').includes('store-device'),'device page stays out of the sitemap');
 console.log(JSON.stringify({result:'Store M4 key console and device authorization fixtures passed',screenshots:shots.length,writes:writes.length,dir:SHOTS}));
})().catch(error=>{console.error(error);process.exit(1);});
