// Read-only browser response fixtures; no account or financial write.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const base = process.env.SAGE_URL || 'http://127.0.0.1:8914';
assert.ok(['127.0.0.1','localhost'].includes(new URL(base).hostname));
const accountId = '11111111-1111-4111-8111-111111111111';
const otherAccountId = '22222222-2222-4222-8222-222222222222';
const uuid = '33333333-3333-4333-8333-333333333333';
const kinds = ['grant','reserve','settle','release','freeze','unfreeze','refund','unknown'];
const exact = '9007199254740993.000000000000000000000000000001';
const history = Array.from({length:51},(_,i)=>({id:String(i+1),kind:kinds[i%8],
  quantity:i%8===7?null:exact,batch_id:uuid,source:'purchased',order_id:uuid,
  reservation_id:uuid,seat_id:null,occurred_at:'2026-10-03T00:00:00Z'}));
const longHistory = Array.from({length:120},(_,i)=>({...history[i%51],id:String(i+1),kind:kinds[i%8],quantity:i%8===7?null:exact}));
const sleep = ms => new Promise(resolve=>setTimeout(resolve,ms));
(async()=>{
  const browser = await chromium.launch({channel:'chrome'});
  try {
    const page = await browser.newPage(); page.setDefaultTimeout(7000);
    let mode='normal', release=null, sessionAccount=accountId, reads=0; const errors=[],requests=[],checks=[];
    page.on('pageerror',err=>errors.push(err.message));
    await page.route('**/billing.js',route=>route.fulfill({contentType:'text/javascript',body:fs.readFileSync(path.join(__dirname,'../src/pages/billing.js'),'utf8')}));
    await page.route('**/billing.css',route=>route.fulfill({contentType:'text/css',body:fs.readFileSync(path.join(__dirname,'../src/pages/billing.css'),'utf8')}));
    await page.route('**/content-pages.css',route=>route.fulfill({contentType:'text/css',body:fs.readFileSync(path.join(__dirname,'../src/pages/content-pages.css'),'utf8')}));
    await page.route('**/api/**',async route=>{
      const req=route.request(),url=new URL(req.url()); requests.push([url.pathname,req.method()]);
      assert.equal(req.method(),'GET');
      const json=data=>route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
      if(url.pathname==='/api/billing/catalog')return json(JSON.parse(fs.readFileSync(path.join(__dirname,'../src/pages/billing-catalog.json'),'utf8')));
      if(url.pathname==='/api/auth/session')return json({authenticated:true,user:{id:'fixture',display_name:'Fixture'},accounts:[{id:accountId,name:'Fixture',kind:'personal',role:'owner'},{id:otherAccountId,name:'Other fixture',kind:'personal',role:'owner'}],active_account_id:sessionAccount,csrf_token:'fixture'});
      if(url.pathname==='/api/billing/credits/transactions') {
        reads++;
        const offset=Number(url.searchParams.get('offset'));
        const responseAccount=sessionAccount;
        if(mode==='delay' || (mode==='account-delay' && responseAccount===accountId))await new Promise(resolve=>{release=resolve;});
        if(mode==='failure')return route.fulfill({status:503,contentType:'application/json',body:'{"error":{"code":"UNAVAILABLE"}}'});
        const list=mode==='long'?longHistory:mode==='short'?history.slice(0,15):mode==='twenty'?history.slice(0,20):history;
        // Overlap simulates a new record shifting the offsets: page two repeats the last row of page one.
        const items=mode==='empty'||responseAccount===otherAccountId?[]:mode==='overlap'&&offset===50?history.slice(49,51):list.slice(offset,offset+50);
        const total=mode==='empty'||responseAccount===otherAccountId?0:list.length;
        return json({account_id:mode==='wrong'?otherAccountId:responseAccount,
          offset,total,next_offset:items.length===50&&offset+50<total?offset+50:null,
          items:mode==='malformed'?[{...history[0],quantity:9007199254740993}]:mode==='xss'?[{...history[0],kind:'<img src=x onerror=alert(1)>'}]:items});
      }
      if(url.pathname==='/api/billing/account')return json({account:{id:accountId,kind:'personal',role:'owner'},credits:{available:'1'},orders:[],capabilities:{}});
      if(url.pathname==='/api/billing/subscriptions')return json({items:[]});
      return route.fulfill({status:503,contentType:'application/json',body:'{"error":{"code":"UNAVAILABLE"}}'});
    });
    const entries = () => page.locator('[data-credit-entry]').evaluateAll(nodes=>nodes.map(node=>node.dataset.creditEntry));
    const loaded = () => page.locator('[data-credit-entry]').count();
    const visible = () => page.locator('[data-credit-entry]:visible').count();
    const activeEntry = () => page.evaluate(()=>document.activeElement?.closest('[data-credit-entry]')?.dataset.creditEntry || document.activeElement?.className || document.activeElement?.tagName);
    // Bounded so a click that never reaches the server fails instead of hanging.
    const requested = async () => { for(let i=0;!release&&i<500;i++)await sleep(10); assert.ok(release,'Show more requested the next page'); };
    for(const lang of ['', '-en']) {
      const more = page.locator('[data-credit-history-more]');
      const done = page.locator('.list-more__done');
      const label = lang ? 'Show more' : '显示更多', loading = lang ? 'Loading…' : '正在读取…';
      const doneText = count => lang ? `All ${count} shown` : `已显示全部 ${count} 条`;
      // Reveals every loaded row; none of these clicks may read the server.
      const revealLoaded = async () => {
        const before=reads;
        for(let i=0;i<5&&await page.locator('[data-credit-entry][hidden]').count();i++)await more.click();
        assert.equal(await page.locator('[data-credit-entry][hidden]').count(),0);
        assert.equal(reads,before,'Revealing loaded rows makes no request');
      };
      mode='normal'; sessionAccount=accountId;
      await page.goto(`${base}/pages/billing${lang}.html#credits-ledger`);
      await more.waitFor();
      assert.equal(await loaded(),50,'The first server page holds 50 rows');
      assert.equal(await visible(),20,'Only 20 rows are visible at first');
      assert.equal(await page.locator('[data-credit-entry][hidden]').count(),30);
      assert.equal(await page.locator('[data-credit-history-prev],[data-credit-history-next]').count(),0,'No previous/next paging remains');
      assert.equal((await more.innerText()).trim(),label);
      assert.equal(await page.locator('.list-more [role="status"]').count(),1);
      assert.equal(await done.count(),0);
      assert.notEqual(await activeEntry(),'1','Initial render does not move focus into the list');
      assert.ok((await page.locator('#account-live').innerText()).includes(exact));
      assert.ok((await page.locator('[data-credit-kind="grant"] a').first().getAttribute('href')).includes(`order=${uuid}#orders`));
      assert.match(await page.locator('[data-credit-kind="reserve"]').first().innerText(),lang?/not consumption/:/不代表已消耗/);
      assert.equal(await page.locator('[data-credit-kind="unknown"] a').count(),0);
      assert.equal(await page.locator('[data-credit-kind="unknown"] [data-credit-quantity]').count(),0);
      for(const width of [320,390,768,1440]) {
        await page.setViewportSize({width,height:1100});
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true,`${lang} ${width}`);
        await page.locator('main *').evaluateAll(nodes=>{const sizes=nodes.map(el=>parseFloat(getComputedStyle(el).fontSize));nodes.forEach((el,i)=>el.style.fontSize=`${sizes[i]*2}px`);});
        fs.mkdirSync(path.join(__dirname,'../tmp/credit-history'),{recursive:true});
        await page.screenshot({path:path.join(__dirname,`../tmp/credit-history/${lang||'zh'}-${width}-200.png`)});
        if(width===320)await page.locator('[data-credit-entry]').first().screenshot({path:path.join(__dirname,`../tmp/credit-history/${lang||'zh'}-320-entry-200.png`)});
        const overflow = await page.evaluate(()=>Array.from(document.querySelectorAll('body *')).filter(el=>el.getBoundingClientRect().right>innerWidth+1).slice(0,8).map(el=>({tag:el.tagName,class:el.className,text:el.textContent.slice(0,80),right:el.getBoundingClientRect().right})));
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true,`${lang} ${width} 200% text ${JSON.stringify(overflow)}`);
        await page.locator('main *').evaluateAll(nodes=>nodes.forEach(el=>el.style.removeProperty('font-size')));
      }
      // Show more first reveals rows already loaded, 20 at a time, without a request.
      let before=reads; await more.click();
      assert.equal(await visible(),40); assert.equal(reads,before,'Revealing loaded rows makes no request');
      assert.equal(await activeEntry(),'21','Focus moves to the first revealed row with a control');
      await more.click();
      assert.equal(await visible(),50); assert.equal(reads,before);
      assert.equal(await activeEntry(),'41');
      assert.equal(await more.isVisible(),true,'The button stays while the server has more');
      assert.equal(await done.count(),0);
      // Once every loaded row is visible, Show more reads and appends the next page.
      mode='delay'; release=null; await more.click(); await requested();
      assert.equal(reads,before+1);
      assert.equal(await more.isDisabled(),true,'The button is disabled while the next page loads');
      assert.equal((await more.innerText()).trim(),loading);
      release(); await page.waitForFunction(()=>document.querySelectorAll('[data-credit-entry]').length===51);
      assert.deepEqual(await entries(),history.map(item=>item.id),'The second page is appended after the first');
      assert.equal(await visible(),51);
      assert.equal(await page.locator('.list-more').isHidden(),true,'The button is hidden after the last page');
      assert.equal((await done.innerText()).trim(),doneText(51));
      assert.equal(await activeEntry(),'51','Focus moves to the first new row with a control');
      // Refresh clears what was accumulated and reloads from the first page.
      mode='normal'; await page.locator('[data-credit-history-refresh]').click();
      await more.waitFor();
      assert.equal(await loaded(),50); assert.equal(await visible(),20);
      assert.equal(await done.count(),0);
      assert.equal(await page.locator('#credit-history-title').evaluate(el=>el===document.activeElement),true);
      // An overlapping page never repeats a row that is already shown.
      await revealLoaded();
      mode='overlap'; await more.click();
      await done.waitFor();
      const ids=await entries();
      assert.equal(ids.length,51); assert.equal(new Set(ids).size,51,'No duplicate rows across pages');
      assert.equal((await done.innerText()).trim(),doneText(51));
      // A failed or invalid next page keeps the shown rows and offers another try.
      for(const failure of ['failure','wrong','malformed']) {
        mode='normal'; await page.locator('[data-credit-history-refresh]').click(); await more.waitFor();
        await revealLoaded();
        mode=failure; await more.click();
        await page.waitForFunction(text=>document.querySelector('.list-more [role="status"]')?.textContent===text,lang?'Could not load more. Try again.':'没能读取更多，请重试。');
        assert.equal(await loaded(),50,`${failure} keeps loaded rows`);
        assert.equal(await visible(),50,`${failure} keeps every revealed row visible`);
        assert.equal(await page.locator('#account-live img').count(),0);
        assert.equal(await more.isDisabled(),false);
        assert.equal((await more.innerText()).trim(),label);
        assert.equal(await more.evaluate(el=>el===document.activeElement),true,'Focus stays on the button after a failed read');
      }
      mode='normal'; await more.click();
      await page.waitForFunction(()=>document.querySelectorAll('[data-credit-entry]').length===51);
      assert.equal(await page.locator('.list-more [role="status"]').textContent(),'','A successful retry clears the failure message');
      // Three server pages, revealed 20 rows at a time.
      mode='long'; await page.locator('[data-credit-history-refresh]').click(); await more.waitFor();
      before=reads;
      await more.click(); await more.click();
      assert.equal(await visible(),50); assert.equal(reads,before);
      await more.click(); await page.waitForFunction(()=>document.querySelectorAll('[data-credit-entry]').length===100);
      assert.equal(reads,before+1);
      assert.equal(await visible(),70,'After an append, 20 more rows than before are visible');
      assert.equal(await more.isDisabled(),false); assert.equal((await more.innerText()).trim(),label);
      assert.equal(await activeEntry(),'51');
      await more.click(); assert.equal(await visible(),90); assert.equal(await activeEntry(),'71');
      await more.click(); assert.equal(await visible(),100); assert.equal(await activeEntry(),'91');
      assert.equal(reads,before+1);
      await more.click(); await done.waitFor();
      assert.equal(reads,before+2);
      assert.equal(await loaded(),longHistory.length); assert.equal(await visible(),longHistory.length);
      assert.equal((await done.innerText()).trim(),doneText(longHistory.length));
      assert.equal(await activeEntry(),'101');
      // 20 rows or fewer: no button and no completion text.
      for(const [short,count] of [['short',15],['twenty',20]]) {
        mode=short; await page.locator('[data-credit-history-refresh]').click();
        await page.waitForFunction(count=>document.querySelectorAll('[data-credit-entry]').length===count,count);
        assert.equal(await visible(),count);
        assert.equal(await page.locator('.list-more').isHidden(),true,`${short}: nothing more to show`);
        assert.equal(await done.count(),0,`${short}: "All N shown" appears only above 20 rows`);
      }
      // A show-more response that arrives after a refresh is dropped.
      mode='normal'; await page.locator('[data-credit-history-refresh]').click(); await more.waitFor();
      await revealLoaded();
      mode='delay'; release=null; await more.click(); await requested();
      const stale=release; mode='normal'; await page.locator('[data-credit-history-refresh]').click();
      await page.waitForFunction(()=>document.querySelectorAll('[data-credit-entry]').length===50&&document.querySelector('[data-credit-history-more]')&&!document.querySelector('[data-credit-history-more]').disabled);
      stale(); await page.waitForTimeout(100);
      assert.equal(await loaded(),50,'A stale show-more response cannot append after refresh');
      assert.equal(await visible(),20);
      // A show-more response that arrives after the account changed is dropped.
      await revealLoaded();
      mode='account-delay'; release=null; await more.click(); await requested();
      sessionAccount=otherAccountId;
      await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true})));
      await page.waitForFunction(()=>document.querySelector('#account-live')?.textContent.includes(document.documentElement.lang==='en'?'No Credits movements':'暂无额度流水'));
      release(); await page.waitForTimeout(100);
      assert.equal(await loaded(),0,'A stale show-more response cannot append after an account change');
      mode='normal'; sessionAccount=accountId;
      await page.reload(); await more.waitFor();
      for(mode of ['failure','wrong','malformed','xss']) {
        await page.reload(); await page.locator('[data-credit-history-retry]').waitFor();
        assert.equal(await loaded(),0);
        assert.equal(await page.locator('#account-live img').count(),0);
        assert.equal(await more.count(),0);
      }
      mode='normal'; await page.locator('[data-credit-history-retry]').click();
      await more.waitFor();
      mode='delay'; release=null; await page.locator('[data-credit-history-refresh]').click();
      await page.waitForFunction(()=>document.querySelector('#account-live')?.textContent.includes(document.documentElement.lang==='en'?'Loading Credits':'正在读取额度'));
      await requested();
      await page.locator('.account-menu a[href="#invoices"]').click();
      release(); await page.waitForTimeout(100);
      assert.equal(await loaded(),0);
      mode='empty'; await page.locator('.account-menu a[href="#credits-ledger"]').click();
      await page.waitForFunction(()=>document.querySelector('#account-live')?.textContent.includes(document.documentElement.lang==='en'?'No Credits movements':'暂无额度流水'));
      assert.equal(await more.isVisible(),false); assert.equal(await done.count(),0);
      mode='normal'; await page.locator('[data-credit-history-refresh]').click();
      await more.waitFor();
      mode='account-delay'; release=null; await page.locator('[data-credit-history-refresh]').click();
      await requested();
      sessionAccount=otherAccountId;
      await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true})));
      await page.waitForFunction(()=>document.querySelector('#account-live')?.textContent.includes(document.documentElement.lang==='en'?'No Credits movements':'暂无额度流水'));
      assert.equal(await page.locator('#billing-account-select').inputValue(),otherAccountId);
      release(); await page.waitForTimeout(100);
      assert.equal(await loaded(),0);
      checks.push(`${lang||'zh'}: precise quantity, action semantics, 20 visible rows, reveal without request, request only when all loaded rows are visible, append, loading, no duplicates, done text only above 20, focus, failure keeps rows, stale refresh/account responses, retry, empty, 4 viewports and 200% text`);
    }
    assert.deepEqual(errors,[]); assert.ok(requests.length>0); assert.ok(requests.every(([,method])=>method==='GET'));
    console.log(JSON.stringify({checks,requests:requests.length,writes:0,pageErrors:errors.length}));
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
