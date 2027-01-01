/* 和本地服务 server.py 打交道：存数据、看文件、调用 AI。app.js 通过 use('db'|'desktop'|'sample') 拿到它们。 */
const TOKEN=document.querySelector('meta[name=token]').content;
async function api(path,body,raw){
 let r;try{r=await fetch('/api/'+path,{method:body===undefined?'GET':'POST',headers:{'X-Token':TOKEN,...(body===undefined?{}:{'Content-Type':'application/json'})},body:body===undefined?undefined:JSON.stringify(body)})}
 catch{throw Object.assign(Error('本地服务已停止，请重新启动应用'),{code:'offline'})}
 if(!r.ok){const e=await r.json().catch(()=>({}));throw Object.assign(Error(e.error||'操作失败'),{code:e.code||'error'})}
 return raw?r:r.json()}
if(window.Desk)document.documentElement.classList.add('desk');
/* Mac 上快捷键用 ⌘，回收站叫废纸篓 */
const MAC=/^Mac/.test(navigator.platform),keyT=s=>MAC?s.replace(/Ctrl ?\+ ?Alt ?\+ ?/g,'⌥⌘').replace(/Ctrl( ?\+ ?| )/g,'⌘').replace(/回收站/g,'废纸篓'):s;
if(MAC){document.documentElement.classList.add('mac');for(const e of document.querySelectorAll('[title*=Ctrl]'))e.title=keyT(e.title);for(const e of document.querySelectorAll('kbd'))e.textContent=keyT(e.textContent)}
const Local={ai:'checking',port:null};

/* ---------- 数据 ---------- */
let dbReady=null;
function openDb(){return dbReady??=(async()=>{
 const M=await api('db'),subs=[],copy=x=>JSON.parse(JSON.stringify(x)),snap=p=>({id:p.slice(p.indexOf('/')+1),exists:p in M,data:()=>copy(M[p])}),fire=c=>subs.forEach(([k,f])=>k===c&&f());
 const got=({path,data})=>{if(data)M[path]=data;else delete M[path];fire(path.split('/')[0])};
 const ev=new EventSource('/api/events?token='+encodeURIComponent(TOKEN));let lost=false;
 ev.onmessage=e=>{const m=JSON.parse(e.data);m.path.startsWith('event/')?Local.onevent?.(m.path):got(m)};                 // 开了两个窗口时保持一致
 ev.onerror=()=>{if(lost)return;lost=true;ev.close();Local.onlost?.();
  setInterval(()=>fetch('/api/ping').then(r=>r.ok&&location.reload()).catch(()=>{}),3000)};   // 服务重新启动后自动刷新
 const send=async(op,path,data)=>got(await api('db',{op,path,data}));
 return{batch:async l=>{if(!l.length)return;await api('db',{op:'batch',items:l});l.forEach(([path,data])=>got({path,data}))},collection:c=>{let n=1e9,by=null,dir=1;const q={limit:k=>(n=k,q),orderBy:(f,d)=>(by=f,dir=d==='desc'?-1:1,q),onSnapshot:f=>{const r=()=>{let d=Object.keys(M).filter(p=>p.startsWith(c+'/')).map(snap);if(by){const v=new Map(d.map(x=>[x,String(x.data()[by]??'')]));d.sort((a,b)=>v.get(a).localeCompare(v.get(b))*dir)}f({docs:d.slice(0,n),metadata:{fromCache:false}})};subs.push([c,r]);r()}};return q},
  doc:p=>({set:d=>send('set',p,d),update:d=>send('update',p,d),delete:()=>send('delete',p),onSnapshot:f=>{const r=()=>f({...snap(p),metadata:{fromCache:false}});subs.push([p.split('/')[0],r]);r()}})}})()}

