(() => {
 'use strict';
 const root=document.getElementById('store-run');if(!root)return;
 const en=document.documentElement.lang==='en',t=(zh,english)=>en?english:zh;
 const page=name=>name+(en?'-en':'')+'.html';
 const el=(tag,className,text)=>{const node=document.createElement(tag);if(className)node.className=className;if(text!==undefined)node.textContent=text;return node;};
 const fmt=value=>Number(value||0).toLocaleString(en?'en-US':'zh-CN',{maximumFractionDigits:2});
 const cr=value=>`${fmt(value)} ${Number(value)===0||Number(value)===1?'credit':'credits'}`;
 const when=value=>value?new Date(value).toLocaleString(en?'en-US':'zh-CN',{month:en?'short':'long',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}):'';
 const SLUG=root.dataset.workflow||'content-review';
 const CATEGORIES=[['吸奶器','Breast pumps'],['婴幼儿','Baby products'],['家纺','Home textiles'],['家居','Home goods'],['喂养','Feeding'],['服纺','Apparel'],['护肤','Skincare'],['孕产','Maternity'],['快消','FMCG']];
 const ITEMS=[['结论判错','Wrong result'],['漏掉Problem','Missed issue'],['依据引用错误','Wrong rule cited'],['报告无法打开','Report won’t open'],['其他','Other']];
 const MAX_FILES=20,MAX_BYTES=20*1024*1024,APPEAL_FILES=5,APPEAL_BYTES=5*1024*1024,TYPES=new Set(['image/png','image/jpeg','image/webp']);
 const PROMPT=t('请阅读 https://store.sagegogo.com/install/market.md , 按里面的步骤把 Sage Store 接入You自己.','Read https://store.sagegogo.com/install/market.md and follow its steps to connect Sage Store to yourself.');
 const messages={
  RATE_LIMITED:t('操作太频繁, 请稍后再试.','Too many requests. Try again later.'),
  DAILY_LIMIT_REACHED:t('今天的审核量已满, 请明天再试.','Today’s review capacity is full. Try again tomorrow.'),
  WORKFLOW_NOT_READY:t('这个工作流正在准备, 暂不能运行.','This workflow is in preparation and can’t run yet.'),
  QUOTE_EXPIRED:t('报价已过期（30 分钟有效）, 请重新获取报价.','The quote expired (valid for 30 minutes). Get a new quote.'),
  QUOTE_NOT_FOUND:t('没有找到这笔报价.如果You有多个Account, 请先切换到获取报价的Account.','We couldn’t find this quote. If you have several accounts, switch to the one that got the quote.'),
  TRIAL_USED:t('首次免费试用已用过, 请重新获取报价.','The free trial has been used. Get a new quote.'),
  ACCOUNT_CHANGED:t('当前Account已改变, 请刷新确认后重新操作.','Your current account changed. Refresh and try again.'),
  FORBIDDEN:t('无权访问此Account.','You cannot access this account.'),
  RUN_NOT_FOUND:t('没有找到这次运行.如果You有多个Account, 请先切换到发起运行的Account.','We couldn’t find this run. If you have several accounts, switch to the one that started it.'),
  RUN_FINISHED:t('这次运行已结束, 不能取消.','This run has finished and can’t be cancelled.'),
  RUN_NOT_RETRYABLE:t('只有自己发起的失败运行可以重试.','Only failed runs you started yourself can be retried.'),
  APPEAL_EXISTS:t('这次运行已提交过申诉, 可以补充材料.','An appeal was already filed for this run. You can add materials to it.'),
  APPEAL_WINDOW_CLOSED:t('已过 3 天申诉期, 或已确认验收, 不能申诉.','The 3-day appeal window has closed or the delivery was accepted.'),
  APPEAL_OPEN:t('申诉处理中, 判定后再验收.','The appeal is under review. Accept after it is decided.'),
  APPEAL_DECIDED:t('申诉已有结论, 不能再补充.','The appeal has been decided; no more materials can be added.'),
  APPEAL_NOT_FOUND:t('这次运行还没有申诉.','This run has no appeal yet.'),
  CONFIG_INCOMPLETE:t('暂时无法处理, 请稍后重试.','We can’t process this right now. Try again later.')
 };
 const failed=error=>messages[error.message]||(!en&&error.data?.message)||t('操作未完成, 请重试.','That did not go through. Try again.');
 const panelHost=document.getElementById('store-run-main'),asideHost=document.getElementById('store-run-aside'),stepsHost=document.getElementById('store-run-steps');
 const chip=document.getElementById('store-run-chip'),crumb=document.getElementById('store-run-crumb');
 let session=null,info=null,uploads=[],category='',quote=null,run=null,view='',timer=null,tick=null,busy=false,uploadView=null,endedNote=null,wantAppeal=false;

 const login=()=>location.replace(page('auth')+'?return='+encodeURIComponent(location.pathname+location.search));
 async function api(path,{method='GET',body,form}={}){
  const options={method,credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(form?120000:15000)};
  if(session?.active_account_id)options.headers['X-Billing-Account']=session.active_account_id;
  if(method!=='GET'){options.headers['X-CSRFToken']=session.csrf_token;if(form)options.body=form;else{options.headers['Content-Type']='application/json';options.body=JSON.stringify(body||{});}}
  const response=await fetch(path,options),result=await response.json().catch(()=>null);
  if(response.status===401){login();throw Error('AUTH_REQUIRED');}
  if(!response.ok){const error=Error(result?.error?.code||'REQUEST_FAILED');error.data=result?.error||{};throw error;}
  if(!result||typeof result!=='object')throw Error('INVALID_RESPONSE');
  return result;
 }
 function setParams(values){
  const url=new URL(location.href);url.search='';for(const [key,value] of Object.entries(values))if(value)url.searchParams.set(key,value);
  if(url.href!==location.href){history.replaceState(history.state,'',url);document.dispatchEvent(new Event('sage:location-updated'));}
 }
 function stop(){clearTimeout(timer);clearInterval(tick);timer=tick=null;}
 const catName=value=>{const hit=CATEGORIES.find(([zh])=>zh===value);return hit?t(hit[0],hit[1]):value;};
 const roleName=role=>role==='owner'?t('所有者','Owner'):role==='billing_admin'?t('管理员','Administrator'):t('成员','Member');
 const manager=()=>info&&(info.role==='owner'||info.role==='billing_admin');
 const textOf=value=>value&&typeof value==='object'?String((en?value.en||value.zh:value.zh||value.en)||''):String(value||'');
 const imagesText=count=>t(`${count} 张图`,`${count} ${count===1?'image':'images'}`);

 function status(text,tone='',role='status'){const box=el('div','store-status'+(tone?' '+tone:''));box.setAttribute('role',role);const icon=el('img','ui-icon');icon.src='icons/info-circle.svg';icon.alt='';icon.width=16;icon.height=16;const span=el('span');span.append(...(Array.isArray(text)?text:[text]));box.append(icon,span);return box;}
 function button(label,className,action){const node=el('button','button '+className,label);node.type='button';if(action)node.addEventListener('click',()=>action(node));return node;}
 function link(label,href,className='button secondary'){const node=el('a',className,label);node.href=href;return node;}
 function grow(text=''){const node=el('span','grow');node.append(text);return node;}
 function balanceLink(label){const node=el('a','store-balance-link',label);node.href=page('billing')+'#credits';const icon=el('img');icon.src='icons/chevron-right.svg';icon.alt='';node.append(icon);return node;}
 function checkItem(text,todo=false){const li=el('li',todo?'is-todo':'');if(todo)li.append(el('i'));else{const icon=el('img');icon.src='icons/check2.svg';icon.alt='';li.append(icon);}li.append(text);return li;}
 function setSteps(current){
  const labels=[t('上传资料','Upload'),t('确认报价','Confirm quote'),t('逐张审核','Review'),t('交付与验收','Delivery')];
  stepsHost.replaceChildren(...labels.map((label,index)=>{const done=index+1<current,step=el('div',done?'is-done':index+1===current?'is-cur':''),mark=el('i','',done?'✓':String(index+1));mark.setAttribute('aria-hidden','true');step.append(mark,label);if(index+1===current)step.setAttribute('aria-current','step');return step;}));
 }
 function setChip(on){chip.hidden=!on;}
 function panel({title,lead,tools=[],body=[],foot=[]}){
  const box=el('section','store-panel'),head=el('div','store-panel__head'),text=el('div'),heading=el('h2','',title);heading.tabIndex=-1;text.append(heading);
  if(lead){const p=el('p');p.append(lead);text.append(p);}head.append(text);
  if(tools.length){const bar=el('div','store-panel__tools');bar.append(...tools);head.append(bar);}
  const content=el('div','store-panel__body');content.append(...body);box.append(head,content);
  if(foot.length){const bottom=el('div','store-panel__foot');bottom.append(...foot);box.append(bottom);}
  return box;
 }
 function show(node,focus){panelHost.replaceChildren(node);if(focus)node.querySelector('h2')?.focus();}
 function trialLine(){
  if(info.beta)return t('内测期间不收费','Free during the beta');
  if(info.trial_available)return t(`首次免费试用 ${info.trial_units} 张, 本次可用`,`First free trial of ${info.trial_units} images available now`);
  return t(`首次免费试用已用完, 本次按 ${info.unit_price} credits / 图计费${info.price_placeholder?'（占位价）':''}`,`Free trial used; this run is ${info.unit_price} credits / image${info.price_placeholder?' (placeholder price)':''}`);
 }
 function balanceAside(){
  if(!info){asideHost.replaceChildren();return;}
  const fund=info.funding,business=info.account.kind==='business',box=el('div','store-panel'),body=el('div','store-panel__body');
  const count=el('div','store-count');count.append(el('b','',fmt(fund.available)),el('span','','credits'));
  body.append(el('h3','store-aside__title',business?t(`本次可用 · ${info.account.name} · 企业`,`Available now · ${info.account.name} · Business`):t('余额','Balance')),count);
  if(business){
   if(fund.seat!==null)body.append(el('p','store-small',t(`本人席位 ${fmt(fund.seat)} · 企业共享 ${fmt(fund.shared)}`,`Your seat ${fmt(fund.seat)} · Shared ${fmt(fund.shared)}`)));
   if(manager())body.append(balanceLink(t('去加购','Add credits')));else body.append(el('p','store-small',t('充值和加购由Business admin员操作','Business administrators handle top-ups and add-ons')));
  }else body.append(balanceLink(t('查看余额与充值','View balance and top up')));
  const checks=el('ul','store-checks');checks.append(checkItem(trialLine()));
  if(business&&fund.scope==='business_member')checks.append(checkItem(t('先扣本人席位 credits, 用完再扣企业共享 credits','Your seat credits are used first, then shared business credits')));
  if(business&&fund.scope==='business_shared')checks.append(checkItem(t('从企业共享 credits 扣','Charged to shared business credits')));
  if(fund.cap)checks.append(checkItem(t(`管理员给You设的企业共享上限: 本周期已用 ${fmt(fund.cap.used)} / ${fmt(fund.cap.limit)} credits`,`Shared-credit limit set by an administrator: ${fmt(fund.cap.used)} / ${fmt(fund.cap.limit)} credits used this period`)));
  checks.append(checkItem(t('交付合格才扣 credits；失败不扣, 中途取消只按已审完的合格张数计费','Credits are charged only for qualified results; failures are free, and a cancelled run is charged only for qualified images already reviewed')),checkItem(t('交付后 3 天内可申诉','Appeal within 3 days of delivery')));
  body.append(checks);box.append(body);asideHost.replaceChildren(box);
 }
 async function refreshInfo(){try{info=await api('/api/store/funding?workflow='+encodeURIComponent(SLUG));}catch(_){}}

 // Step 1: upload images and choose a category.
 function addFiles(list,store,limit,maxBytes,purpose,redraw){
  let dropped=0;
  for(const file of list){
   if(store.length>=limit){dropped++;continue;}
   const entry={name:file.name,size:file.size,url:null,state:'uploading',error:'',id:null};
   if(!TYPES.has(file.type)){entry.state='error';entry.error=t('格式不支持','Unsupported format');}
   else if(file.size>maxBytes){entry.state='error';entry.error=t(`超过 ${maxBytes/1048576} MB`,`Over ${maxBytes/1048576} MB`);}
   else if(!file.size){entry.state='error';entry.error=t('文件是空的','Empty file');}
   else entry.url=URL.createObjectURL(file);
   store.push(entry);
   if(entry.state==='uploading')send(entry,file,purpose,redraw);
  }
  redraw(dropped);
 }
 async function send(entry,file,purpose,redraw){
  const form=new FormData();form.append('purpose',purpose);form.append('file',file,file.name);
  try{const data=await api('/api/store/files',{method:'POST',form});entry.id=data.file.id;entry.state='ok';}
  catch(error){if(error.message==='AUTH_REQUIRED')return;entry.state='error';entry.error=error.message==='RATE_LIMITED'?t('上传太频繁','Too many uploads'):error.message==='INPUT_INVALID'?t('文件不可用','File not accepted'):t('上传失败','Upload failed');}
  redraw();
 }
 function fileInput(id,multiple=true){const input=el('input','store-file');input.type='file';input.id=id;input.multiple=multiple;input.accept='image/png,image/jpeg,image/webp';return input;}
 function uploadSummary(){const ok=uploads.filter(entry=>entry.state==='ok'),size=ok.reduce((sum,entry)=>sum+entry.size,0)/1048576;return ok.length?t(`已选 ${ok.length} 张, 共 ${size.toFixed(1)} MB`,`${ok.length} selected, ${size.toFixed(1)} MB in total`):t('最多 20 张','Up to 20 images');}
 function drawThumbs(dropped=0){
  if(!uploadView||!uploadView.thumbs.isConnected)return;
  uploadView.summary.textContent=uploadSummary();
  uploadView.thumbs.replaceChildren(...uploads.map(entry=>{
   const figure=el('figure',entry.state==='error'?'is-err':''),pic=el('div','store-pic');
   if(entry.url){const img=el('img');img.src=entry.url;img.alt='';pic.append(img);}else pic.append(el('span','store-pic__name',(entry.name.split('.').pop()||'').toUpperCase()));
   const remove=el('button','store-pic__remove','×');remove.type='button';remove.setAttribute('aria-label',t(`移除 ${entry.name}`,`Remove ${entry.name}`));
   remove.addEventListener('click',()=>{uploads.splice(uploads.indexOf(entry),1);if(entry.url)URL.revokeObjectURL(entry.url);drawThumbs();uploadView.input.focus();});
   pic.append(remove);const caption=el('figcaption'),name=el('span','',entry.name);name.title=entry.name;
   caption.append(name,entry.state==='error'?el('b','',entry.error):el('span','',entry.state==='uploading'?t('上传中…','Uploading…'):t('符合格式','Format OK')));
   figure.append(pic,caption);return figure;
  }));
  if(dropped)uploadView.note.replaceChildren(status(t(`最多 20 张, 多出的 ${dropped} 张没有加入.`,`Up to 20 images; ${dropped} more were not added.`),'is-warn'));
 }
 function radio(name,value,label,checked,disabled=false,tag=''){
  const option=el('label','store-opt'),input=el('input');input.type='radio';input.name=name;input.value=value;input.checked=checked;input.disabled=disabled;
  const mark=el('i');mark.setAttribute('aria-hidden','true');option.append(input,mark,label);if(tag)option.append(' ',el('span','store-chip',tag));if(disabled)option.setAttribute('aria-disabled','true');return [option,input];
 }
 function renderUpload(message='',focus=false){
  stop();view='upload';setParams({});setSteps(1);crumb.textContent=t('网页Operation','Run on the web');setChip(info.trial_available&&!info.beta);balanceAside();
  if(!info.runnable){show(panel({title:t('暂不能Operation','Not available yet'),body:[status(t('这个工作流正在准备, 暂不能试用或报价.可以回到详情页登记需求.','This workflow is in preparation, so it can’t be tried or quoted yet. Register interest on the detail page.'),'is-warn')],foot:[grow(),link(t('返回详情','Back to details'),page('store-content-review'))]}),focus);return;}
  const form=el('form');form.noValidate=true;
  const input=fileInput('run-files'),drop=el('label','store-drop');drop.htmlFor='run-files';
  const icon=el('img');icon.src='icons/file-earmark-text.svg';icon.alt='';icon.width=22;icon.height=22;const summary=el('span','',uploadSummary());
  drop.append(icon,el('b','',t('拖入图片, 或点击选择文件','Drop images here, or click to choose files')),summary);
  const redraw=dropped=>drawThumbs(dropped);
  for(const type of ['dragenter','dragover'])drop.addEventListener(type,event=>{event.preventDefault();drop.classList.add('is-over');});
  for(const type of ['dragleave','drop'])drop.addEventListener(type,()=>drop.classList.remove('is-over'));
  drop.addEventListener('drop',event=>{event.preventDefault();addFiles([...event.dataTransfer.files],uploads,MAX_FILES,MAX_BYTES,'input',redraw);});
  input.addEventListener('change',()=>{addFiles([...input.files],uploads,MAX_FILES,MAX_BYTES,'input',redraw);input.value='';});
  const thumbs=el('div','store-thumbs'),note=el('div');
  const cats=el('fieldset','store-field'),legend=el('legend','',t('品类 ','Category '));legend.append(el('small','',t('（Required）','(required)')));cats.append(legend);
  const catOptions=el('div','store-opts');for(const [zh,english] of CATEGORIES){const [option,box]=radio('category',zh,en?english:zh,category===zh);box.addEventListener('change',()=>{category=zh;});catOptions.append(option);}cats.append(catOptions);
  const standard=el('fieldset','store-field');standard.append(el('legend','',t('审核规范','Review standard')));const standardOptions=el('div','store-opts');
  standardOptions.append(radio('standard','platform',t('平台通用规范','Platform general standard'),true)[0],radio('standard','own',t('上传自己的规范','Upload your own standard'),false,true,t('暂不支持','Not supported yet'))[0],radio('standard','knowledge',t('从Business knowledge选择','Choose from company knowledge'),false,true,t('即将支持','Coming soon'))[0]);
  standard.append(standardOptions);
  if(message)note.append(status(message,'is-bad','alert'));
  const submit=el('button','button primary',t('获取报价','Get a quote'));submit.type='submit';
  form.append(panel({title:t('上传要审核的图片','Upload the images to review'),lead:t('最多 20 张；png, jpg, webp, 单张小于 20 MB','Up to 20 images; png, jpg or webp, each under 20 MB'),body:[input,drop,thumbs,note,cats,standard],foot:[grow(t('获取报价不扣 credits；报价 30 分钟内有效','Getting a quote is free; quotes are valid for 30 minutes')),link(t('返回详情','Back to details'),page('store-content-review')),submit]}));
  uploadView={input,summary,thumbs,note};show(form,focus);drawThumbs();
  form.addEventListener('submit',async event=>{
   event.preventDefault();if(busy)return;
   const say=text=>{note.replaceChildren(status(text,'is-bad','alert'));};
   if(uploads.some(entry=>entry.state==='uploading'))return say(t('图片还在上传, 请稍候.','Images are still uploading. Please wait.'));
   const ids=uploads.filter(entry=>entry.state==='ok').map(entry=>entry.id);
   if(!ids.length){say(t('请先上传图片.','Upload images first.'));input.focus();return;}
   if(!category){say(t('请选择品类.','Choose a category.'));catOptions.querySelector('input')?.focus();return;}
   busy=true;submit.disabled=true;
   try{quote=(await api('/api/store/quotes',{method:'POST',body:{workflow:SLUG,category,file_ids:ids,lang:en?'en':'zh'}})).quote;renderQuote(true);}
   catch(error){if(error.message!=='AUTH_REQUIRED')say(failed(error));}
   finally{busy=false;submit.disabled=false;}
  });
 }

 // Step 2: confirm the quote.
 const minutesLeft=()=>Math.max(0,Math.ceil((Date.parse(quote.expires_at)-Date.now())/60000));
 function blockedText(){
  const fund=quote.funding,need=fmt(quote.max_credits);
  if(quote.blocked==='MEMBER_SHARED_CAP_REACHED')return [el('b','',t(`You本周期的企业共享额度已用完（${fmt(fund.cap?.used)} / ${fmt(fund.cap?.limit)} credits）.`,`You have used your shared-credit limit for this period (${fmt(fund.cap?.used)} / ${fmt(fund.cap?.limit)} credits). `)),t(`本人席位剩余 ${fmt(fund.seat)} credits.请联系Business admin员调高You的上限.`,`Your seat has ${fmt(fund.seat)} credits left. Ask a business administrator to raise your limit.`)];
  if(info.account.kind==='business'){
   const head=el('b','',t(`企业共享 credits 不足, 本次需要 ${need} credits.`,`Not enough shared business credits: this run needs ${need} credits. `));
   const left=fund.seat!==null?t(`本人席位剩余 ${fmt(fund.seat)} credits, 企业共享剩余 ${fmt(fund.shared)} credits.`,`Your seat has ${fmt(fund.seat)} credits and shared business credits have ${fmt(fund.shared)} left. `):'';
   return [head,left+(manager()?t('加购后回到这一页Continue, 报价 30 分钟内有效.','Add credits, then come back to this page; the quote is valid for 30 minutes.'):t('请联系Business admin员加购, 加购后回到这一页Continue.','Ask a business administrator to add credits, then come back to this page.'))];
  }
  return [el('b','',t(`credits 不足, 需要 ${need} credits, 当前余额 ${fmt(fund.available)} credits.`,`Not enough credits: this run needs ${need} credits and your balance is ${fmt(fund.available)} credits. `)),t('充值后回到这一页Continue, 报价 30 分钟内有效.','Top up, then come back to this page; the quote is valid for 30 minutes.')];
 }
 function renderQuote(focus=false,message=''){
  stop();view='quote';setParams({quote:quote.quote_id});setSteps(2);crumb.textContent=t('网页Operation','Run on the web');setChip(quote.trial_units>0&&!quote.beta);balanceAside();
  const fund=quote.funding,business=info.account.kind==='business',expired=quote.expired||Date.parse(quote.expires_at)<=Date.now(),blocked=!expired&&quote.blocked;
  const list=el('dl','store-quote'),row=(term,value,small)=>{const dd=el('dd');dd.append(value);if(small)dd.append(el('small','',small));list.append(el('dt','',term),dd);return dd;};
  if(business)row(t('计费Account','Billing account'),`${info.account.name} · ${t('企业','Business')} · ${roleName(info.role)}`);
  row(t('输入','Input'),t(`${quote.units} 张图 · 品类: ${catName(quote.category)}`,`${imagesText(quote.units)} · Category: ${catName(quote.category)}`));
  row(t('交付物','Deliverables'),t('每张图一份审核报告, 另附汇总表','One review report per image, plus a summary sheet'));
  row(t('本次依据','Basis'),t('平台通用规范 · 未挂载Enterprise knowledge','Platform general standard · No company knowledge attached'));
  row(t('Estimated credits','Estimated cost'),quote.summary);
  if(!business)row('credits',t(`余额 ${fmt(fund.available)} credits`,`Balance ${fmt(fund.available)} credits`),t('交付合格才扣 credits, 交付后 3 天内可申诉','Credits are charged only for qualified results; appeal within 3 days of delivery'));
  const left=row(t('报价有效','Quote valid'),expired?t('已过期','Expired'):t(`还剩 ${minutesLeft()} 分钟（共 30 分钟）`,`${minutesLeft()} minutes left (30 in total)`));
  const note=el('div'),body=[list,note];
  if(expired)note.append(status(t('报价已过期（30 分钟有效）, 请重新获取报价.','This quote expired (valid for 30 minutes). Get a new quote.'),'is-warn'));
  else if(blocked)note.append(status(blockedText(),'is-warn','alert'));
  if(message)note.append(status(message,'is-bad','alert'));
  const back=button(t('返回修改','Edit'),'secondary',()=>{if(!uploads.length)uploads=(quote.files||[]).map(file=>({name:file.filename,size:file.size,url:null,state:'ok',error:'',id:file.id}));category=quote.category;renderUpload('',true);});
  let action;
  if(expired)action=button(t('重新获取报价','Get a new quote'),'primary',requote);
  else if(blocked&&quote.blocked!=='MEMBER_SHARED_CAP_REACHED'&&(!business||manager()))action=link(business?t('去加购','Add credits'):t('去充值','Top up'),page('billing')+'#credits','button primary');
  else{action=button(t('确认并开始审核','Confirm and start'),'primary',startRun);action.disabled=Boolean(blocked);}
  const footText=blocked?t('credits 不足时不能开始审核；获取报价不扣 credits','You can’t start while credits are short; getting a quote is free'):t('失败, 开始前取消或交付物为空都不扣 credits','Failures, cancelling before the start and empty deliveries are free');
  show(panel({title:t('确认报价','Confirm the quote'),lead:expired?t('报价已过期','The quote expired'):blocked?(business?t('企业Account credits 不够这次报价, 暂时不能开始审核','The business account doesn’t have enough credits for this quote yet'):t('余额不够这次报价, 充值后才能开始审核','Your balance doesn’t cover this quote; top up to start')):t('确认后开始审核','The review starts once you confirm'),body,foot:[grow(footText),back,action]}),focus);
  if(!expired)tick=setInterval(()=>{if(Date.parse(quote.expires_at)<=Date.now()){quote.expired=true;renderQuote();return;}left.textContent=t(`还剩 ${minutesLeft()} 分钟（共 30 分钟）`,`${minutesLeft()} minutes left (30 in total)`);},15000);
 }
 async function loadQuote(code){
  try{quote=(await api('/api/store/quotes/'+encodeURIComponent(code)+'?lang='+(en?'en':'zh'))).quote;if(quote.run_id){await loadRun(quote.run_id);return;}renderQuote();}
  catch(error){if(error.message==='AUTH_REQUIRED')return;renderUpload(failed(error));}
 }
 async function requote(node){
  if(busy)return;busy=true;node.disabled=true;
  try{quote=(await api('/api/store/quotes',{method:'POST',body:{workflow:quote.workflow,category:quote.category,file_ids:(quote.files||[]).map(file=>file.id),lang:en?'en':'zh'}})).quote;await refreshInfo();renderQuote(true);}
  catch(error){if(error.message==='AUTH_REQUIRED')return;if(error.message==='INPUT_INVALID'){uploads=[];category=quote.category;renderUpload(t('有图片已过期, 请重新上传.','Some images expired. Upload them again.'),true);}else renderQuote(true,failed(error));}
  finally{busy=false;}
 }
 async function startRun(node){
  if(busy)return;busy=true;node.disabled=true;
  try{run=(await api('/api/store/runs',{method:'POST',body:{quote_id:quote.quote_id}})).run;uploads=[];await refreshInfo();renderRun(true);}
  catch(error){
   if(error.message==='AUTH_REQUIRED')return;
   if(error.message==='INSUFFICIENT_CREDITS'||error.message==='MEMBER_SHARED_CAP_REACHED'){if(error.data.funding)quote.funding=error.data.funding;quote.blocked=error.message;renderQuote(true);}
   else if(error.message==='QUOTE_EXPIRED'||error.message==='TRIAL_USED'){quote.expired=true;renderQuote(true,failed(error));}
   else renderQuote(true,failed(error));
  }finally{busy=false;}
 }

 // Steps 3 and 4: progress, outcome and report.
 const unitLabel=unit=>({queued:t('排队中','Queued'),reviewing:t('审核中…','Reviewing…'),reviewed:t('Done','Done'),no_content:t('Done','Done'),rejected:t('图片被拒 · 不计费','Image rejected · not charged'),failed:t('未完成 · 不计费','Not finished · not charged'),cancelled:t('已取消 · 不计费','Cancelled · not charged')}[unit.state]||unit.state);
 function runList(units,labelOf=unitLabel){
  const list=el('div','store-runlist');
  for(const unit of units){const row=el('div'),pic=el('div','store-pic');if(unit.input_url){const img=el('img');img.src=unit.input_url;img.alt='';img.loading='lazy';pic.append(img);}row.append(pic,el('div','',unit.filename),el('span','',labelOf(unit)));list.append(row);}
  return list;
 }
 function renderRun(focus=false){
  stop();view='run';setParams({run:run.run_id});setChip(run.trial_units>0&&!run.beta);
  crumb.textContent=run.state==='delivered'||run.state==='cancelled'?t('Results','Result'):t('网页Operation','Run on the web');
  const delivered=run.unit_rows.some(unit=>unit.state==='reviewed'||unit.state==='no_content');
  if(run.state==='queued'||run.state==='running')renderProgress(focus);
  else if(delivered)renderReport(focus);
  else renderEnded(focus);
 }
 function renderProgress(focus){
  setSteps(3);balanceAside();
  const units=run.unit_rows,total=units.length,done=run.progress.done,left=Math.max(0,total-done);
  const queued=run.state==='queued';
  const bar=el('div','store-progress'),fill=el('i');fill.style.width=(total?Math.round(done/total*100):0)+'%';bar.append(fill);bar.setAttribute('role','progressbar');bar.setAttribute('aria-valuemin','0');bar.setAttribute('aria-valuemax',String(total));bar.setAttribute('aria-valuenow',String(done));bar.setAttribute('aria-label',t('审核进度','Review progress'));
  const body=[bar,el('p','store-small',t(`Done ${done} 张 · 预计还需 ${Math.max(1,left)} 分钟`,`${done} done · about ${Math.max(1,left)} min left`)),runList(units)];
  const cancel=run.cancel_requested?el('button','button secondary',t('正在取消…','Cancelling…')):button(t('取消Operation','Cancel run'),'secondary',node=>act('cancel',node));
  if(run.cancel_requested)cancel.disabled=true;else cancel.disabled=!run.can_cancel;
  const title=queued?t('运行中 · 排队中','Running · Queued'):t(`正在审核第 ${Math.min(total,done+1)}/${total} 张`,`Reviewing image ${Math.min(total,done+1)} of ${total}`);
  const lead=queued&&run.waiting?t('审核服务正忙, 排到后自动开始；可以离开此页, 完成后可在“运行记录”里查看','The review service is busy and will start automatically; you can leave this page and check “Runs” later'):t('大约 1 分钟一张；可以离开此页, 完成后可在“运行记录”里查看','About a minute per image; you can leave this page and check “Runs” later');
  const node=panel({title,lead,body,foot:[grow(t(`取消后, 已审完的 ${done} 张照常交付, 按合格计费；没审的 ${left} 张不计费`,`If you cancel, the ${done} reviewed images are still delivered and charged if qualified; the ${left} not reviewed are free`)),cancel]});
  node.querySelector('h2').setAttribute('aria-live','polite');show(node,focus);
  timer=setTimeout(pollRun,5000);
 }
 async function pollRun(){
  try{const data=await api('/api/store/runs/'+run.run_id);const before=run.state;run=data.run;if(run.state!==before&&!['queued','running'].includes(run.state)){await refreshInfo();renderRun(true);}else renderRun(false);}
  catch(error){if(error.message!=='AUTH_REQUIRED')timer=setTimeout(pollRun,15000);}
 }
 function failureText(){
  const count=run.unit_rows.length;
  return {ENGINE_UNAVAILABLE:t(`审核服务暂时没有响应, ${count} 张都没有审完, 这次不交付报告.`,`The review service didn’t respond and none of the ${count} images were reviewed, so there is no report.`),
   BUSY:t('审核服务一直繁忙, 排队超过 2 小时没能开始, 这次不交付报告.','The review service stayed busy for over 2 hours and the run never started, so there is no report.'),
   DAILY_LIMIT_REACHED:t('今天的审核量已满, 这次没能开始, 不交付报告.','Today’s review capacity was full, so the run didn’t start and there is no report.'),
   INPUT_REJECTED:t('图片没有Approve审核服务的检查, 这次不交付报告.','The images didn’t pass the review service’s checks, so there is no report.'),
   TIMEOUT:t('审核超时, 没有审完, 这次不交付报告.','The review timed out before finishing, so there is no report.')}[run.failure_code]||t('这次运行没有审完, 不交付报告.','The run didn’t finish, so there is no report.');
 }
 function renderEnded(focus){
  setSteps(3);balanceAside();
  const cancelled=run.state==='cancelled',refund=run.max_credits?t(`预留的 ${fmt(run.max_credits)} credits 已全额退回.`,`The ${fmt(run.max_credits)} credits held for it were fully returned.`):t('这次没有扣 credits.','No credits were charged.');
  const foot=[];
  if(cancelled)foot.push(grow(t('没有审完的图都不计费','Images not reviewed are free')),link(t('再审核一批','Review another batch'),page('store-run'),'button primary'));
  else if(run.source==='web'){foot.push(grow(t('重试会用同样的图片和设置重新报价, 确认后重新开始','Retrying quotes the same images and settings again; it starts after you confirm')),link(t('返回详情','Back to details'),page('store-content-review')),button(t('重试','Retry'),'primary',retry));}
  else foot.push(grow(t('这次运行由 AI Tools发起, 请回到 AI Tools重新发起','An AI tool started this run; start it again from the AI tool')),link(t('返回详情','Back to details'),page('store-content-review')));
  const note=el('div');
  show(panel({title:cancelled?t('已取消 · 没有审完的图','Cancelled · No images reviewed'):t('运行失败 · 没有出Results','Run failed · No result'),lead:(cancelled?t('已按You的要求停止审核.','The review was stopped as you asked. '):failureText()+' ')+refund,tools:[el('span','store-chip '+(cancelled?'is-unknown':'is-bad'),cancelled?t('已取消','Cancelled'):t('运行失败','Run failed'))],body:[runList(run.unit_rows,unit=>unit.state==='rejected'?unitLabel(unit):cancelled?t('已取消 · 不计费','Cancelled · not charged'):t('未完成 · 不计费','Not finished · not charged')),note],foot}),focus);
  endedNote=note;
 }
 async function retry(node){
  if(busy)return;busy=true;node.disabled=true;
  try{quote=(await api(`/api/store/runs/${run.run_id}/retry`,{method:'POST',body:{lang:en?'en':'zh'}})).quote;run=null;uploads=[];await refreshInfo();renderQuote(true);}
  catch(error){if(error.message==='AUTH_REQUIRED')return;endedNote?.replaceChildren(status(error.message==='INPUT_INVALID'?t('图片已过期, 请重新上传.','The images expired. Upload them again.'):failed(error),'is-bad','alert'));node.disabled=false;}
  finally{busy=false;}
 }
 async function act(action,node,note){
  if(busy)return;busy=true;node.disabled=true;
  try{run=(await api(`/api/store/runs/${run.run_id}/${action}`,{method:'POST',body:{}})).run;if(action!=='cancel')await refreshInfo();renderRun(true);}
  catch(error){if(error.message==='AUTH_REQUIRED')return;node.disabled=false;const box=note||panelHost.querySelector('.store-panel__body');box?.append(status(failed(error),'is-bad','alert'));if(['RUN_FINISHED','APPEAL_OPEN','APPEAL_WINDOW_CLOSED'].includes(error.message))setTimeout(reloadRun,1200);}
  finally{busy=false;}
 }
 async function reloadRun(){try{run=(await api('/api/store/runs/'+run.run_id)).run;renderRun(false);}catch(_){}}

 const verdictChip=verdict=>el('span','store-chip '+(verdict==='not_compliant'?'is-bad':'is-unknown'),verdict==='not_compliant'?t('不符合','Fail'):t('无法判断','Undetermined'));
 const unqualified=unit=>!unit.billable&&unit.state!=='cancelled';
 const shortName=name=>name.replace(/\.[a-z0-9]+$/i,'');
 function locationText(item){
  const where=item.location&&typeof item.location==='object'?item.location:{};
  if(where.kind==='text_span'&&where.quote)return t(`原文: “${where.quote}”`,`Text: “${where.quote}”`);
  // The workbench writes region labels in Chinese only, so English shows just the marker note.
  if(where.kind==='image_region')return t('画面: 已在图上标出','Image: marked on the picture')+(where.region&&!en?` · ${where.region}`:'');
  return '';
 }
 function unqualifiedText(unit){
  if(unit.state==='no_content')return t('图里没有可审核的内容, 本张不出审核结论','The image has nothing to review, so there is no result for it');
  if(unit.state==='rejected')return t('图片无法读取或格式不支持, 本张不出审核结论','The image can’t be read or its format isn’t supported, so there is no result for it');
  if(unit.state==='failed')return t('这张图审核出错, 本张不出审核结论','Reviewing this image failed, so there is no result for it');
  return t('这张图没能完整审核, 本张不出审核结论','This image couldn’t be fully reviewed, so there is no result for it');
 }
 function renderReport(focus){
  setSteps(4);
  const cancelled=run.state==='cancelled',shown=run.unit_rows.filter(unit=>unit.state!=='cancelled'&&unit.state!=='queued'&&unit.state!=='reviewing');
  const deliveredUnits=run.unit_rows.filter(unit=>unit.state==='reviewed'||unit.state==='no_content');
  const names=new Map((run.categories||[]).map(item=>[item.category,en?item.label_en:item.label_zh]));
  let fails=0,unknowns=0;for(const unit of shown)if(unit.billable){fails+=unit.counts.not_compliant;unknowns+=unit.counts.cannot_judge;}
  const skipped=shown.filter(unqualified);
  const parts=[];if(fails)parts.push(t(`不符合 ${fails}`,`Fail ${fails}`));if(unknowns)parts.push(t(`无法判断 ${unknowns}`,`Undetermined ${unknowns}`));if(skipped.length)parts.push(t(`未计费 ${skipped.length}`,`Not charged ${skipped.length}`));
  const tools=[el('span','store-chip '+(fails?'is-bad':parts.length?'is-unknown':'is-ok'),parts.length?parts.join(' · '):t('未发现Problem','No issues found'))];
  if(run.summary_csv){const csv=link(t('Download汇总表','Download summary'),run.summary_csv[en?'en':'zh']);csv.setAttribute('download','');tools.push(csv);}
  const dims=el('div','store-dims');
  for(const item of run.categories||[]){const span=el('span','',(en?item.label_en:item.label_zh)+' ');span.append(item.covered?el('b',item.count?'has':'',String(item.count)):el('b','',t('本期未覆盖','Not covered this period')));dims.append(span);}
  const thumbs=el('div','store-thumbs');
  for(const unit of shown){
   const figure=el('figure'),pic=el(unit.annotation_url||unit.input_url?'a':'div','store-pic'),src=unit.annotation_url||unit.input_url;
   if(src){pic.href=src;pic.target='_blank';pic.rel='noopener';pic.setAttribute('aria-label',t(`查看 ${unit.filename} 大图`,`Open ${unit.filename} full size`));const img=el('img');img.src=src;img.alt='';img.loading='lazy';pic.append(img);}
   else pic.append(el('span','store-pic__name',t('已清理','Removed')));
   const count=unit.counts.not_compliant+unit.counts.cannot_judge,caption=el('figcaption'),name=el('span','',unit.filename);name.title=unit.filename;
   caption.append(name,unqualified(unit)?el('b','is-unknown',t('未计费','Not charged')):count?el('b',unit.counts.not_compliant?'':'is-unknown',t(`${count} 处`,`${count} ${count===1?'issue':'issues'}`)):el('span','',t('未发现Problem','No issues')));
   figure.append(pic,caption);thumbs.append(figure);
  }
  const finds=el('div','store-finds');let number=0;
  for(const unit of shown){
   if(!unit.billable)continue;
   for(const item of unit.items||[]){
    number++;const row=el('div','store-find'),mark=el('i',item.verdict==='not_compliant'?'':'is-unknown',String(number)),text=el('div');
    const rule=item.rule_ref&&typeof item.rule_ref==='object'?item.rule_ref.control_code||item.rule_ref.rule_key||'':'';
    text.append(el('b','',textOf(item.explanation)||t('未写明说明','No explanation given')),el('small','',[shortName(unit.filename),rule?t(`Evidence: ${rule}`,`Rule: ${rule}`):'',locationText(item)].filter(Boolean).join(' · ')));
    const advice=textOf(item.suggestion);if(advice)text.append(el('small','',t(`建议: ${advice}`,`Suggestion: ${advice}`)));
    const meta=el('span','store-find__meta',names.get(item.category)||item.category||'');meta.append(verdictChip(item.verdict));row.append(mark,text,meta);finds.append(row);
   }
  }
  for(const unit of skipped){
   number++;const row=el('div','store-find'),text=el('div');
   text.append(el('b','',unqualifiedText(unit)),el('small','',t(`${shortName(unit.filename)} · 运行后发现图片不合格`,`${shortName(unit.filename)} · found unqualified during the run`)));
   const meta=el('span','store-find__meta',t('输入','Input'));meta.append(el('span','store-chip is-unknown',t('不合格 · 未计费','Not qualified · not charged')));row.append(el('i','is-unknown',String(number)),text,meta);finds.append(row);
  }
  if(!number)finds.append(el('p','store-small',t('这批图没有发现不符合或无法判断的问题.','No failing or undetermined items were found in this batch.')));
  const covered=(run.categories||[]).filter(item=>item.covered).map(item=>en?item.label_en:item.label_zh),missing=(run.categories||[]).filter(item=>!item.covered).map(item=>en?item.label_en:item.label_zh);
  const foot=el('div','store-report__foot');
  foot.append(el('span','',t(`覆盖范围: ${covered.join(', ')||'无'}${missing.length?`；${missing.join(', ')}本期未覆盖`:''}`,`Coverage: ${covered.join(', ')||'none'}${missing.length?`; ${missing.join(', ')} not covered this period`:''}`)),el('span','',t('依据平台规则库, 不构成法律意见','Based on the platform rule base; not legal advice')));
  const body=run.purged?[status(t('已过 30 天保存期, 图片和报告文件已清理.','The 30-day retention period has passed; images and report files were removed.'),'is-warn')]:[];
  body.push(dims,thumbs,finds,foot);
  const reportLead=cancelled?t(`工业级内容审核 · 运行已取消, 交付审完的 ${deliveredUnits.length} 张 · ${when(run.finished_at)} 交付`,`Industrial-grade content review · Run cancelled; the ${deliveredUnits.length} reviewed images were delivered · ${when(run.finished_at)}`):t(`工业级内容审核 · ${when(run.finished_at)} 交付`,`Industrial-grade content review · Delivered ${when(run.finished_at)}`);
  show(panel({title:t(`内容审核报告 · ${imagesText(shown.length)}`,`Content review report · ${imagesText(shown.length)}`),lead:reportLead,tools,body}),focus);
  settleAside(cancelled,deliveredUnits,skipped);
  if(wantAppeal){wantAppeal=false;if(run.can_appeal)openAppeal();}
 }
 function chargeText(){
  if(run.settle_pending)return t('结算中, 稍后更新','Settling; this will update shortly');
  if(run.beta)return t('已扣 0 credit（内测期间不收费）','0 credit charged (free during the beta)');
  if(!run.charged&&run.free_units)return t('首次免费试用 · 未扣 credits','First free trial · no credits charged');
  if(!run.charged)return t('未扣 credits','No credits charged');
  return t(`已扣 ${cr(run.charged)}`,`${cr(run.charged)} charged`)+(run.free_units?t(`（含首次免费试用 ${run.free_units} 张）`,` (including ${run.free_units} free trial images)`):'');
 }
 const deadlinePassed=()=>!run.accepted_at&&!run.appeal&&Number.isFinite(Date.parse(run.appeal_deadline))&&Date.parse(run.appeal_deadline)<=Date.now();
 function settleAside(cancelled,deliveredUnits,skipped){
  const box=el('div','store-panel store-settle'),body=el('div','store-panel__body'),head=el('div','store-settle__head'),appeal=run.appeal;
  head.append(el('h3','',t('交付与申诉','Delivery and appeal')));
  if(appeal?.state==='open')head.append(el('span','store-chip is-unknown',t('申诉中','Appeal open')));else if(appeal)head.append(el('span','store-chip is-ok',t('申诉已判定','Appeal decided')));else if(run.accepted_at)head.append(el('span','store-chip is-ok',t('已验收','Accepted')));else if(deadlinePassed())head.append(el('span','store-chip is-ok',t('到期已验收','Accepted at deadline')));
  const summary=el('p','store-small');
  let windowText=run.accepted_at?t(`已于 ${when(run.accepted_at)} 确认验收`,`Accepted ${when(run.accepted_at)}`):run.can_appeal||run.can_accept?t(`${when(run.appeal_deadline)} 前可申诉`,`Appeal by ${when(run.appeal_deadline)}`):deadlinePassed()?t(`申诉期已于 ${when(run.appeal_deadline)} 结束, 到期已验收`,`The appeal window closed ${when(run.appeal_deadline)}; accepted at deadline`):t('申诉期已结束','The appeal window has closed');
  if(appeal?.state==='open')windowText=t('已提交 · 运营 2 个工作日内判定','Filed · Operations decides within 2 business days');
  if(appeal?.state==='decided')windowText=t(`申诉已于 ${when(appeal.decided_at)} 判定, 这次运行已结束`,`Appeal decided ${when(appeal.decided_at)}; this run is closed`);
  summary.append(chargeText()+(run.refunded?t(` · 已退回 ${fmt(run.refunded)} credits`,` · ${fmt(run.refunded)} credits returned`):''),el('br'),windowText);
  const checks=el('ul','store-checks'),skippedNames=skipped.map(unit=>shortName(unit.filename)).join(t(', ',', '));
  const cancelledCount=run.unit_rows.filter(unit=>unit.state==='cancelled').length;
  checks.append(checkItem(cancelled?t(`运行已取消: ${deliveredUnits.map(unit=>shortName(unit.filename)).join(', ')} 各交付一份审核报告；没审的 ${cancelledCount} 张不计费`,`Run cancelled: one report each for ${deliveredUnits.map(unit=>shortName(unit.filename)).join(', ')}; the ${cancelledCount} not reviewed are free`):t(`${deliveredUnits.length} 张图各交付一份审核报告`,`One review report for each of ${imagesText(deliveredUnits.length)}`)+(skipped.length?t(`；${skippedNames} 不合格, 未计费`,`; ${skippedNames} not qualified and not charged`):'')));
  const version=run.engine?.snapshot?.rule_snapshot;
  checks.append(checkItem(t(`依据Summary: 平台通用规范${version?` · 规则版本 ${version}`:''} · 未挂载Enterprise knowledge`,`Basis: platform general standard${version?` · rules ${version}`:''} · no company knowledge attached`)));
  if(appeal){
   const units=(appeal.units||[]).map(ref=>shortName(run.unit_rows.find(unit=>String(unit.position)===String(ref))?.filename||ref)).join(t(', ',', '));
   const reason=appeal.reason.length>40?appeal.reason.slice(0,40)+'…':appeal.reason;
   checks.append(checkItem(t(`申诉: ${units}${appeal.item?` · ${appeal.item}`:''} · ${reason}`,`Appeal: ${units}${appeal.item?` · ${appeal.item}`:''} · ${reason}`),appeal.state==='open'));
   if(appeal.materials?.length)checks.append(checkItem(t(`已补充材料 ${appeal.materials.length} 次`,`Materials added ${appeal.materials.length} times`)));
   if(appeal.state==='decided'){
    const upheld=Object.values(appeal.decisions||{}).filter(value=>value==='upheld').length;
    checks.append(checkItem(upheld?t(`申诉结论: ${upheld} 张成立${appeal.refund_credits?`, 退回 ${fmt(appeal.refund_credits)} credits`:''}`,`Decision: upheld for ${imagesText(upheld)}${appeal.refund_credits?`, ${fmt(appeal.refund_credits)} credits returned`:''}`):t('申诉结论: 不成立','Decision: not upheld')));
    if(appeal.decision_reason)checks.append(checkItem(t(`理由: ${appeal.decision_reason}`,`Reason: ${appeal.decision_reason}`)));
   }
  }
  body.append(head,summary,checks);
  const actions=el('div','store-settle__actions'),note=el('div');
  if(run.can_accept)actions.append(button(t('确认验收','Accept delivery'),'primary',node=>act('accept',node,note)));
  if(run.can_appeal)actions.append(button(t('申诉','Appeal'),'secondary',()=>openAppeal()));
  if(appeal?.state==='open')actions.append(button(t('补充材料','Add materials'),'secondary',()=>openMaterials()));
  if(actions.childElementCount)body.append(actions);
  if(run.can_accept)body.append(el('p','store-small store-settle__hint',t('确认验收后申诉期提前结束','Accepting ends the appeal window early')));
  else if(appeal?.state==='open')body.append(el('p','store-small store-settle__hint',t('申诉结论会写明理由','The decision will state its reasons')));
  body.append(note);box.append(body);
  const next=el('div','store-next'),copy=el('button');copy.type='button';
  const copyText=el('div','',t('接入其他 AI Tools','Connect another AI tool'));copyText.append(el('span','',t('复制一句话, 粘贴到 ChatGPT, Claude, 扣子等 AI Tools即可调用','Copy one sentence and paste it into ChatGPT, Claude, Coze or another AI tool')));
  const copyIcon=el('img');copyIcon.src='icons/chevron-right.svg';copyIcon.alt='';copy.append(copyText,copyIcon);
  copy.addEventListener('click',async()=>{let copied=false;try{await navigator.clipboard.writeText(PROMPT);copied=true;}catch(_){const area=el('textarea');area.value=PROMPT;area.style.position='fixed';area.style.opacity='0';document.body.append(area);area.select();try{copied=document.execCommand('copy');}catch(__){}area.remove();}if(copied){copyText.firstChild.textContent=t('已复制','Copied');setTimeout(()=>{copyText.firstChild.textContent=t('接入其他 AI Tools','Connect another AI tool');},2000);}});
  const again=el('a');again.href=page('store-run');const againText=el('div','',t('再审核一批','Review another batch'));
  if(info)againText.append(el('span','',t(`${info.unit_price} credits / 图 · 余额 ${fmt(info.funding.available)} credits`,`${info.unit_price} credits / image · balance ${fmt(info.funding.available)} credits`)));
  const againIcon=el('img');againIcon.src='icons/chevron-right.svg';againIcon.alt='';again.append(againText,againIcon);next.append(copy,again);
  asideHost.replaceChildren(box,next);
 }

 // Appeals and supplementary materials.
 function attachments(store,listHost,redraw){
  listHost.replaceChildren(...store.map(entry=>{const row=el('li',entry.state==='error'?'is-err':''),remove=el('button','acct-link',t('移除','Remove'));remove.type='button';remove.setAttribute('aria-label',t(`移除 ${entry.name}`,`Remove ${entry.name}`));remove.addEventListener('click',()=>{store.splice(store.indexOf(entry),1);redraw();});row.append(el('span','',entry.name),el('small','',entry.state==='error'?entry.error:entry.state==='uploading'?t('上传中…','Uploading…'):t('已上传','Uploaded')),remove);return row;}));
 }
 function dialogShell(title,lead,body,submitLabel,onSubmit){
  const dialog=el('dialog','store-dialog'),form=el('form');form.method='dialog';form.noValidate=true;
  const close=el('button','store-dialog__close','×');close.type='button';close.setAttribute('aria-label',t('Close','Close'));close.addEventListener('click',()=>dialog.close());
  const head=el('div','store-panel__head'),text=el('div'),heading=el('h2','',title);heading.id='run-dialog-title';heading.tabIndex=-1;text.append(heading,el('p','',lead));head.append(text);
  const content=el('div','store-panel__body');content.append(...body);
  const summary=grow(),cancel=button(t('取消','Cancel'),'secondary',()=>dialog.close()),submit=el('button','button primary',submitLabel);submit.type='submit';
  const foot=el('div','store-panel__foot');foot.append(summary,cancel,submit);
  form.append(head,content,foot);dialog.append(close,form);dialog.setAttribute('aria-labelledby','run-dialog-title');
  form.addEventListener('submit',event=>{event.preventDefault();onSubmit(submit);});
  dialog.addEventListener('close',()=>{dialog.remove();setParams({run:run.run_id});});
  document.body.append(dialog);dialog.showModal();heading.focus();
  return {dialog,summary,submit};
 }
 function attachField(store,id){
  const box=el('div','store-field'),input=fileInput(id),pick=el('label','store-attach');pick.htmlFor=id;
  pick.innerHTML='<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M4.5 3a2.5 2.5 0 0 1 5 0v9a1.5 1.5 0 0 1-3 0V5a.5.5 0 0 1 1 0v7a.5.5 0 0 0 1 0V3a1.5 1.5 0 1 0-3 0v9a2.5 2.5 0 0 0 5 0V5a.5.5 0 0 1 1 0v7a3.5 3.5 0 1 1-7 0z"/></svg>';
  pick.append(t('附图（最多 5 张, 单张不超过 5 MB）','Attach images (up to 5, each up to 5 MB)'));
  const list=el('ul','store-attachlist'),warn=el('div');
  const redraw=dropped=>{attachments(store,list,redraw);warn.replaceChildren(dropped?status(t(`最多附 5 张, 多出的 ${dropped} 张没有加入.`,`Up to 5 images; ${dropped} more were not added.`),'is-warn'):'');};
  input.addEventListener('change',()=>{addFiles([...input.files],store,APPEAL_FILES,APPEAL_BYTES,'appeal',redraw);input.value='';});
  box.append(input,pick,list,warn);return box;
 }
 function openAppeal(){
  if(document.querySelector('dialog.store-dialog'))return;
  setParams({run:run.run_id,appeal:'1'});
  const files=[],units=run.unit_rows.filter(unit=>unit.state!=='cancelled');
  const pickUnits=el('fieldset','store-field');pickUnits.style.marginTop='0';pickUnits.append(el('legend','',t('申诉哪些图','Which images')));
  const unitOptions=el('div','store-opts');
  for(const unit of units){const option=el('label','store-opt sq'),box=el('input');box.type='checkbox';box.name='units';box.value=String(unit.position);const mark=el('i');mark.setAttribute('aria-hidden','true');option.append(box,mark,unit.filename);unitOptions.append(option);}
  pickUnits.append(unitOptions);
  const pickItem=el('fieldset','store-field');pickItem.append(el('legend','',t('没做到的Results定义','What went wrong')));const itemOptions=el('div','store-opts');
  ITEMS.forEach(([zh,english],index)=>{itemOptions.append(radio('item',zh,en?english:zh,index===0)[0]);});pickItem.append(itemOptions);
  const reasonBox=el('div','store-field'),label=el('label','',t('理由 ','Reason '));label.htmlFor='appeal-reason';label.append(el('small','',t('（Required）','(required)')));
  const reason=el('textarea','store-input');reason.id='appeal-reason';reason.maxLength=1000;reason.rows=4;reasonBox.append(label,reason);
  const note=el('div');
  const charge=run.beta?t('本次内测期间不收费.','This run was free during the beta.'):!run.charged&&run.free_units?t('本次为首次免费试用, 未扣 credits.','This run was a free trial; no credits were charged.'):run.charged?t(`本次已扣 ${cr(run.charged)}, 申诉成立的图按张退回.`,`${cr(run.charged)} were charged; upheld images are refunded per image.`):'';
  const shell=dialogShell(t('申诉这次交付','Appeal this delivery'),t(`工业级内容审核 · ${when(run.appeal_deadline)} 前可申诉.同一次运行只能提交一次申诉, 之后可以补充材料.`,`Industrial-grade content review · Appeal by ${when(run.appeal_deadline)}. Each run takes one appeal; you can add materials afterwards. `)+charge,[pickUnits,pickItem,reasonBox,attachField(files,'appeal-files'),note],t('提交申诉','Submit appeal'),async submit=>{
   const chosen=[...unitOptions.querySelectorAll('input:checked')].map(box=>box.value),item=itemOptions.querySelector('input:checked')?.value||'',text=reason.value.trim();
   const say=message=>note.replaceChildren(status(message,'is-bad','alert'));
   if(!chosen.length){say(t('请选择要申诉的图片.','Choose the images to appeal.'));unitOptions.querySelector('input')?.focus();return;}
   if(!text){reason.setAttribute('aria-invalid','true');say(t('请写明理由.','Give a reason.'));reason.focus();return;}
   if(files.some(entry=>entry.state==='uploading'))return say(t('附图还在上传, 请稍候.','Attachments are still uploading. Please wait.'));
   if(busy)return;busy=true;submit.disabled=true;
   try{run=(await api(`/api/store/runs/${run.run_id}/appeal`,{method:'POST',body:{units:chosen,item,reason:text,file_ids:files.filter(entry=>entry.state==='ok').map(entry=>entry.id)}})).run;busy=false;shell.dialog.close();await refreshInfo();renderRun(true);}
   catch(error){busy=false;submit.disabled=false;if(error.message==='AUTH_REQUIRED')return;say(failed(error));if(['APPEAL_EXISTS','APPEAL_WINDOW_CLOSED'].includes(error.message))reloadRun();}
  });
  const update=()=>{const chosen=[...unitOptions.querySelectorAll('input:checked')].map(box=>shortName(units.find(unit=>String(unit.position)===box.value)?.filename||''));const item=itemOptions.querySelector('input:checked');shell.summary.textContent=chosen.length?t(`本次申诉: ${chosen.join(', ')} · ${item?.value||''}`,`This appeal: ${chosen.join(', ')} · ${item?.parentElement.textContent||''}`):'';};
  unitOptions.addEventListener('change',update);itemOptions.addEventListener('change',update);update();
 }
 function openMaterials(){
  if(document.querySelector('dialog.store-dialog'))return;
  const files=[],box=el('div','store-field'),label=el('label','',t('补充说明','Note'));label.htmlFor='material-note';box.style.marginTop='0';
  const text=el('textarea','store-input');text.id='material-note';text.maxLength=1000;text.rows=4;box.append(label,text);
  const note=el('div');
  const shell=dialogShell(t('补充申诉材料','Add appeal materials'),t(`申诉编号 ${run.appeal.number} · 判定前都可以补充, 最多 10 次.`,`Appeal ${run.appeal.number} · You can add materials until it is decided, up to 10 times.`),[box,attachField(files,'material-files'),note],t('提交补充','Submit'),async submit=>{
   const value=text.value.trim(),ids=files.filter(entry=>entry.state==='ok').map(entry=>entry.id),say=message=>note.replaceChildren(status(message,'is-bad','alert'));
   if(files.some(entry=>entry.state==='uploading'))return say(t('附图还在上传, 请稍候.','Attachments are still uploading. Please wait.'));
   if(!value&&!ids.length){say(t('请写补充说明或附图.','Add a note or an image.'));text.focus();return;}
   if(busy)return;busy=true;submit.disabled=true;
   try{run=(await api(`/api/store/runs/${run.run_id}/materials`,{method:'POST',body:{note:value,file_ids:ids}})).run;busy=false;shell.dialog.close();renderRun(true);}
   catch(error){busy=false;submit.disabled=false;if(error.message==='AUTH_REQUIRED')return;say(failed(error));}
  });
 }

 async function loadRun(number){
  try{run=(await api('/api/store/runs/'+encodeURIComponent(number))).run;renderRun();}
  catch(error){if(error.message==='AUTH_REQUIRED')return;view='error';setSteps(3);balanceAside();show(panel({title:t('没有找到这次Operation','Run not found'),body:[status(failed(error),'is-warn')],foot:[grow(),link(t('返回详情','Back to details'),page('store-content-review'))]}));}
 }
 function fatal(text){setSteps(1);const retry=button(t('重新读取','Retry'),'secondary',()=>start());show(panel({title:t('暂时无法读取','Can’t load right now'),body:[status(text,'is-bad','alert')],foot:[grow(),retry]}));}
 async function start(){
  try{const response=await fetch('/api/auth/session',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(10000)});if(!response.ok)throw Error('SESSION_UNAVAILABLE');session=await response.json();}
  catch(_){fatal(t('暂时无法确认Log in状态, 请重试.','We could not check your sign-in. Try again.'));return;}
  if(!session.authenticated){login();return;}
  if(!session.csrf_token||!session.active_account_id){fatal(t('请先在Account页选择一个Account.','Choose an account on the account page first.'));return;}
  try{info=await api('/api/store/funding?workflow='+encodeURIComponent(SLUG));}
  catch(error){if(error.message==='AUTH_REQUIRED')return;fatal(failed(error));return;}
  const params=new URLSearchParams(location.search);wantAppeal=params.get('appeal')==='1';
  if(/^R[0-9A-Z]{9}$/.test(params.get('run')||''))await loadRun(params.get('run'));
  else if(params.get('quote'))await loadQuote(params.get('quote'));
  else renderUpload();
 }
 addEventListener('focus',()=>{if(view==='quote'&&quote?.blocked&&!busy)api('/api/store/quotes/'+quote.quote_id+'?lang='+(en?'en':'zh')).then(data=>{quote=data.quote;return refreshInfo();}).then(()=>{if(view==='quote')renderQuote();}).catch(()=>{});});
 addEventListener('pagehide',stop);
 start();
})();
