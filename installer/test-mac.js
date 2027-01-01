/* test-mac.sh 用：连上已打开的应用，核对页面并截图。需要 Node 22 */
const fs=require('fs'),path=require('path'),{execSync}=require('child_process'),out=process.argv[2],wait=t=>new Promise(r=>setTimeout(r,t));
(async()=>{let t;for(let i=0;i<60&&!t;i++){await wait(1000);try{t=(await(await fetch('http://127.0.0.1:9333/json')).json()).find(x=>/127\.0\.0\.1:87/.test(x.url))}catch{}}
if(!t){console.error('窗口没有打开');process.exit(1)}
const ws=new WebSocket(t.webSocketDebuggerUrl);await new Promise((a,b)=>{ws.onopen=a;ws.onerror=b});let n=0;const q={},errs=[];
ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id)q[m.id](m);else if(m.method==='Runtime.exceptionThrown')errs.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text)};
const send=(method,params={})=>new Promise(r=>{q[++n]=r;ws.send(JSON.stringify({id:n,method,params}))}),ev=async x=>(await send('Runtime.evaluate',{expression:x,awaitPromise:true,returnByValue:true})).result.result.value;
const shot=async f=>{const r=await send('Page.captureScreenshot',{format:'png'});fs.writeFileSync(path.join(out,f+'.png'),Buffer.from(r.result.data,'base64'))};
await send('Runtime.enable');await wait(5000);
const s=JSON.parse(await ev(`JSON.stringify({c:document.documentElement.className,title:document.title,main:document.querySelector('#main').innerText.slice(0,3000),kbd:document.querySelector('#qb kbd').textContent,plat:navigator.platform})`));const db=JSON.parse(await ev(`api('db').then(r=>JSON.stringify(r))`));console.log(JSON.stringify(s));
await shot('home');try{execSync('screencapture -x '+path.join(out,'screen.png'))}catch{}
for(const p of['study','set','help']){await ev(`{const x=document.createElement('button');x.dataset.go='${p}';document.querySelector('#main').append(x);x.click();x.remove()}`);await wait(1500);await shot(p)}
const sync=await ev(`api('sync').then(r=>JSON.stringify(r))`),help=await ev(`document.querySelector('#p-help').innerText`);console.log(sync);
const ok={desk:/desk/.test(s.c)&&/mac/.test(s.c),sync:db['papers/p1']?.name==='来自 Windows 的论文'&&!!db['tasks/t1']&&/来自 Windows/.test(s.main),title:s.title==='我的科研系统',kbd:s.kbd==='⌘K',peer:/WINPC/.test(sync)&&!JSON.parse(sync).err,help:/废纸篓/.test(help)&&!/Ctrl|回收站/.test(help),errs:!errs.length};
console.log(JSON.stringify(ok),errs.join('\n'));ws.close();process.exit(Object.values(ok).every(Boolean)?0:1)})().catch(e=>{console.error(e);process.exit(1)});
