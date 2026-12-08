(() => {
 'use strict';
 const root=document.getElementById('store-confirm');if(!root)return;
 const en=document.documentElement.lang==='en',t=(zh,english)=>en?english:zh;
 const page=name=>name+(en?'-en':'')+'.html';
 const el=(tag,className,text)=>{const node=document.createElement(tag);if(className)node.className=className;if(text!==undefined)node.textContent=text;return node;};
 const fmt=value=>Number(value||0).toLocaleString(en?'en-US':'zh-CN',{maximumFractionDigits:2});
 const CATEGORIES={'吸奶器':'Breast pumps','婴幼儿':'Baby products','家纺':'Home textiles','家居':'Home goods','喂养':'Feeding','服纺':'Apparel','护肤':'Skincare','孕产':'Maternity','快消':'FMCG'};
 const NAMES={'content-review':['工业级内容审核','Industrial-grade content review']};
 const messages={
  QUOTE_NOT_FOUND:t('没有找到这笔报价.如果You有多个Account, 请先切换到 AI Tools所用 Key 所在的Account.','We couldn’t find this quote. If you have several accounts, switch to the account that owns the AI tool’s key.'),
  QUOTE_PROCESSED:t('这笔报价已处理.','This quote has already been handled.'),
  QUOTE_EXPIRED:t('报价已过期, 请回到 AI Tools重新发起.','The quote expired. Start again from the AI tool.'),
  FORBIDDEN:t('请让Account所有者或计费管理员确认.','Ask the account owner or a billing administrator to confirm.'),
  ACCOUNT_CHANGED:t('当前Account已改变, 请刷新确认后重新操作.','Your current account changed. Refresh and try again.'),
  RATE_LIMITED:t('操作太频繁, 请稍后再试.','Too many requests. Try again later.')
 };
 const failed=error=>messages[error.message]||t('操作未完成, 请重试.','That did not go through. Try again.');
 const panel=document.getElementById('store-confirm-panel'),lead=document.getElementById('store-confirm-lead');
 let session=null,quote=null,role='',tick=null,busy=false;
 const login=()=>location.replace(page('auth')+'?return='+encodeURIComponent(location.pathname+location.search));
 async function api(path,method='GET'){
  const options={method,credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(15000)};
  if(session?.active_account_id)options.headers['X-Billing-Account']=session.active_account_id;
  if(method!=='GET'){options.headers['Content-Type']='application/json';options.headers['X-CSRFToken']=session.csrf_token;options.body='{}';}
  const response=await fetch(path,options),result=await response.json().catch(()=>null);
  if(response.status===401){login();throw Error('AUTH_REQUIRED');}
  if(!response.ok)throw Error(result?.error?.code||'REQUEST_FAILED');
  if(!result||typeof result!=='object')throw Error('INVALID_RESPONSE');
  return result;
 }
 function status(text,tone='',live='status'){const box=el('div','store-status store-mt'+(tone?' '+tone:''));box.setAttribute('role',live);const icon=el('img','ui-icon');icon.src='icons/info-circle.svg';icon.alt='';icon.width=16;icon.height=16;const span=el('span');span.append(text);box.append(icon,span);return box;}
 function button(label,className,action){const node=el('button','button '+className,label);node.type='button';node.addEventListener('click',()=>action(node));return node;}
 function link(label,href,className='button secondary'){const node=el('a',className,label);node.href=href;return node;}
 function render(body,foot,focus=false){const content=el('div','store-panel__body'),bottom=el('div','store-panel__foot');content.append(...body);bottom.append(...foot);panel.replaceChildren(content,bottom);if(focus)panel.focus();}
 const client=()=>quote.key?.client_name||quote.key?.name||t('AI Tools','the AI tool');
 const leftText=()=>{const ms=Math.max(0,Date.parse(quote.expires_at)-Date.now()),m=Math.floor(ms/60000),s=Math.floor(ms%60000/1000);return t(`报价还剩 ${m} 分 ${s} 秒.确认后 ${client()} 会开始运行；拒绝后这笔报价作废.`,`${m} min ${s} s left on this quote. Once you confirm, ${client()} starts the run; if you reject it, the quote is void.`);};
 const runsLink=()=>link(t('查看运行记录','View runs'),page('profile')+'#runs');
 function renderQuote(message='',focus=false){
  clearInterval(tick);
  lead.textContent=t(`报价编号 ${quote.quote_id} · 由You的 AI Tools发起`,`Quote ${quote.quote_id} · Started by your AI tool`);
  const list=el('dl','store-quote'),row=(term,value,small)=>{const dd=el('dd');dd.append(...value);if(small)dd.append(small);list.append(el('dt','',term),dd);};
  const key=quote.key||{},keyCode=el('code','store-mono',key.display||'');
  row(t('发起方','Started by'),[t(`外部 · ${client()} · `,`External · ${client()} · `),keyCode]);
  row(t('工作流','Workflow'),[(NAMES[quote.workflow]||[quote.workflow,quote.workflow])[en?1:0]]);
  row(t('输入','Input'),[t(`${quote.units} 张图 · 品类: ${quote.category}`,`${quote.units} ${quote.units===1?'image':'images'} · Category: ${CATEGORIES[quote.category]||quote.category}`)]);
  row(t('依据的Knowledge','Knowledge used'),[t('平台通用规范','Platform general standard')],el('small','',t('未挂载Enterprise knowledge','No company knowledge attached')));
  row(t('费用','Cost'),[quote.summary],key.per_run_cap!==undefined?el('small','',t(`这把 Key 单次上限 ${fmt(key.per_run_cap)} credits；本月已用 ${fmt(key.month_used)} / ${fmt(key.monthly_budget)} credits`,`This key’s per-run limit is ${fmt(key.per_run_cap)} credits; ${fmt(key.month_used)} / ${fmt(key.monthly_budget)} credits used this month`)):null);
  const balance=el('small'),go=link(t('查看余额与充值','View balance and top up'),page('billing')+'#credits','store-balance-link'),chev=el('img');chev.src='icons/chevron-right.svg';chev.alt='';go.append(chev);balance.append(go);
  row('credits',[t(`可用 ${fmt(quote.funding?.available)} credits · 交付合格才扣, 交付后 3 天内可申诉`,`${fmt(quote.funding?.available)} credits available · charged only for qualified results; appeal within 3 days of delivery`)],balance);
  const body=[list],expired=quote.expired||Date.parse(quote.expires_at)<=Date.now();
  let foot;
  if(quote.processed){
   body.push(status(quote.decision==='rejected'?t('这笔报价已处理: 已拒绝, 报价作废.','This quote has been handled: it was rejected and is void.'):t(`这笔报价已处理: 已确认, ${client()} 会用它开始运行.`,`This quote has been handled: it was confirmed and ${client()} will use it to run.`)));
   foot=[el('span','grow'),quote.run_id?link(t('查看这次Operation','View this run'),page('store-run')+'?run='+encodeURIComponent(quote.run_id)):runsLink()];
  }else if(expired){
   body.push(status(t('报价已过期, 请回到 AI Tools重新发起.','The quote expired. Start again from the AI tool.'),'is-warn'));
   foot=[el('span','grow'),runsLink()];
  }else if(!quote.can_decide){
   body.push(status(t('请让Account所有者或计费管理员确认.','Ask the account owner or a billing administrator to confirm.'),'is-warn'));
   foot=[el('span','grow'),runsLink()];
  }else{
   const left=status(leftText());body.push(left);
   if(quote.blocked)body.push(status(t(`当前可用 credits 不够这笔报价（最多需要 ${fmt(quote.max_credits)} credits）.确认后请先充值, ${client()} 才能开始运行.`,`Available credits don’t cover this quote (up to ${fmt(quote.max_credits)} credits). After confirming, top up so ${client()} can start.`),'is-warn'));
   if(message)body.push(status(message,'is-bad','alert'));
   const reject=button(t('拒绝','Reject'),'secondary',node=>decide('reject',node,confirm)),confirm=button(t('确认并Operation','Confirm and run'),'primary',node=>decide('confirm',node,reject));
   foot=[el('span','grow',t(`本次确认: 最多 ${fmt(quote.max_credits)} credits · ${quote.units} 张图 · ${client()}`,`Confirming: up to ${fmt(quote.max_credits)} credits · ${quote.units} ${quote.units===1?'image':'images'} · ${client()}`)),reject,confirm];
   tick=setInterval(()=>{if(Date.parse(quote.expires_at)<=Date.now()){quote.expired=true;renderQuote();return;}left.querySelector('span').textContent=leftText();},1000);
  }
  if(message&&(quote.processed||expired||!quote.can_decide))body.push(status(message,'is-bad','alert'));
  render(body,foot,focus);
 }
 async function decide(action,node,other){
  if(busy)return;busy=true;node.disabled=other.disabled=true;
  try{await api(`/api/store/quotes/${encodeURIComponent(quote.quote_id)}/${action}`,'POST');clearInterval(tick);renderDone(action);}
  catch(error){if(error.message==='AUTH_REQUIRED')return;busy=false;await load(failed(error),true);return;}
  busy=false;
 }
 function renderDone(action){
  const done=el('div','store-done'),icon=el('img','ui-icon');icon.src=action==='confirm'?'icons/check2.svg':'icons/info-circle.svg';icon.alt='';icon.width=22;icon.height=22;
  const title=el('h2','',action==='confirm'?t(`已确认, 回到 ${client()} Continue`,`Confirmed. Go back to ${client()} to continue`):t('已拒绝, 这笔报价作废','Rejected. This quote is void'));title.tabIndex=-1;
  done.append(icon,title,el('p','',action==='confirm'?t(`${client()} 会用这笔报价开始运行, 可以Close此页.`,`${client()} will use this quote to start the run. You can close this page.`):t(`${client()} 不会运行这笔报价, 可以Close此页.`,`${client()} won’t run this quote. You can close this page.`)));
  render([done],[el('span','grow'),runsLink()]);title.focus();
 }
 async function load(message='',focus=false){
  const code=new URLSearchParams(location.search).get('quote')||'';
  if(!/^[A-Za-z0-9]{2,8}$/.test(code)){lead.textContent=t('链接里没有报价编号.','The link has no quote number.');render([status(t('请回到 AI Tools重新打开确认链接.','Open the confirmation link from the AI tool again.'),'is-warn')],[el('span','grow'),runsLink()]);return;}
  try{const data=await api('/api/store/quotes/'+encodeURIComponent(code)+'?lang='+(en?'en':'zh'));quote=data.quote;role=data.role;renderQuote(message,focus);}
  catch(error){if(error.message==='AUTH_REQUIRED')return;lead.textContent=t(`报价编号 ${code.toUpperCase()}`,`Quote ${code.toUpperCase()}`);render([status(failed(error),'is-warn')],[el('span','grow'),runsLink()],focus);}
 }
 async function start(){
  try{const response=await fetch('/api/auth/session',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(10000)});if(!response.ok)throw Error('SESSION_UNAVAILABLE');session=await response.json();}
  catch(_){render([status(t('暂时无法确认Log in状态, 请重试.','We could not check your sign-in. Try again.'),'is-bad','alert')],[el('span','grow'),button(t('重新读取','Retry'),'secondary',start)]);return;}
  if(!session.authenticated){login();return;}
  await load();
 }
 addEventListener('pagehide',()=>clearInterval(tick));
 start();
})();
