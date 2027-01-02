/* 弹窗当作窗口用：拖标题栏移动，拖四边四角缩放，双击标题栏或点右上角按钮最大化。
   大小按窗口的种类记住（本机），位置只在这次打开软件期间记住；双击边缘恢复默认大小。不碰数据。 */
const Win=(()=>{
 const KEY='win',load=()=>{try{return JSON.parse(localStorage.getItem(KEY))||{}}catch{return{}}},size=load(),at={},all=[];
 const keep=()=>{try{localStorage.setItem(KEY,JSON.stringify(size))}catch{}};
 const top0=()=>parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--tb'))||0,small=()=>innerWidth<=760;
 const lim=(v,a,b)=>Math.max(a,Math.min(Math.max(a,b),v));
 const out=(d,e)=>{const r=d.getBoundingClientRect();return e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom};
 /* head：能拖的那一块；kind()：窗口种类；min()：最小宽高；on(最大化)：按钮状态 */
 function add(d,{head,kind,min=()=>[380,260],on=()=>{}}){
  let max=false,k='';const S=d.style;
  const clear=()=>{for(const p of['left','top','right','bottom','width','height','margin','maxWidth','maxHeight'])S[p]='';S.removeProperty('--dh');d.classList.remove('sz','mvd','mxd')};
  /* x、y 没给就居中；h 没给就由内容决定高度 */
  function put(g){const T=top0(),W=innerWidth,H=innerHeight,[mw,mh]=min();clear();if(g.w){g.w=lim(g.w,Math.min(mw,W-16),W-16);S.width=g.w+'px';S.maxWidth='none'}
   if(g.h){g.h=lim(g.h,Math.min(mh,H-T-16),H-T-16);S.height=g.h+'px';S.maxHeight='none';S.setProperty('--dh',g.h+'px');d.classList.add('sz')}
   if(g.x!=null){const w=g.w||d.offsetWidth;S.margin='0';S.right=S.bottom='auto';g.x=lim(g.x,120-w,W-120);g.y=lim(g.y,T,H-48);S.left=g.x+'px';S.top=g.y+'px';if(!g.h)S.maxHeight=Math.max(mh,H-T-16)+'px';d.classList.add('mvd')}
   else if(g.h){S.marginTop=T+Math.max(8,(H-T-g.h)/2)+'px'}}
  const now=()=>({w:size[k]?.w,h:size[k]?.h,...at[k]});
  function show(){k=kind();max=!!size[k]?.max&&!small();if(small())clear();else if(max)full();else{const g=now();if(g.x!=null){const w=g.w||d.offsetWidth,h=g.h||d.offsetHeight;g.x=lim(g.x,8,innerWidth-w-8);g.y=lim(g.y,top0()+4,innerHeight-h-8)}put(g)}on(max)}
  function full(){const T=top0();clear();Object.assign(S,{left:'8px',top:T+8+'px',right:'auto',bottom:'auto',margin:'0',width:innerWidth-16+'px',height:innerHeight-T-16+'px',maxWidth:'none',maxHeight:'none'});S.setProperty('--dh',innerHeight-T-16+'px');d.classList.add('sz','mxd')}
  function toggle(v=!max){if(small())return;max=v;size[k]={...size[k],max};if(!max){delete size[k].max;if(!size[k].w&&!size[k].h)delete size[k]}keep();d.classList.add('wan');setTimeout(()=>d.classList.remove('wan'),220);max?full():put(now());on(max)}
  function reset(){delete size[k];delete at[k];keep();max=false;clear();on(false)}
  /* 按住再拖：move(dx,dy) 每次用起点算；end(动过没有) */
  function track(e,cur,move,end){e.preventDefault();document.activeElement?.closest?.('.smn')&&document.activeElement.blur();const x=e.clientX,y=e.clientY,t=e.currentTarget;let go=false;t.setPointerCapture(e.pointerId);
   const mv=q=>{const a=q.clientX-x,b=q.clientY-y;if(!go&&Math.hypot(a,b)<4)return;if(!go){go=true;document.body.style.cursor=cur;d.classList.add('wmv')}move(a,b,q)},up=()=>{t.removeEventListener('pointermove',mv);t.removeEventListener('pointerup',up);t.removeEventListener('pointercancel',up);document.body.style.cursor='';d.classList.remove('wmv');end(go)};
   t.addEventListener('pointermove',mv);t.addEventListener('pointerup',up);t.addEventListener('pointercancel',up)}
  const inert=e=>e.button||small()||e.target.closest('button,input,textarea,select,a,[role=listbox],.fvmn');
  head.addEventListener('pointerdown',e=>{if(inert(e))return;const r=d.getBoundingClientRect();let g=null,X=r.left,Y=r.top;
   track(e,'grabbing',(a,b,q)=>{if(!g){if(max){toggle(false);const w=d.offsetWidth;X=e.clientX-w*(e.clientX-r.left)/r.width;Y=e.clientY-(e.clientY-r.top)}g={...now(),x:X,y:Y};if(!g.w){g.w=d.offsetWidth;g.auto=1}}g.x=X+a;g.y=Y+b;put(g)},go=>{if(go&&g)at[k]={x:g.x,y:g.y}})});
  head.addEventListener('dblclick',e=>{if(!inert(e))toggle()});
  for(const s of['n','s','e','w','ne','nw','se','sw']){const h=document.createElement('i');h.className='wrz';h.dataset.e=s;h.setAttribute('aria-hidden','true');d.append(h);
   h.addEventListener('pointerdown',e=>{if(e.button||small()||max)return;const r=d.getBoundingClientRect(),[mw,mh]=min(),T=top0(),had=!!(size[k]?.h),ns=/[ns]/.test(s);let g=null;
    track(e,getComputedStyle(h).cursor,(a,b)=>{let x=r.left,y=r.top,w=r.width,z=r.height;
     if(s.includes('e'))w=lim(r.width+a,mw,innerWidth-8-r.left);if(s.includes('s'))z=lim(r.height+b,mh,innerHeight-8-r.top);
     if(s.includes('w')){w=lim(r.width-a,mw,r.right-8);x=r.right-w}if(s.includes('n')){z=lim(r.height-b,mh,r.bottom-T-4);y=r.bottom-z}
     g={x,y,w,...((ns||had)&&{h:z})};put(g)},go=>{if(!go||!g)return;at[k]={x:g.x,y:g.y};size[k]={w:Math.round(g.w),...(g.h&&{h:Math.round(g.h)})};keep()})});
   h.addEventListener('dblclick',e=>{e.stopPropagation();reset()})}
  new MutationObserver(()=>{if(d.open)show()}).observe(d,{attributes:true,attributeFilter:['open']});
  const w={d,toggle,reset,show,sync:()=>{if(d.open&&kind()!==k)show()},get max(){return max}};all.push(w);return w}
 addEventListener('resize',()=>{for(const w of all)if(w.d.open)w.show()});
 /* 点窗口外面才算“外面”：窗口的内边距、在里面按下拖选文字到外面松开，都不算 */
 let dn=null;document.addEventListener('pointerdown',e=>{const t=e.target;dn=t.tagName==='DIALOG'&&out(t,e)?t:null},true);
 document.addEventListener('click',e=>{const t=e.target;if(t.tagName==='DIALOG'&&e.detail&&(dn!==t||!out(t,e)))e.stopImmediatePropagation()},true);
 document.addEventListener('wheel',e=>{const t=e.target;if(t.tagName==='DIALOG'&&t.classList.contains('mvd')&&!e.ctrlKey&&out(t,e))document.getElementById('main').scrollBy(e.deltaX,e.deltaY)},{passive:true});
 const shake=d=>{if(!matchMedia('(prefers-reduced-motion:reduce)').matches)d.animate([0,-7,6,-4,2,0].map(x=>({translate:x+'px 0'})),{duration:300})};
 return{add,shake,out}})();

