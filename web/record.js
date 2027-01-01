/* 一句话记录用到的纯文字处理：认出写的是哪一类、放进日志的哪一项、从日志里读出完成的事和结果。不碰页面和数据。
   只在原文里插入或打勾，别的字一个不动，所以别处（Claude、手写）写的日志也能接着写。 */
const RC=(()=>{
 const K={                                   // 类别：[名称, 认模板里的哪一项, 默认的小节, 默认的项, 存进记录的类型]
  edit:['进展',/详细修改|修改内容|实验记录|^进展/,'💡 机制思考与逻辑演进','详细修改内容','进展'],
  think:['思考',/理论|框架梳理/,'💡 机制思考与逻辑演进','理论/框架梳理','想法'],
  word:['表达',/表达|推敲/,'💡 机制思考与逻辑演进','表达推敲','进展'],
  idea:['想法',/spark|闪念|灵感/i,'💡 机制思考与逻辑演进','Spark (闪念)','想法'],
  code:['代码',/算法|代码/,'💻 实验验证与数据分析','算法/代码调整 (Python/R/GEE)','进展'],
  bug:['问题',/bug|报错/i,'💻 实验验证与数据分析','Bug/报错追踪','问题'],
  find:['结果',/发现|关键图表/,'📊 结果观察与下一步','今日关键图表/发现','结果'],
  next:['下一步',/猜想|待验证|下一步|明日/,'📊 结果观察与下一步','明日待验证猜想','其他']};
 const TASK=['🎯 今日核心任务 (Top Priorities)',/核心任务|今日任务|priorit|to-?do/i];
 const nz=s=>String(s||'').replace(/[^\p{L}\p{N}]/gu,'').toLowerCase(),sn=s=>nz(String(s||'').replace(/[（(].*?[)）]/g,''));
 const two=s=>{s=nz(s);const o=new Set;for(let i=0;i<s.length-1;i++)o.add(s.slice(i,i+2));return o};
 const like=(a,b)=>{if(nz(a)&&nz(a)===nz(b))return true;a=two(a);b=two(b);let n=0;for(const x of a)if(b.has(x))n++;return a.size>0&&b.size>0&&2*n/(a.size+b.size)>.65};
 const one=s=>String(s||'').replace(/\s*\n\s*/g,' ').trim();
 const FLD=/^[-*]\s+\*\*(.+?)\*\*\s*[：:]?\s*(.*)$/,SUB=/^(?: {2,}|\t)/;
 /* 每一行是不是在代码块里 */
 const fence=L=>{let c=false;return L.map(l=>{const f=/^\s*```/.test(l);if(f)c=!c;return c||f})};
 /* 模板里各小节的次序和项名，[{t, f:[项名]}] */
 const shape=tpl=>{const o=[],L=String(tpl||'').split('\n'),C=fence(L);L.forEach((l,i)=>{if(C[i])return;let m;if(m=/^##\s+(.*)/.exec(l))o.push({t:m[1].trim(),f:[]});else if(o.length&&(m=FLD.exec(l)))o.at(-1).f.push(m[1].replace(/[：:]$/,''))});return o};
 const spot=(k,sh)=>{for(const s of sh)for(const f of s.f)if(K[k][1].test(f))return[s.t,f];return[K[k][2],K[k][3]]};
 const heads=(L,C)=>L.map((l,i)=>!C[i]&&/^##\s+/.test(l)?{i,t:l.replace(/^##\s+/,'').trim()}:null).filter(Boolean);
 const endOf=(L,C,i)=>{let e=i+1,j=i+1;while(j<L.length){if(C[j]||L[j].trim()&&SUB.test(L[j])){e=++j;continue}if(!L[j].trim()){j++;if(j<L.length&&L[j].trim()&&!SUB.test(L[j]))break;continue}break}return e};
 /* 没有这个小节就按模板的次序插进去 */
 function addSec(L,t,body,sh){const C=fence(L),H=heads(L,C),at=sh.findIndex(s=>sn(s.t)===sn(t)),later=at<0?null:H.find(h=>sh.findIndex(s=>sn(s.t)===sn(h.t))>at);
  const b=['## '+t,...body];if(later){L.splice(later.i,0,...b,'');return}
  while(L.length&&!L.at(-1).trim())L.pop();L.push('',...b,'')}
 function put(text,k,line,tpl){line=one(line);if(!line)return text;const L=String(text).split('\n'),C=fence(L),sh=shape(tpl),[sec,key]=spot(k,sh);
  let i=L.findIndex((l,i)=>{const m=!C[i]&&FLD.exec(l);return m&&sn(m[1])===sn(key)});if(i<0)i=L.findIndex((l,i)=>{const m=!C[i]&&FLD.exec(l);return m&&K[k][1].test(m[1])});
  if(i>=0){const m=FLD.exec(L[i]),e=endOf(L,C,i),sub=L.slice(i+1,e);if(sub.some((l,j)=>!C[i+1+j]&&l.replace(/^\s*[-*]\s+/,'').trim()===line)||m[2].trim()===line)return text;
   const free=sub.findIndex((l,j)=>!C[i+1+j]&&/^\s+[-*]\s*$/.test(l));if(free>=0){L[i+1+free]='    - '+line;return L.join('\n')}
   if(!sub.some(l=>l.trim())&&!m[2].trim()){L[i]=`- **${m[1]}**：${line}`;return L.join('\n')}
   if(m[2].trim()){L[i]=`- **${m[1]}**：`;L.splice(i+1,0,'    - '+m[2].trim());L.splice(e+1,0,'    - '+line)}else L.splice(e,0,'    - '+line);
   return L.join('\n')}
  const H=heads(L,C),h=H.find(h=>sn(h.t)===sn(sec)),row=`- **${key}**：${line}`;if(!h){addSec(L,sec,[row],sh);return L.join('\n')}
  const stop=H.find(x=>x.i>h.i)?.i??L.length;let p=-1;for(let j=h.i+1;j<stop;j++)if(!C[j]&&/^[-*]\s/.test(L[j]))p=endOf(L,C,j);
  if(p<0){p=h.i+1;while(p<stop&&/^>/.test(L[p]))p++}L.splice(p,0,row);return L.join('\n')}
 /* 完成的事：有同一条就打勾，没有就加一条打了勾的 */
 function tick(text,t,tpl){t=one(t);if(!t)return text;const L=String(text).split('\n'),C=fence(L),T=L.map((l,i)=>!C[i]&&/^[-*]\s+\[([ xX])\]\s*(.*)$/.exec(l)||null),i=T.findIndex(m=>m&&like(m[2],t));
  if(i>=0){if(T[i][1]!==' ')return text;L[i]=L[i].replace(/\[ \]/,'[x]');return L.join('\n')}
  const sh=shape(tpl),H=heads(L,C),h=H.find(h=>TASK[1].test(h.t)),row='- [x] '+t;if(!h){addSec(L,sh.find(s=>TASK[1].test(s.t))?.t||TASK[0],[row],sh.some(s=>TASK[1].test(s.t))?sh:[{t:TASK[0],f:[]},...sh]);return L.join('\n')}
  const stop=H.find(x=>x.i>h.i)?.i??L.length,mine=T.map((m,j)=>m&&j>h.i&&j<stop?j:-1).filter(j=>j>=0),free=mine.find(j=>!T[j][2].trim());
  if(free!=null)L[free]=row;else{let p=mine.length?endOf(L,C,mine.at(-1)):h.i+1;if(!mine.length)while(p<stop&&/^>/.test(L[p]))p++;L.splice(p,0,row)}return L.join('\n')}
 const apply=(text,v,tpl)=>{for(const t of v.done||[])text=tick(text,t,tpl);for(const x of v.log||[])text=put(text,x.k,x.t,tpl);return text};
 /* 新的一篇：模板的开头（日期、标签、项目、标题），小节只写有内容的 */
 function fresh(d,proj,v,tpl){const m=/^\s*---\n([\s\S]*?)\n---/.exec(String(tpl||'').replace(/\r\n/g,'\n')),D=s=>s.replace(/\{\{\s*(?:date|title)[^}]*\}\}|<%[^%]*%>/g,d);let fm=(m?m[1]:'date:\ntags:\n  - daily\n  - research\nproject:').split('\n').map(D);
  const set=(k,x)=>{const i=fm.findIndex(l=>new RegExp('^'+k+'\\s*:').test(l));if(i<0)fm.push(`${k}: ${x}`);else fm[i]=`${k}: ${x}`};set('date',d);if(proj)set('project',proj);
  const h=/^#\s+(.*)$/m.exec(String(tpl||'').slice(m?m[0].length:0));return apply(`---\n${fm.join('\n')}\n---\n# ${h?D(h[1]):'科研记录：'+d}\n`,v,tpl).replace(/\n+$/,'\n')}
 /* 从一篇日志里读出：属于哪个项目、打了勾的事、写在“发现”里的结果 */
 function read(text){const s=String(text||'').replace(/\r\n/g,'\n'),fm=/^\s*---\n([\s\S]*?)\n---/.exec(s),L=s.slice(fm?fm[0].length:0).split('\n'),C=fence(L),o={proj:(/^project:[ \t]*(.*)$/m.exec(fm?.[1]||'')?.[1]||'').trim().replace(/^["']|["']$/g,''),done:[],find:[]};
  L.forEach((l,i)=>{if(C[i])return;let m=/^[-*]\s+\[[xX]\]\s*(.+)$/.exec(l);if(m)return void o.done.push(m[1].trim());m=FLD.exec(l);if(!m||!K.find[1].test(m[1]))return;if(m[2].trim())o.find.push(m[2].trim());
   for(let j=i+1,e=endOf(L,C,i);j<e;j++){const x=/^(?: {2,4}|\t)[-*]\s+(.+)$/.exec(L[j]);if(x&&!C[j])o.find.push(x[1].trim())}});return o}
 /* 没连 AI 或 AI 出错时，按字面规则归类。papers 是 [{id,name,dirs}] */
 const CN='一二三四五六七八九';
 const which=(t,papers)=>{const m=/(?:论文|第)\s*([1-9一二三四五六七八九])\s*(?:部分|篇)?|paper\s*([1-9])/i.exec(t),n=m&&(m[2]||(CN.includes(m[1])?CN.indexOf(m[1])+1:m[1]));
  if(n&&/论文|部分|篇|paper/i.test(m[0])){const p=papers.find(p=>new RegExp('论文\\s*'+n+'(?!\\d)').test(p.name));if(p)return p.id}
  if(/博士论文|学位论文|博论/.test(t)){const p=papers.find(p=>p.thesis);if(p)return p.id}
  const z=nz(t);return papers.find(p=>[p.name.replace(/^论文\s*\d+\s*/,''),...(p.dirs||[])].some(x=>nz(x).length>3&&z.includes(nz(x))))?.id||''};
 const kind=t=>/报错|bug|崩溃|失败|出错|跑不通|不可靠/i.test(t)?'bug':/^(想法|想到|闪念|灵感)|能不能|是不是可以/.test(t)?'idea':/^(下一步|明天|接下来|待验证)/.test(t)?'next':/发现|结果(显示|表明|是)|说明了|表明|相关系数|显著/.test(t)?'find':/代码|脚本|跑完|跑通|\.(py|r|js)\b|GEE/i.test(t)?'code':'edit';
 const rule=(t,papers,tasks,cur)=>{const p=which(t,papers)||cur||'',d=/完成|做完|写完|跑完|改完|发给|提交了|搞定/.test(t)&&!/没|未|还差|打算|准备/.test(t)?tasks.filter(x=>like(x.text,t)):[];return{date:'',log:[{p,k:kind(t),t:one(t)}],done:d.map(x=>x.id),todo:[],sec:[]}};
 /* 在 AI 助手里说的话，是不是要记下来。back 为真时，要记的是刚才的回答 */
 function wants(q){const t=q.trim();if(/[?？]\s*$|^(怎么|如何|为什么|能不能|可不可以|哪里|在哪)|(吗|呢)\s*$/.test(t))return null;
  let m=/^(?:请|麻烦|帮我|替我|你)*\s*(?:记一下|记下来?|记录一下|记录下来?|记一笔|记进展|记日志|写日志|写(?:进|到|入)日志|记(?:进|到|入)日志|记录)\s*(?:[：:，,。、\n]\s*)([\s\S]+)$/.exec(t)||/^(?:请|麻烦|帮我|替我|你)*\s*(?:记一下|记录一下|记一笔)\s*(\S[\s\S]*)$/.exec(t);if(m)return{text:m[1].trim(),back:false};
  if(t.length<=60&&/^(?:请|麻烦|帮我|替我|你)*\s*(?:把|将)?.{0,24}(?:记下来|记一下|记录下来|记录一下|(?:记|写|存|放|加)(?:录)?(?:到|进|入).{0,6}(?:日志|obsidian)(?:里|中|里面)?)[。！!]?$/i.test(t))return{text:t,back:true};return null}
 return{K,nz,like,shape,put,tick,apply,fresh,read,which,kind,rule,wants}})();
if(typeof module!=='undefined')module.exports=RC;
