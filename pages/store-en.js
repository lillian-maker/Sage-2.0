(() => {
 'use strict';
 const en=document.documentElement.lang==='en';
 const t=(zh,english)=>en?english:zh;
 const page=name=>`${name}${en?'-en':''}.html`;

 // Catalog: search, filters, live count and the one-line prompt.
 const grid=document.getElementById('store-grid');
 if(grid){
  const cards=[...grid.querySelectorAll('.store-card')];
  const search=document.getElementById('store-search-input');
  const filters=['scene','pricing','status'].map(key=>document.getElementById('store-filter-'+key));
  const count=document.getElementById('store-count'),empty=document.getElementById('store-empty');
  function apply(){
   const query=search.value.trim().toLowerCase();
   let shown=0,listed=0;
   for(const card of cards){
    const matches=(!query||card.textContent.toLowerCase().includes(query))
     &&(!filters[0].value||card.dataset.scene===filters[0].value)
     &&(!filters[1].value||card.dataset.pricing===filters[1].value)
     &&(!filters[2].value||card.dataset.status===filters[2].value);
    card.hidden=!matches;
    if(matches){shown++;if(card.dataset.status==='listed')listed++;}
   }
   count.textContent=t(`共 ${shown} 条 · ${listed} 条已上架`,`${shown} workflows · ${listed} listed`);
   empty.hidden=shown>0;
  }
  search.addEventListener('input',apply);
  filters.forEach(select=>select.addEventListener('change',apply));
  apply();
 }
 const copyButton=document.getElementById('store-copy-prompt');
 if(copyButton){
  const prompt=t('请阅读 https://store.sagegogo.com/install/market.md , 按里面的步骤把 Sage Store 接入You自己.','Read https://store.sagegogo.com/install/market.md and follow its steps to connect Sage Store to yourself.');
  const label=copyButton.innerHTML;let restore=null;
  copyButton.addEventListener('click',async()=>{
   let copied=false;
   try{await navigator.clipboard.writeText(prompt);copied=true;}
   catch(_){
    const area=document.createElement('textarea');area.value=prompt;area.style.position='fixed';area.style.opacity='0';
    document.body.append(area);area.select();
    try{copied=document.execCommand('copy');}catch(__){}
    area.remove();
   }
   if(!copied)return;
   clearTimeout(restore);
   copyButton.textContent=t('已复制','Copied');
   restore=setTimeout(()=>{copyButton.innerHTML=label;},2000);
  });
 }

 // Preparing detail pages: demand signup against the store API.
 const box=document.querySelector('[data-store-signup]');
 if(box){
  const slug=box.dataset.storeSignup;
  const checkbox=box.querySelector('[data-store-notify]');
  const button=box.querySelector('[data-store-signup-button]');
  const updatesOff=box.querySelector('[data-store-updates-off]');
  const status=box.querySelector('[data-store-status]');
  const banner=document.querySelector('.store-status');
  const checkIcon='<img src="icons/check2.svg" alt="">';
  const login=()=>{location.href=page('auth')+'?return='+encodeURIComponent(location.pathname+location.search+location.hash);};
  function note(text,tone){status.textContent=text;status.dataset.tone=tone||'';}
  function renderDone(notify){
   if(banner)banner.innerHTML=notify
    ?`${checkIcon}<span><b>${t('已记录You的需求.','Your request has been recorded. ')}</b>${t('这个工作流正在准备, 上架时会发短信到You绑定的手机号, 没绑手机号的发到Sign upEmail.','This workflow is in preparation. When it is listed, we will text your bound phone, or email your sign-up address if no phone is bound.')}</span>`
    :`${checkIcon}<span><b>${t('已记录You的需求.','Your request has been recorded. ')}</b>${t('这个工作流正在准备.','This workflow is in preparation.')}</span>`;
   box.innerHTML=`<span class="button secondary is-done" aria-disabled="true">${checkIcon}${t('已登记需求','Interest registered')}</span>`+(notify?`<p class="store-buy__hint">${t('上架时通知You.','We will let you know when it is listed.')}</p>`:'');
  }
  fetch('/api/store/workflows',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(10000)})
   .then(async response=>{if(!response.ok)throw Error('STORE_UNAVAILABLE');return response.json();})
   .then(data=>{
    const item=Array.isArray(data.items)?data.items.find(entry=>entry.slug===slug):null;
    const runBox=document.querySelector('[data-store-run]');
    if(item&&item.runnable&&runBox){
     box.hidden=true;document.querySelector('[data-store-prep]')?.setAttribute('hidden','');
     const chip=document.querySelector('.store-title .store-chip');if(chip){chip.className='store-chip is-ok';chip.textContent=t('已上架','Listed');}
     const trial=item.trial_available!==false;
     if(banner)banner.innerHTML='<img src="icons/info-circle.svg" alt=""><span>'+(trial?t('可免费试用一次（5 张图）, 之后每次按报价计费；交付合格才扣 credits, 结论有误可在 3 天内申诉.','Try it free once (5 images); after that each run is quoted first. Credits are charged only for qualified results, and you can appeal within 3 days.'):t('每次运行前先报价；交付合格才扣 credits, 结论有误可在 3 天内申诉.','Every run is quoted first. Credits are charged only for qualified results, and you can appeal within 3 days.'))+'</span>';
     const trialRow=runBox.querySelector('[data-store-trial]');if(trialRow)trialRow.hidden=!trial;
     const go=runBox.querySelector('[data-store-run-link]');if(go)go.textContent=data.authenticated?t('开始审核','Start a review'):t('Log in后试用','Sign in to try');
     runBox.hidden=false;return;
    }
    if(!item||item.status!=='preparing'){box.hidden=true;return;}
    if(item.signup){renderDone(Boolean(item.signup.notify));return;}
    const loginHint=box.querySelector('[data-store-login-hint]');if(data.authenticated&&loginHint)loginHint.hidden=true;
    if(data.authenticated&&data.product_updates===false&&updatesOff)updatesOff.hidden=false;
   })
   .catch(()=>{note(t('暂时无法确认登记状态, 仍可登记需求.','Signup status is unavailable; you can still register interest.'));});
  let busy=false;
  button.addEventListener('click',async()=>{
   if(busy)return;busy=true;note('');
   try{
    const sessionResponse=await fetch('/api/auth/session',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(10000)});
    if(!sessionResponse.ok)throw Error('SESSION_UNAVAILABLE');
    const session=await sessionResponse.json();
    if(!session.authenticated){login();return;}
    if(!session.csrf_token)throw Error('CSRF_UNAVAILABLE');
    const response=await fetch('/api/store/signups',{method:'POST',credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json','Content-Type':'application/json','X-CSRFToken':session.csrf_token},body:JSON.stringify({workflow:slug,notify:checkbox.checked}),signal:AbortSignal.timeout(10000)});
    const result=await response.json().catch(()=>null);
    if(response.status===401){login();return;}
    if(response.ok&&result){renderDone(Boolean(result.notify));return;}
    const code=result&&result.error&&result.error.code;
    if(response.status===429||code==='RATE_LIMITED')note(t('请求较频繁, 请稍后重试.','Too many requests. Please try again later.'),'error');
    else if(response.status===409||code==='WORKFLOW_NOT_PREPARING')note(t('这个工作流已开放, 无需登记需求.','This workflow is already listed; no signup is needed.'),'error');
    else note(t('登记未完成, 请稍后重试.','The signup was not completed. Please try again.'),'error');
   }catch(_){note(t('网络异常, 登记未完成, 请稍后重试.','A network error interrupted the signup. Please try again.'),'error');}
   finally{busy=false;}
  });
 }
})();