/* 全局操作：前进后退、右键菜单、多选、快捷键、撤销。A 是 app.js 交出来的东西 */
function Ops(A){
 const $=i=>document.getElementById(i),{MAC}=A,mod=e=>MAC?e.metaKey:e.ctrlKey,dlgOn=()=>$('dlg').open||$('fv').open;
 const typing=(e=document.activeElement)=>!!e?.closest?.('input:not([type=checkbox],[type=radio],[type=button]),textarea,select,[contenteditable=true],.cm-editor');
 const tap=(d,el='button')=>{const b=document.createElement(el);Object.assign(b.dataset,d);b.hidden=true;$('main').append(b);b.click();b.remove()};

 /* ---- 前进和后退：换了页、换了标签或打开另一篇就记一步，回去时连滚动位置一起恢复 ---- */
 const H=[];let hi=-1,y=0,lock=false;$('main').addEventListener('scroll',()=>{y=$('main').scrollTop},{passive:true});
 function step(){if(lock)return;const s=A.state(),k=JSON.stringify(s.k);if(H[hi]?.key===k){H[hi].s=s;return}if(H[hi])H[hi].y=y;H.splice(hi+1);H.push({key:k,s,y:0});if(H.length>60)H.shift();hi=H.length-1;y=$('main').scrollTop}
 function go(n){if(!H[hi+n]||dlgOn())return false;H[hi].y=y;hi+=n;const h=H[hi];lock=true;try{A.restore(h.s)}finally{lock=false}h.key=JSON.stringify(A.state().k);const set=()=>{$('main').scrollTop=h.y;y=h.y};set();requestAnimationFrame(set);return true}
 for(const t of['mousedown','mouseup'])addEventListener(t,e=>{if(e.button!==3&&e.button!==4)return;e.preventDefault();if(t==='mouseup')go(e.button===3?-1:1)},true);

 /* ---- 多选任务：Ctrl 点选，Shift 连选 ---- */
 const sel=new Set;let last='';const bar=document.createElement('div');bar.id='msb';bar.hidden=true;bar.setAttribute('role','toolbar');bar.setAttribute('aria-label','已选任务');document.body.append(bar);
 const rows=()=>[...document.querySelectorAll('#main>section:not([hidden]) [data-tid]')].filter(e=>e.offsetParent);
 function paint(){for(const i of[...sel])if(!A.by('tasks',i))sel.delete(i);for(const e of document.querySelectorAll('[data-tid]'))e.classList.toggle('msl',sel.has(e.dataset.tid));bar.hidden=!sel.size;if(!sel.size)return;
  const l=[...sel].map(i=>A.by('tasks',i)),op=l.some(t=>!t.done);bar.innerHTML=`<b>已选 ${sel.size} 项</b>${op?'<button data-ms="done">标记完成</button><button data-ms="plan">安排时间</button>':'<button data-ms="re">重新打开</button>'}<button data-ms="del">删除</button><button class="ib" data-ms="x" aria-label="取消选择" title="取消选择（Esc）">${A.ico('x')}</button>`}
 const clear=()=>{if(sel.size){sel.clear();paint()}};
 const pick=(id,on=!sel.has(id))=>{on?sel.add(id):sel.delete(id);last=id;paint()};
 document.addEventListener('click',e=>{const r=e.target.closest?.('#main [data-tid]');if(!r||!(mod(e)||e.shiftKey)||e.target.closest('input,textarea,select'))return;e.preventDefault();e.stopImmediatePropagation();const id=r.dataset.tid;
  if(e.shiftKey&&last){const l=rows().map(x=>x.dataset.tid),a=l.indexOf(last),b=l.indexOf(id);if(a>=0&&b>=0){for(const i of l.slice(Math.min(a,b),Math.max(a,b)+1))sel.add(i);return paint()}}pick(id)},true);
 document.addEventListener('mousedown',e=>{if(e.shiftKey&&e.target.closest?.('#main [data-tid]')&&!typing(e.target))e.preventDefault()});
 const many=async(k,v)=>{const ids=[...sel];clear();await A.many(k,ids,v)};
 const plan=(el,ids)=>A.menu(el,A.plans().map(([v,t])=>({v,t})),v=>{A.shut();sel.clear();paint();A.many('plan',ids,v)});
 bar.addEventListener('click',e=>{const b=e.target.closest('[data-ms]'),k=b?.dataset.ms;if(!k)return;if(k==='x')return clear();if(k==='plan')return A.menuOn()===b?A.shut():plan(b,[...sel]);many(k)});

 /* ---- 右键菜单：停在哪一条上就给哪一条的操作；输入框和选中的文字仍是系统的复制粘贴 ---- */
 const spot=document.createElement('span');spot.id='cxs';document.body.append(spot);
 function what(t){const fixed=t.closest('[data-tid]');if(fixed)return'tasks/'+fixed.dataset.tid;
  for(let e=t,n=0;e&&n<7&&!e.matches('main,section,body,dialog,#side,#ai');e=e.parentElement,n++){const s=new Set([...(e.dataset?.edit?[e]:[]),...e.querySelectorAll('[data-edit]')].map(x=>x.dataset.edit));if(s.size===1)return[...s][0];if(s.size>1)return''}return''}
 addEventListener('contextmenu',e=>{const t=e.target;if(!t.closest||typing(t)||String(getSelection()).trim()||t.closest('.smn,#gd,a[href]'))return;
  const inD=t.closest('dialog');if(inD)return;const near=(k,a)=>{const x=t.closest(`[data-${a}],${k}`);return x&&(x.dataset[a]??x.querySelector(`[data-${a}]`)?.dataset[a])},lit=near('tr','lit'),file=near('.fr','open'),id=what(t);let l=[],act={};const add=(t,ic,f)=>{const v='m'+l.length;l.push({v,t,ic});act[v]=f};
  if(id.startsWith('tasks/')&&sel.size>1&&sel.has(id.slice(6))){const ids=[...sel];add('标记完成','check',()=>many('done'));add('安排时间','cal',()=>plan(spot,ids));add('删除','trash',()=>many('del'));add('取消选择','x',clear)}
  else if(lit){for(const x of A.litMenu(lit))add(...x)}
  else if(file){for(const x of A.fileMenu(file))add(...x)}
  else if(id&&A.item(id)){const[c,i]=[id.slice(0,id.indexOf('/')),id.slice(id.indexOf('/')+1)],o=A.item(id);
   if(c==='tasks'){add(o.done?'重新打开':'标记完成','check',()=>tap(o.done?{re:i}:{td:i}));if(!o.done)add('安排时间','cal',()=>plan(spot,[i]))}if(c==='marks')add(o.done?'标记未完成':'标记完成','check',()=>tap({mk:i}));
   add('修改','write',()=>tap({edit:id}));const tx=A.text(id);if(tx)add('复制文字','copy',()=>A.copy(tx));if(c==='tasks')add('选择','sel',()=>pick(i,true));if(c!=='papers')add('删除','trash',()=>tap({del:id}))}
  else if(t.closest('#main,#right')&&!t.closest('button,canvas')){if(H[hi-1])add('后退','left',()=>go(-1));if(H[hi+1])add('前进','right',()=>go(1));add('新增任务','plus',()=>tap({new:'tasks'}));add('记录进展','diary',A.record);add('快捷键','help',keys)}
  if(!l.length)return;e.preventDefault();e.stopPropagation();const q=e.clientX||e.clientY?[e.clientX,e.clientY]:(r=>[r.left+12,r.bottom])(t.getBoundingClientRect());spot.style.left=q[0]+'px';spot.style.top=q[1]-5+'px';const back=document.activeElement;
  A.menu(spot,l,v=>{A.shut();back?.isConnected&&back.focus?.({preventScroll:true});act[v]?.()})},true);

 /* ---- 撤销：Ctrl+Z 撤销最近一次操作；之后又存过别的就不再撤，免得冲掉新内容 ---- */
 let undo=null;const toastUndo=f=>{undo=f||undo};
 const saved=()=>{undo=null};
 async function back(){const f=undo;if(!f)return;undo=null;$('toast').hidden=true;if(await A.save(f)&&$('toast').hidden&&!dlgOn())A.toast('已撤销')}

 /* ---- 快捷键 ---- */
 const K=[['查找','Ctrl + K'],['在本页搜索','Ctrl + F'],['新增任务','Ctrl + N'],['记录进展','Ctrl + J'],['撤销上一步','Ctrl + Z'],['后退',MAC?'⌘ [':'Alt + ←'],['前进',MAC?'⌘ ]':'Alt + →'],['切换模块','Ctrl + 1–9'],['折叠目录','Ctrl + B'],['AI 助手','Ctrl + Alt + B'],['保存','Ctrl + S'],['多选任务','Ctrl + 点击'],['连选任务','Shift + 点击'],['最大化窗口','双击标题栏'],['关闭窗口或菜单','Esc'],['使用说明','F1'],['快捷键','Ctrl + /']];
 const keys=()=>A.dialog('快捷键',`<dl class="kys">${K.map(([t,k])=>`<div><dt>${t}</dt><dd>${A.keyT(k).split(' + ').map(x=>`<kbd>${x}</kbd>`).join('')}</dd></div>`).join('')}</dl>`);
 document.addEventListener('keydown',e=>{if(e.defaultPrevented||e.isComposing)return;const c=mod(e)&&!e.altKey&&!e.shiftKey,k=e.key.toLowerCase(),no=()=>e.preventDefault();
  if(!dlgOn()&&!A.menuOn()&&(MAC?c&&(k==='['||k===']'):e.altKey&&!e.ctrlKey&&!e.shiftKey&&(k==='arrowleft'||k==='arrowright'))){no();return void go(k==='['||k==='arrowleft'?-1:1)}
  if(c&&e.key==='/'){no();return $('dlg').open||$('fv').open?0:keys()}
  if(c&&k==='z'&&!typing()&&undo){no();return void back()}
  if(dlgOn())return;
  if(e.key==='Escape'&&sel.size){no();return clear()}
  if(c&&k==='n'){no();return tap({new:'tasks'})}
  if(c&&/^[1-9]$/.test(k)){no();return A.module(+k-1)}
  if(c&&k==='f'&&!e.target.closest('.cm-editor')){no();const q=[...document.querySelectorAll('#main>section:not([hidden]) input[id$=q]')].find(x=>x.offsetParent)||$('q');q.focus();return q.select()}
  if((e.key==='Delete'||MAC&&e.key==='Backspace')&&sel.size&&!typing()){no();many('del')}});

 /* ---- 提示停上去就不消失 ---- */
 $('toast').addEventListener('mouseenter',()=>A.hold(true));$('toast').addEventListener('mouseleave',()=>A.hold(false));
 return{step,paint,toastUndo,saved,clear}}