/* ---------- 电脑 ---------- */
const desktop={
 permissions:{state:async n=>n==='notifications'?(window.Notification?.permission==='granted'?'granted':'prompt'):'granted',
  request:async()=>{if(window.Notification?.permission==='default')Notification.requestPermission().catch(()=>{});return{'full-access':'granted'}}},
 repo:d=>api('repo?dir='+encodeURIComponent(d)),git:(op,b)=>api('git',{op,...b}),
 fs:{scan:()=>api('scan'),git:d=>api('git?dir='+encodeURIComponent(d)),comments:p=>api('comments?path='+encodeURIComponent(p)),readFile:async p=>new Uint8Array(await(await api('read?path='+encodeURIComponent(p),undefined,true)).arrayBuffer())},
 open:(path,how='',w='')=>api('open',{path,how,w}),fview:(path,w='',sheet=0)=>api(`fview?w=${w}&sheet=${sheet}&path=`+encodeURIComponent(path)),fraw:async(path,w='')=>new Uint8Array(await(await api(`fraw?w=${w}&path=`+encodeURIComponent(path),undefined,true)).arrayBuffer()),fsave:b=>api('fsave',b),fnew:b=>api('fnew',b),frename:b=>api('frename',b),ftrash:b=>api('ftrash',b),report:(name,text)=>api('report',{name,text}),dataFolder:()=>api('data',{}),login:v=>api('login',{v}),
 marks:k=>api('marks?key='+k),pdf:async k=>new Uint8Array(await(await api('pdf?key='+k,undefined,true)).arrayBuffer()),quotes:(key,q)=>api('quotes',{key,q}),sync:()=>api('sync'),zotero:()=>api('zotero'),zimport:b=>api('zimport',b),ztag:b=>api('ztag',b),vault:()=>api('vault'),note:async p=>(await api('note?path='+encodeURIComponent(p))),pdfApps:()=>api('pdfapps'),paper:(key,how,page)=>api('paper',{key,how,page}),openNote:path=>api('opennote',{path}),logDir:b=>api('logdir',b),newNote:(kind,name,text,more)=>api('newnote',{kind,name,text,...more}),
 upload:async(name,data)=>{let r;try{r=await fetch('/api/upload?name='+encodeURIComponent(name),{method:'POST',headers:{'X-Token':TOKEN},body:data})}catch{throw Error('上传失败，请重试')}const j=await r.json().catch(()=>({}));if(!r.ok)throw Error(j.error||'上传失败');return j},upText:(id,text)=>text===undefined?api('uptext?id='+id):api('uptext',{id,text}),upOpen:id=>api('upopen',{id}),aiModel:()=>api('aimodel'),usage:()=>api('usage'),weather:q=>api('weather?'+new URLSearchParams(q)),
 thesis:()=>api('thesis'),tnote:p=>api('tnote?path='+encodeURIComponent(p)),topen:path=>api('topen',{path}),tedit:b=>api('tedit',b),track:b=>api('track',b),trackLog:(id,skip=0)=>api('tracklog?id='+encodeURIComponent(id)+'&skip='+skip),toutline:b=>api('toutline',b),tshelf:b=>api('tshelf',b),ttoc:text=>api('ttoc',{text}),tlit:(k,l)=>api('tlit',{k,l}),tfig:b=>api('tfig',b),rawnote:(w,p)=>api('rawnote?w='+w+'&path='+encodeURIComponent(p)),savenote:b=>api('savenote',b),delNote:b=>api('delnote',b),help:()=>api('help'),helpOpen:()=>api('helpopen',{}),
 notification:{show:async({body})=>{const n=new Notification(document.title,{body,icon:'/icon.png'});n.onclick=()=>window.focus()}}};

/* ---------- AI（连接了任意一种服务后才有） ---------- */
async function askClaude(input,{onText,onStep,onModel,signal,tools,web,pics,use='chat',conn='',model='',effort=''}={}){
 const prompt=typeof input==='string'?input:input.map((m,i)=>i===0?m.content+'\n\n【对话】':(m.role==='user'?'用户：':'你：')+m.content).join('\n')+'\n\n请只回答用户最后这句话问的，答完就停。';
 let text='',r,used='';const fail=(m,code)=>Object.assign(Error(m),{code,text});
 try{r=await fetch('/api/ai',{method:'POST',signal,headers:{'X-Token':TOKEN,'Content-Type':'application/json'},body:JSON.stringify({prompt,tools:!!tools,web:!!web,pics,use,conn,model,effort})});
  if(!r.ok){const e=await r.json().catch(()=>({}));throw fail(e.error||'操作失败',e.code)}
  const rd=r.body.pipeThrough(new TextDecoderStream()).getReader();let buf='';
  for(;;){const{done,value}=await rd.read();if(done)break;buf+=value;const l=buf.split('\n');buf=l.pop();
   for(const x of l){if(!x)continue;const m=JSON.parse(x);if(m.error)throw fail(m.error,m.code);if(m.done!=null)return{text:m.done,truncated:false,model:used};if(m.model!=null){used=m.model;onModel?.(used)}if(m.step)onStep?.(m);if(m.usage)Local.onusage?.(m.usage);if(m.text!=null){text=m.text;onText?.({text})}}}
  throw fail('AI 已中断','ai')}
 catch(e){if(e.name==='AbortError')throw fail('停了','cancelled');if(e.code===undefined)throw fail('本地服务已停止','offline');throw e}}
askClaude.json=async(q,o)=>{const t=(await askClaude(q,o)).text,a=t.search(/[[{]/),b=Math.max(t.lastIndexOf('}'),t.lastIndexOf(']'));try{return JSON.parse(t.slice(a,b+1))}catch{throw Object.assign(Error('AI 回答不完整，请重试'),{code:'invalid_json'})}};
Local.check=async()=>{Local.ai='checking';try{Local.data=await api('ai?full=1');Local.ai=Local.data.state}catch{Local.ai='missing'}return Local.ai==='ok'?askClaude:null};
const use=n=>n==='db'?openDb():n==='desktop'?desktop:Local.check();
