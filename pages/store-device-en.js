(() => {
 'use strict';
 const root=document.getElementById('store-device');if(!root)return;
 const en=document.documentElement.lang==='en',t=(zh,english)=>en?english:zh;
 const page=name=>name+(en?'-en':'')+'.html';
 const panel=document.getElementById('store-device-panel'),lead=document.getElementById('store-device-lead');
 const el=(tag,className,text)=>{const node=document.createElement(tag);if(className)node.className=className;if(text!==undefined)node.textContent=text;return node;};
 const fmt=value=>Number(value).toLocaleString(en?'en-US':'zh-CN',{maximumFractionDigits:2});
 const kind=value=>value==='business'?t('企业','Business'):t('个人','Personal');
 const shortTime=value=>new Date(value).toLocaleString(en?'en-US':'zh-CN',{month:en?'short':'long',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
 const longDate=value=>new Date(value).toLocaleDateString(en?'en-US':'zh-CN',{year:'numeric',month:en?'short':'long',day:'numeric'});
 const MAX_CREDITS=10000000;
 const messages={
  DEVICE_CODE_INVALID:t('码不正确, 请核对后重输.','The code is incorrect. Check it and enter it again.'),
  DEVICE_CODE_EXPIRED:t('这个码已过期（15 分钟有效）, 请让 AI Tools重新发起Authorization.','This code expired (valid for 15 minutes). Ask the AI tool to start authorization again.'),
  DEVICE_CODE_USED:t('这个码已经处理过, 请让 AI Tools重新发起Authorization.','This code has already been used. Ask the AI tool to start authorization again.'),
  RATE_LIMITED:t('尝试次数过多, 请稍后再试.','Too many attempts. Try again later.'),
  OWNER_REQUIRED:t('请让Account所有者确认这次Authorization.','Ask the account owner to confirm this authorization.'),
  FORBIDDEN:t('无权访问此Account.','You cannot access this account.'),
  KEY_LIMIT_REACHED:t('这个Account已有 20 把 Key, 请先吊销不用的.','This account already has 20 keys. Revoke ones you no longer use first.'),
  KEY_NOT_FOUND:t('要替换的 Key 已失效或在轮换中, 请刷新后重选.','The key to replace is no longer valid or is rotating. Choose again.'),
  INVALID_REQUEST:t('填写内容不符合要求, 请检查后重试.','Check the fields and try again.')
 };
 const failed=error=>messages[error.message]||t('操作未完成, 请重试.','That did not go through. Try again.');
 let session=null,grant=null,accounts=[],chosen=null,accountData=null,draft=null,timer=null,busy=false;

 const login=()=>location.replace(page('auth')+'?return='+encodeURIComponent(location.pathname+location.search));
 async function api(path,method='GET',body){
  const options={method,credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(10000)};
  if(method!=='GET'){options.headers['Content-Type']='application/json';options.headers['X-CSRFToken']=session.csrf_token;options.body=JSON.stringify(body);}
  const response=await fetch(path,options),result=await response.json().catch(()=>null);
  if(response.status===401){login();throw Error('AUTH_REQUIRED');}
  if(!response.ok)throw Error(result?.error?.code||'REQUEST_FAILED');
  if(!result||typeof result!=='object')throw Error('INVALID_RESPONSE');
  return result;
 }

 function normalize(value){return String(value||'').toUpperCase().replace(/[^A-Z0-9]/g,'');}
 function pretty(value){const plain=normalize(value);return plain.length===8?plain.slice(0,4)+'-'+plain.slice(4):String(value||'').trim();}
 function setCode(value){const url=new URL(location.href);url.searchParams.set('code',value);history.replaceState(history.state,'',url);document.dispatchEvent(new Event('sage:location-updated'));}
 const minutesLeft=()=>Math.max(0,Math.ceil((Date.parse(grant.expires_at)-Date.now())/60000));
 const checkedLead=()=>t(`码已核对: ${grant.user_code} · ${grant.client_name}`,`Code checked: ${grant.user_code} · ${grant.client_name}`);

 function steps(current){
  const box=el('div','store-steps is-3');
  [t('核对码','Check code'),t('选Account','Choose account'),t('设置 Key','Set up key')].forEach((label,index)=>{const step=el('div',index+1<current?'is-done':index+1===current?'is-cur':'');const mark=el('i','',index+1<current?'✓':String(index+1));mark.setAttribute('aria-hidden','true');step.append(mark,label);if(index+1===current)step.setAttribute('aria-current','step');box.append(step);});
  return box;
 }
 function codeBoxes(value,off=false){
  const text=pretty(value),box=el('div','store-code'+(off?' is-off':''));box.setAttribute('role','img');box.setAttribute('aria-label',text);
  for(const char of text){const node=char==='-'?el('em','','–'):el('span','',char);node.setAttribute('aria-hidden','true');box.append(node);}
  return box;
 }
 function status(text,tone='is-bad',role='alert'){const box=el('div','store-status '+tone+' store-mt');box.setAttribute('role',role);const icon=el('img','ui-icon');icon.src='icons/info-circle.svg';icon.alt='';icon.width=16;icon.height=16;const span=el('span');if(text instanceof Node)span.append(text);else span.textContent=text;box.append(icon,span);return box;}
 function button(label,className,action){const node=el('button','button '+className,label);node.type='button';if(action)node.addEventListener('click',action);return node;}
 function link(label,href,className='button secondary'){const node=el('a',className,label);node.href=href;return node;}
 function render(container,body,foot,{focus=true,label=''}={}){
  const bodyBox=el('div','store-panel__body'),footBox=el('div','store-panel__foot');bodyBox.append(...body);footBox.append(...foot);container.replaceChildren(bodyBox,footBox);
  panel.replaceChildren(container);panel.setAttribute('role','region');panel.setAttribute('aria-label',label||t('Authorization AI Tools使用 Sage Store','Authorize an AI tool to use Sage Store'));
  if(focus)panel.focus();
 }
 function grow(text=''){const node=el('span','grow');if(text instanceof Node)node.append(text);else node.textContent=text;return node;}
 function stopTimer(){clearInterval(timer);timer=null;}
 function startTimer(){stopTimer();timer=setInterval(()=>{if(!grant)return;if(minutesLeft()<=0){renderExpired(grant.user_code);return;}const left=document.getElementById('device-left');if(left)left.textContent=remainingText();},15000);}
 const remainingText=()=>t(`还剩 ${minutesLeft()} 分钟（共 15 分钟）`,`${minutesLeft()} minutes left (15 in total)`);

 function renderEntry(value='',message='',focus=true){
  stopTimer();grant=null;lead.textContent=t('输入 AI Tools屏幕上显示的码.','Enter the code your AI tool shows.');
  const form=el('form');form.noValidate=true;
  const label=el('label','store-center',t('Authorization码','Authorization code'));label.htmlFor='device-code';
  const row=el('div','store-codeentry'),input=el('input','store-input');input.id='device-code';input.name='code';input.value=value;input.autocomplete='off';input.autocapitalize='characters';input.spellcheck=false;input.maxLength=20;input.placeholder='ABCD-2345';row.append(input);
  const body=[steps(1),label,row];if(message){const note=status(message);note.id='device-code-error';input.setAttribute('aria-invalid','true');input.setAttribute('aria-describedby','device-code-error');body.push(note);}
  const submit=button(t('Continue','Continue'),'primary');submit.type='submit';
  render(form,body,[grow(),link(t('回到 Sage Store','Back to Sage Store'),page('store')),submit],{focus:false,label:t('核对码','Check code')});
  form.addEventListener('submit',event=>{event.preventDefault();if(busy)return;if(!normalize(input.value)){renderEntry(input.value,messages.DEVICE_CODE_INVALID);return;}lookup(input.value,true);});
  if(focus)input.focus();
 }
 function renderEnded(value,message,focus=true){
  stopTimer();lead.textContent=t('链接已带上码, 只需核对.','The link already filled in the code; just check it.');
  const body=[steps(1)];if(value)body.push(codeBoxes(value,true));body.push(status(message));
  render(el('div'),body,[grow(),link(t('回到 Sage Store','Back to Sage Store'),page('store'))],{focus,label:t('核对码','Check code')});
 }
 const renderExpired=(value,focus=true)=>renderEnded(value,messages.DEVICE_CODE_EXPIRED,focus);

 async function lookup(raw,fromEntry=false){
  busy=true;
  try{
   const data=await api('/api/store/device?code='+encodeURIComponent(raw));
   if(typeof data.user_code!=='string'||typeof data.client_name!=='string'||!Number.isFinite(Date.parse(data.expires_at))||!Array.isArray(data.accounts))throw Error('INVALID_RESPONSE');
   grant=data;accounts=data.accounts.filter(item=>item&&typeof item.id==='string'&&typeof item.name==='string');chosen=null;accountData=null;draft=null;
   setCode(grant.user_code);renderCheck(fromEntry);
  }catch(error){
   if(error.message==='AUTH_REQUIRED')return;
   if(error.message==='DEVICE_CODE_EXPIRED')renderExpired(raw,fromEntry);
   else if(error.message==='DEVICE_CODE_USED')renderEnded(raw,messages.DEVICE_CODE_USED,fromEntry);
   else renderEntry(pretty(raw),failed(error));
  }finally{busy=false;}
 }

 function renderCheck(focus=true){
  lead.textContent=t('链接已带上码, 只需核对.','The link already filled in the code; just check it.');
  const quote=el('dl','store-quote store-mt'),left=el('dd','',remainingText());left.id='device-left';
  quote.append(el('dt','',t('发起的Tools','Tool')),el('dd','',grant.client_name),el('dt','',t('码有效期','Code valid')),left);
  const note=el('div');
  const cancel=button(t('取消','Cancel'),'secondary',async()=>{
   if(busy)return;busy=true;cancel.disabled=next.disabled=true;
   try{await api('/api/store/device/deny','POST',{code:grant.user_code});renderCancelled();}
   catch(error){if(error.message==='AUTH_REQUIRED')return;if(error.message==='DEVICE_CODE_EXPIRED')renderExpired(grant.user_code);else if(error.message==='DEVICE_CODE_USED')renderEnded(grant.user_code,messages.DEVICE_CODE_USED);else note.replaceChildren(status(failed(error)));}
   finally{busy=false;if(cancel.isConnected)cancel.disabled=next.disabled=false;}
  });
  const next=button(t('码一致, Continue','Codes match, continue'),'primary',()=>renderAccount());
  render(el('div'),[steps(1),el('p','store-center',t('请核对: You的 AI Tools屏幕上显示的是','Check that your AI tool shows this code')),codeBoxes(grant.user_code),quote,el('p','store-small store-mt',t('码不一致时不要Continue, Close此页即可.','If the codes differ, do not continue; just close this page.')),note],[grow(),cancel,next],{focus,label:t('核对码','Check code')});
  startTimer();
 }
 function renderCancelled(){
  stopTimer();lead.textContent=checkedLead();
  const done=el('div','store-done'),icon=el('img','ui-icon');icon.src='icons/info-circle.svg';icon.alt='';icon.width=22;icon.height=22;const title=el('h2','',t('已取消Authorization','Authorization cancelled'));title.tabIndex=-1;
  done.append(icon,title,el('p','',t('AI Tools不会拿到 Key, 可以Close此页.','The AI tool will not get a key. You can close this page.')));
  render(el('div'),[done],[grow(),link(t('回到 Sage Store','Back to Sage Store'),page('store'))],{focus:false});title.focus();
 }

 function accountDetail(item){
  if(item.role==='owner')return item.balance!==null&&item.balance!==undefined&&Number.isFinite(Number(item.balance))?t(`所有者 · 余额 ${fmt(item.balance)} credits`,`Owner · balance ${fmt(item.balance)} credits`):t('所有者','Owner');
  const role=item.role==='billing_admin'?t('管理员','Administrator'):t('成员','Member');
  return item.kind==='business'?t(`${role} · Key 从企业共享 credits 扣`,`${role} · keys use shared business credits`):role;
 }
 function notOwnerText(item){return item.role==='billing_admin'?t('You在这个Account是管理员.请让Account所有者确认这次Authorization.','You are an administrator of this account. Ask the account owner to confirm this authorization.'):t('You在这个Account是成员.请让Account所有者确认这次Authorization.','You are a member of this account. Ask the account owner to confirm this authorization.');}
 function renderAccount(message='',focus=true){
  lead.textContent=checkedLead();
  if(!accounts.some(item=>item.id===chosen))chosen=(accounts.find(item=>item.role==='owner')||accounts[0]||{}).id||null;
  const field=el('fieldset','store-field');field.style.marginTop='0';field.append(el('legend','',t(`把 ${grant.client_name} 接到哪个Account`,`Which account should ${grant.client_name} use`)));
  const options=el('div','store-opts is-col'),note=el('div');
  for(const item of accounts){
   const option=el('label','store-opt store-acct'),input=el('input');input.type='radio';input.name='account';input.value=item.id;input.checked=item.id===chosen;
   const mark=el('i');mark.setAttribute('aria-hidden','true');const text=el('span');text.append(el('b','',`${item.name} · ${kind(item.kind)}`),el('small','',accountDetail(item)));
   option.append(input,mark,text);options.append(option);input.addEventListener('change',()=>{chosen=item.id;update();});
  }
  field.append(options);if(!accounts.length)field.append(status(t('You还没有可用的Account.','You have no account to use.'),'is-warn','status'));
  const next=button(t('Continue','Continue'),'primary',()=>loadAccount(next,note));
  function update(){const item=accounts.find(entry=>entry.id===chosen);next.disabled=!item||item.role!=='owner';note.replaceChildren();if(item&&item.role!=='owner')note.append(status(notOwnerText(item),'is-warn'));else if(message){note.append(status(message));message='';}}
  update();
  render(el('div'),[steps(2),field,note,el('p','store-small store-mt',t('只有Account所有者能确认Authorization.这把 Key 的花费记到所选Account.','Only the account owner can confirm. This key’s spending is charged to the chosen account.'))],[grow(),button(t('上一步','Back'),'secondary',()=>renderCheck()),next],{focus,label:t('选Account','Choose account')});
 }
 async function loadAccount(next,note){
  if(busy)return;busy=true;next.disabled=true;
  try{
   const data=await api('/api/store/device/account?code='+encodeURIComponent(grant.user_code)+'&account_id='+encodeURIComponent(chosen));
   if(!Array.isArray(data.keys)||!Number.isSafeInteger(data.count)||!data.budget||!Array.isArray(data.workflows))throw Error('INVALID_RESPONSE');
   if(!draft||draft.account!==chosen)draft={account:chosen,mode:'new',replace:null,name:grant.client_name,workflows:[],monthly:'500',run:'100',validity:90};
   accountData=data;renderKey();
  }catch(error){
   if(error.message==='AUTH_REQUIRED')return;
   if(error.message==='DEVICE_CODE_EXPIRED')renderExpired(grant.user_code);else if(error.message==='DEVICE_CODE_USED')renderEnded(grant.user_code,messages.DEVICE_CODE_USED);
   else{note.replaceChildren(status(failed(error)));next.disabled=false;}
  }finally{busy=false;}
 }

 function field(labelText,input,required=true){
  const box=el('div','store-field'),label=el('label','',labelText),control=input.matches('input,select,textarea')?input:input.querySelector('input,select,textarea');label.htmlFor=control.id;if(required)label.append(el('small','',t('（Required）','(required)')));box.append(label,input);return box;
 }
 function unitInput(id,value,name){const wrap=el('span','store-unit'),input=el('input','store-input');input.id=id;input.name=name;input.value=value;input.inputMode='numeric';input.autocomplete='off';input.required=true;const unit=el('i','','credits');unit.setAttribute('aria-hidden','true');wrap.append(input,unit);return [wrap,input];}
 function choice(type,name,value,label,checked,disabled=false,chip=''){
  const option=el('label','store-opt'+(type==='checkbox'?' sq':'')),input=el('input');input.type=type;input.name=name;input.value=value;input.checked=checked;input.disabled=disabled;const mark=el('i');mark.setAttribute('aria-hidden','true');option.append(input,mark,label);
  if(chip){option.append(' ',el('span','store-chip',chip));}return [option,input];
 }
 function credits(value){const text=String(value).replace(/[\s,, ]/g,'');if(!/^\d+$/.test(text))return null;const number=Number(text);return number>=1&&number<=MAX_CREDITS?number:null;}
 function renderKey(message=''){
  lead.textContent=checkedLead();
  const account=accounts.find(item=>item.id===chosen),data=accountData,replaceable=data.keys.filter(key=>key.status!=='rotating');
  if(!replaceable.length)draft.mode='new';
  const form=el('form');form.noValidate=true;const body=[steps(3)];
  if(data.count>0){
   const exist=el('div','store-exist'),head=el('div','store-exist__head');head.append(el('b','',t(`这个Account已有 ${data.count} 把 Key`,`This account has ${data.count} keys`)),el('small','',t(`上限 ${data.limit} 把`,`Limit ${data.limit}`)));exist.append(head);
   for(const key of data.keys.slice(0,3)){const row=el('div');row.append(el('span','',key.name),el('code','store-mono',key.display),el('small','',key.last_used_at?t(`最后使用 ${shortTime(key.last_used_at)}`,`Last used ${shortTime(key.last_used_at)}`):t('还没有调用','Not used yet')));exist.append(row);}
   if(data.count>3)exist.append(link(t(`查看全部 ${data.count} 把`,`View all ${data.count}`),page('profile')+'#api-keys','store-fold'));
   body.push(exist);
  }
  const mode=el('fieldset','store-field');mode.append(el('legend','',t('这次Authorization','This authorization')));const modes=el('div','store-opts is-col');
  const [fresh,freshInput]=choice('radio','mode','new',t(`为 ${grant.client_name} 新建一把 Key`,`Create a new key for ${grant.client_name}`),draft.mode==='new');modes.append(fresh);
  let replaceSelect=null;
  if(replaceable.length){const [swap]=choice('radio','mode','replace',t('替换其中一把（同一个Tools重装时用；旧 Key 24 小时后失效）','Replace one of them (for a reinstalled tool; the old key stops working after 24 hours)'),draft.mode==='replace');modes.append(swap);}
  mode.append(modes);body.push(mode);
  if(draft.mode==='replace'){
   replaceSelect=el('select','store-input');replaceSelect.id='k-replace';replaceSelect.name='replace';
   for(const key of replaceable){const option=el('option','',`${key.name} · ${key.display}`);option.value=key.id;replaceSelect.append(option);}
   if(replaceable.some(key=>key.id===draft.replace))replaceSelect.value=draft.replace;draft.replace=replaceSelect.value;
   replaceSelect.addEventListener('change',()=>{draft.replace=replaceSelect.value;summary();});body.push(field(t('要替换的 Key','Key to replace'),replaceSelect,false));
  }
  mode.addEventListener('change',event=>{if(event.target.name!=='mode')return;draft.mode=event.target.value;renderKey().querySelector(`input[name=mode][value=${draft.mode}]`)?.focus();});
  const name=el('input','store-input');name.id='k-name';name.name='name';name.value=draft.name;name.maxLength=60;name.required=true;name.autocomplete='off';name.addEventListener('input',()=>{draft.name=name.value;summary();});
  body.push(field(t('Key 名称 ','Key name '),name));
  const flows=el('fieldset','store-field');flows.append(el('legend','',t('可用工作流','Workflows')));const flowOptions=el('div','store-opts');
  for(const item of data.workflows){const listed=item.status==='listed';const [option,input]=choice('checkbox','workflow',item.slug,en?item.name_en:item.name_zh,listed&&draft.workflows.includes(item.slug),!listed,listed?'':t('In preparation','In preparation'));if(!listed)option.setAttribute('aria-disabled','true');input.addEventListener('change',()=>{draft.workflows=[...flowOptions.querySelectorAll('input:checked')].map(box=>box.value);});flowOptions.append(option);}
  flows.append(flowOptions);body.push(flows);
  const knowledge=el('fieldset','store-field');knowledge.append(el('legend','',t('可读Business knowledge','Company knowledge bases')));const knowledgeOptions=el('div','store-opts');const [kb]=choice('checkbox','knowledge','',t('选择Business knowledge','Choose knowledge bases'),false,true,t('即将支持','Coming soon'));kb.setAttribute('aria-disabled','true');knowledgeOptions.append(kb);knowledge.append(knowledgeOptions);body.push(knowledge);
  const grid=el('div','store-grid2');
  const [monthWrap,month]=unitInput('k-month',draft.monthly,'monthly_budget'),[runWrap,run]=unitInput('k-run',draft.run,'per_run_cap');
  const monthField=field(t('月度预算 ','Monthly budget '),monthWrap),runField=field(t('单次上限 ','Per-run limit '),runWrap);
  if(data.budget.monthly_budget!==null&&data.budget.remaining!==null){const hint=el('small','store-hint',t(`Account本月总预算还剩 ${fmt(data.budget.remaining)} credits`,`The account has ${fmt(data.budget.remaining)} credits left in this month’s total budget`));hint.id='k-month-hint';month.setAttribute('aria-describedby','k-month-hint');monthField.append(hint);}
  const runHint=el('small','store-hint',t('超出时需要You在网页确认','Above this you confirm on the web'));runHint.id='k-run-hint';run.setAttribute('aria-describedby','k-run-hint');runField.append(runHint);
  month.addEventListener('input',()=>{draft.monthly=month.value;});run.addEventListener('input',()=>{draft.run=run.value;});
  grid.append(monthField,runField);body.push(grid);
  const validity=el('fieldset','store-field');validity.append(el('legend','',t('有效期','Valid for')));const validityOptions=el('div','store-opts');
  for(const [days,label] of [[90,t('90 天','90 days')],[180,t('180 天','180 days')],[365,t('1 年','1 year')]]){const [option,input]=choice('radio','validity',String(days),label,draft.validity===days);input.addEventListener('change',()=>{draft.validity=days;});validityOptions.append(option);}
  validity.append(validityOptions);body.push(validity);
  const blocked=data.at_limit&&draft.mode==='new',note=el('div');
  if(blocked){const text=el('span','',messages.KEY_LIMIT_REACHED+' ');text.append(link(t('前往 API Key','Go to API keys'),page('profile')+'#api-keys','acct-link'));note.append(status(text,'is-warn','status'));}
  if(message)note.append(status(message));
  body.push(note);
  const summaryText=grow(),submit=button(t('确认Authorization','Authorize'),'primary');submit.type='submit';submit.disabled=blocked;
  function summary(){const owner=`${account.name} · ${kind(account.kind)}`,keyName=name.value.trim()||grant.client_name,old=replaceable.find(key=>key.id===draft.replace);summaryText.textContent=draft.mode==='replace'&&old?t(`本次Authorization: 新建 Key「${keyName}」, 替换「${old.name}」· ${owner}`,`This authorization: new key “${keyName}”, replacing “${old.name}” · ${owner}`):t(`本次Authorization: 新建 Key「${keyName}」· ${owner}`,`This authorization: new key “${keyName}” · ${owner}`);}
  summary();
  render(form,body,[summaryText,button(t('上一步','Back'),'secondary',()=>renderAccount()),submit],{focus:false,label:t('设置 Key','Set up key')});
  form.addEventListener('submit',event=>{event.preventDefault();if(busy||submit.disabled)return;
   for(const input of [name,month,run])input.removeAttribute('aria-invalid');
   const fail=(input,text)=>{input.setAttribute('aria-invalid','true');note.replaceChildren(status(text));input.focus();};
   const keyName=name.value.trim(),monthly=credits(month.value),cap=credits(run.value);
   if(!keyName)return fail(name,t('请填写 Key 名称.','Enter a key name.'));
   if(monthly===null)return fail(month,t('请填 1 到 10,000,000 之间的整数.','Enter a whole number from 1 to 10,000,000.'));
   if(cap===null)return fail(run,t('请填 1 到 10,000,000 之间的整数.','Enter a whole number from 1 to 10,000,000.'));
   if(cap>monthly)return fail(run,t('单次上限不能超过月度预算.','The per-run limit cannot exceed the monthly budget.'));
   confirm({code:grant.user_code,account_id:chosen,replace_key_id:draft.mode==='replace'?draft.replace:null,name:keyName,workflows:draft.workflows.filter(slug=>data.workflows.some(item=>item.slug===slug&&item.status==='listed')),monthly_budget:monthly,per_run_cap:cap,validity_days:draft.validity},submit);
  });
  return form;
 }
 async function confirm(body,submit){
  busy=true;submit.disabled=true;
  try{const result=await api('/api/store/device/confirm','POST',body);if(!result.item||!result.account)throw Error('INVALID_RESPONSE');renderDone(result);}
  catch(error){
   if(error.message==='AUTH_REQUIRED')return;
   busy=false;
   if(error.message==='DEVICE_CODE_EXPIRED')return renderExpired(grant.user_code);
   if(error.message==='DEVICE_CODE_USED')return renderEnded(grant.user_code,messages.DEVICE_CODE_USED);
   if(error.message==='OWNER_REQUIRED'||error.message==='FORBIDDEN')return renderAccount(failed(error));
   if(error.message==='KEY_LIMIT_REACHED'){accountData.at_limit=true;renderKey();return;}
   if(error.message==='KEY_NOT_FOUND'){try{accountData=await api('/api/store/device/account?code='+encodeURIComponent(grant.user_code)+'&account_id='+encodeURIComponent(chosen));}catch(_){}renderKey(failed(error));return;}
   const form=renderKey(failed(error));form.querySelector('[role=alert]')?.scrollIntoView({block:'nearest'});
  }finally{busy=false;}
 }
 function renderDone(result){
  stopTimer();lead.textContent=checkedLead();
  const item=result.item,names=new Map((accountData?.workflows||[]).map(entry=>[entry.slug,en?entry.name_en:entry.name_zh]));
  const done=el('div','store-done'),icon=el('img','ui-icon');icon.src='icons/check2.svg';icon.alt='';icon.width=22;icon.height=22;const title=el('h2','',t(`已Authorization, 回到 ${grant.client_name} Continue`,`Authorized. Go back to ${grant.client_name} to continue`));title.tabIndex=-1;
  done.append(icon,title,el('p','',t(`${grant.client_name} 已拿到自己的 Key, 可以Close此页.`,`${grant.client_name} has its own key now. You can close this page.`)));
  const quote=el('dl','store-quote'),keyCell=el('dd','',item.name+' · ');keyCell.append(el('code','store-mono',item.display));
  const flows=(item.workflows||[]).map(slug=>names.get(slug)||slug);
  quote.append(el('dt','',t('Key 名称','Key name')),keyCell,el('dt','',t('Account','Account')),el('dd','',`${result.account.name} · ${kind(result.account.kind)}`),el('dt','',t('可用工作流','Workflows')),el('dd','',flows.length?flows.join(t(', ',', ')):t('无','None')),el('dt','',t('预算','Budgets')),el('dd','',t(`每月 ${fmt(item.monthly_budget)} credits · 单次最多 ${fmt(item.per_run_cap)} credits`,`${fmt(item.monthly_budget)} credits a month · up to ${fmt(item.per_run_cap)} credits a run`)),el('dt','',t('有效期至','Valid until')),el('dd','',longDate(item.expires_at)));
  if(result.replaced){const cell=el('dd','',result.replaced.name+' · ');cell.append(el('code','store-mono',result.replaced.display),el('small','',t('24 小时后失效','Stops working in 24 hours')));quote.append(el('dt','',t('替换的 Key','Replaced key')),cell);}
  render(el('div'),[done,quote],[grow(t('范围和预算可以随时在 API Key 里改','Change scope and budgets any time in API keys')),link(t('管理 API Key','Manage API keys'),page('profile')+'#api-keys')],{focus:false});
  title.focus();
 }

 async function start(){
  try{const response=await fetch('/api/auth/session',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(10000)});if(!response.ok)throw Error('SESSION_UNAVAILABLE');session=await response.json();}
  catch(_){const retry=button(t('重新读取','Retry'),'secondary',start);render(el('div'),[status(t('暂时无法确认Log in状态, 请重试.','We could not check your sign-in. Try again.'))],[grow(),retry],{focus:false});return;}
  if(!session.authenticated){login();return;}
  if(!session.csrf_token){render(el('div'),[status(t('暂时无法确认Log in状态, 请重试.','We could not check your sign-in. Try again.'))],[grow(),button(t('重新读取','Retry'),'secondary',start)],{focus:false});return;}
  const raw=new URLSearchParams(location.search).get('code');
  if(!raw||!normalize(raw)){renderEntry('','',false);return;}
  await lookup(raw);
 }
 addEventListener('pagehide',stopTimer);
 start();
})();
