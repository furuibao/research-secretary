/* 与界面无关的函数：日期、数词数、读 Word */
const pad=n=>String(n).padStart(2,'0'),iso=d=>d.getFullYear()+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate()),today=()=>iso(new Date());
const D=s=>{const[a,b,c]=String(s).split('-').map(Number);return new Date(a,b-1,c)},cn=s=>{const d=D(s);return(d.getFullYear()!==new Date().getFullYear()?d.getFullYear()+' 年 ':'')+(d.getMonth()+1)+' 月 '+d.getDate()+' 日'},addDay=(s,n)=>{const d=D(s);d.setDate(d.getDate()+n);return iso(d)},gap=s=>Math.round((D(s)-D(today()))/864e5);
const SKIP='data,shared_data,sample_data,node_modules,__pycache__,envs,venv,env,site-packages,cache,temp,tmp,$RECYCLE.BIN';
const ext=p=>(/\.([^./\\]+)$/.exec(p)?.[1]||'').toLowerCase();

/* docx / pptx 都是 zip，取其中的文字 */
async function unzip(u8,want){
 const v=new DataView(u8.buffer,u8.byteOffset,u8.byteLength);let e=u8.length-22;while(e>=0&&v.getUint32(e,true)!==0x06054b50)e--;if(e<0)throw Error('不是有效的 Office 文件');
 let n=v.getUint16(e+10,true),o=v.getUint32(e+16,true);const out=[];
 while(n--){const m=v.getUint16(o+10,true),cs=v.getUint32(o+20,true),nl=v.getUint16(o+28,true),xl=v.getUint16(o+30,true),cl=v.getUint16(o+32,true),lo=v.getUint32(o+42,true),name=new TextDecoder().decode(u8.subarray(o+46,o+46+nl));
  if(want.test(name)){const s=lo+30+v.getUint16(lo+26,true)+v.getUint16(lo+28,true),b=u8.slice(s,s+cs);out.push([name,m?await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).text():new TextDecoder().decode(b)])}
  o+=46+nl+xl+cl}
 return out}
const unx=s=>s.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&apos;/g,"'").replace(/&#(\d+);/g,(_,n)=>String.fromCodePoint(+n)).replace(/&amp;/g,'&');
async function officeText(u8,x){
 if(x==='pptx'){const a=await unzip(u8,/^ppt\/slides\/slide\d+\.xml$/);a.sort((p,q)=>parseInt(p[0].match(/\d+/)[0])-parseInt(q[0].match(/\d+/)[0]));return a.flatMap(([,t],i)=>['【第 '+(i+1)+' 页】',...t.split('</a:p>').map(p=>unx([...p.matchAll(/<a:t>([^<]*)/g)].map(m=>m[1]).join(''))).filter(s=>s.trim())])}
 const a=await unzip(u8,/^word\/document\.xml$/);if(!a.length)return[];
 return a[0][1].replace(/<w:instrText[^>]*>[^<]*<\/w:instrText>/g,'').replace(/<w:del [\s\S]*?<\/w:del>/g,'').split('</w:p>').map(p=>unx([...p.matchAll(/<w:t(?: [^>]*)?>([^<]*)|<w:(tab|br)\b/g)].map(m=>m[2]?' ':m[1]).join('')).trim()).filter(Boolean)}
const words=s=>(s.match(/[\u3400-\u9fff]/g)||[]).length+(s.replace(/[\u3400-\u9fff]/g,' ').match(/[A-Za-z0-9][\w.,'’–−-]*/g)||[]).length;
/* 按标题切开；main = 引言 + 结果 + 讨论 */
const HEAD=[['abstract',/^(abstract|summary|摘要)$/i],['intro',/^(introduction|引言|绪论)$/i],['results',/^(results|结果)$/i],['discussion',/^(discussion|讨论)$/i],['methods',/^(methods|materials and methods|方法|数据与方法)$/i],['end',/^(references?|data availability|code availability|acknowledge?ments?|author contributions?|competing interests?|参考文献|致谢|数据可得性)$/i]];
function parts(ps){const w={all:0};let k='front';for(const p of ps){const h=p.length<40&&HEAD.find(([,r])=>r.test(p.replace(/^[\d.\s]+/,'').replace(/[:：.]$/,'').trim()));if(h){k=h[0];continue}if(/^(Fig\.|Figure|Table|Extended Data)\s*\d/i.test(p)){w.legend=(w.legend||0)+words(p);continue}const n=words(p.replace(/\[[^\]]{8,}\]/g,''));w[k]=(w[k]||0)+n;w.all+=n}w.main=(w.intro||0)+(w.results||0)+(w.discussion||0)||null;return w}
