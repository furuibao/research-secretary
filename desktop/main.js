/* 桌面窗口：启动自带的本地服务，在自己的窗口里打开，关掉窗口就存好退出，不留后台程序 */
const {app,BrowserWindow,Menu,dialog,ipcMain,nativeTheme,screen,session,shell}=require('electron');
const {spawn}=require('child_process'),fs=require('fs'),os=require('os'),path=require('path');
const WIN=process.platform==='win32',MAC=process.platform==='darwin',ID='furuibao.ResearchSecretary',NAME='科研管理系统',BG={light:'#f4f4f4',dark:'#1b1b1b'};
const core=[path.join(process.resourcesPath,'core'),path.join(__dirname,'..')].find(d=>fs.existsSync(path.join(d,'server.py')));
const home=process.env.RS_WINDOW||path.join(process.env.LOCALAPPDATA||path.join(os.homedir(),...(MAC?['Library','Application Support']:['.local','share'])),'ResearchSecretary','window');
const bye=process.argv.includes('--quit');
app.setPath('userData',home);app.setAppUserModelId(ID);app.commandLine.appendSwitch('disable-component-update');app.setName(NAME);
let win=null,url='',child=null,ending=false,tries=[],away=false;

if(!app.requestSingleInstanceLock())app.quit();
else if(bye)app.quit();
else{
 app.on('second-instance',(e,argv)=>{if(argv.includes('--quit'))return win?win.close():app.quit();if(!win)return;if(win.isMinimized())win.restore();win.show();win.focus()});
 app.whenReady().then(start);
}

/* ---------- 本地服务 ---------- */
const py=()=>{const m=path.join(core,'python','bin','python3');if(MAC&&fs.existsSync(m))return m;const p=path.join(core,'python','python.exe');return WIN&&fs.existsSync(p)?p:WIN?'python':'python3'};
const run=(...a)=>spawn(py(),[path.join(core,'server.py'),...a],{cwd:core,windowsHide:true,stdio:['ignore','pipe','pipe'],env:{...process.env,RS_DESKTOP:'1',PYTHONIOENCODING:'utf-8',PYTHONUTF8:'1',...(MAC&&{PYTHONDONTWRITEBYTECODE:'1'})}});
function serve(){return new Promise((ok,no)=>{let out='',err='',done=false;const c=child=run('--no-window');
 const t=setTimeout(()=>{if(!done){done=true;no(Error('启动超时'))}},60000);
 c.stdout.on('data',b=>{out+=b;const m=/http:\/\/127\.0\.0\.1:\d+\//.exec(out);if(m&&!done){done=true;clearTimeout(t);ok(m[0])}});
 c.stderr.on('data',b=>{err=(err+b).slice(-1500)});
 c.stdout.on('error',()=>{});c.stderr.on('error',()=>{}); c.on('error',e=>{if(!done){done=true;clearTimeout(t);no(e)}});
 c.on('exit',()=>{if(child===c)child=null;if(!done){done=true;clearTimeout(t);return no(Error(err.trim()||'本地服务未能启动'))}if(ending||!win)return;
  const now=Date.now();tries=tries.filter(x=>now-x<6e4);if(tries.push(now)>3)return;setTimeout(()=>serve().then(u=>{if(u!==url&&win){url=u;win.loadURL(u)}}).catch(()=>{}),500)})})}   // 意外停止时重新启动，页面会自动刷新

/* ---------- 窗口 ---------- */
const F=path.join(home,'window.json'),load=()=>{try{return JSON.parse(fs.readFileSync(F,'utf8'))}catch{return{}}};let st=load();
function keep(){if(!win||win.isDestroyed())return;st={...st,...win.getNormalBounds(),max:win.isMaximized()};try{fs.mkdirSync(home,{recursive:true});fs.writeFileSync(F,JSON.stringify(st))}catch{}}
const seen=b=>b.width&&screen.getAllDisplays().some(({workArea:a})=>b.x<a.x+a.width-80&&b.x+b.width>a.x+80&&b.y>=a.y-10&&b.y<a.y+a.height-60);
const lid=w=>({color:'rgba(0,0,0,0)',symbolColor:w?'#ffffff':'#3d3d3d',height:40});   // 最上面 40 高的一层只放名称和窗口按钮，见 app.css 的 --tb
const wait=()=>{const d=nativeTheme.shouldUseDarkColors;return'data:text/html;charset=utf-8,'+encodeURIComponent(`<title>${st.name||NAME}</title><body style="margin:0;height:100vh;display:grid;place-items:center;background:${d?BG.dark:BG.light}"><style>i{width:26px;height:26px;border:3px solid ${d?'#444':'#ddd'};border-top-color:#3f8f5f;border-radius:50%;animation:r .9s linear infinite}@keyframes r{to{transform:rotate(1turn)}}</style><i></i>`)};
const mine=u=>!!url&&u.startsWith(url),out=u=>{if(/^(https?|mailto|zotero|obsidian):/i.test(u))shell.openExternal(u)};
async function start(){
 Menu.setApplicationMenu(MAC?menu():null);session.defaultSession.setSpellCheckerEnabled(false);session.defaultSession.setSpellCheckerLanguages([]);nativeTheme.themeSource=st.theme||'system';
 const area=screen.getPrimaryDisplay().workAreaSize,size=seen(st)?{x:st.x,y:st.y,width:st.width,height:st.height}:{width:Math.min(1440,Math.round(area.width*.9)),height:Math.min(920,Math.round(area.height*.92))};
 win=new BrowserWindow({...size,minWidth:760,minHeight:520,title:st.name||NAME,backgroundColor:nativeTheme.shouldUseDarkColors?BG.dark:BG.light,...(!WIN&&!MAC&&{icon:path.join(core,'web','icon.png')}),autoHideMenuBar:true,titleBarStyle:'hidden',...(MAC?{trafficLightPosition:{x:16,y:13}}:{titleBarOverlay:lid(false)}),
  webPreferences:{preload:path.join(__dirname,'preload.js'),contextIsolation:true,sandbox:true,nodeIntegration:false,spellcheck:false}});
 if(st.max)win.maximize();
 const w=win.webContents,okp=['notifications','clipboard-sanitized-write','clipboard-read','geolocation','fullscreen'];
 session.defaultSession.setPermissionRequestHandler((c,p,cb,d)=>cb(okp.includes(p)&&mine(d.requestingUrl||c.getURL())));
 session.defaultSession.setPermissionCheckHandler((c,p,o)=>okp.includes(p)&&!!url&&url.startsWith(o));
 w.setWindowOpenHandler(({url:u})=>{if(!mine(u))out(u);return{action:'deny'}});
 w.on('will-navigate',(e,u)=>{if(!mine(u)){e.preventDefault();out(u)}});
 w.on('will-prevent-unload',e=>{const r=dialog.showMessageBoxSync(win,{type:'question',message:'有尚未保存的修改',buttons:['返回','不保存并退出'],defaultId:0,cancelId:0,noLink:true});if(r===1)e.preventDefault()});
 w.on('context-menu',(e,p)=>{const f=p.editFlags,m=[];if(p.isEditable)m.push({label:'撤销',role:'undo',enabled:f.canUndo},{type:'separator'},{label:'剪切',role:'cut',enabled:f.canCut},{label:'复制',role:'copy',enabled:f.canCopy},{label:'粘贴',role:'paste',enabled:f.canPaste},{type:'separator'},{label:'全选',role:'selectAll'});else if(p.selectionText.trim())m.push({label:'复制',role:'copy'});if(p.linkURL&&!mine(p.linkURL))m.push({label:'复制链接',click:()=>require('electron').clipboard.writeText(p.linkURL)});if(m.length)Menu.buildFromTemplate(m).popup({window:win})});
 w.on('before-input-event',(e,k)=>{if(k.type!=='keyDown')return;const ctl=MAC?k.meta:k.control,c=ctl&&!k.alt&&!k.shift,z=w.getZoomLevel();let hit=true;if(k.key==='F5'||c&&k.key.toLowerCase()==='r')w.reload();else if(k.key==='F11')win.setFullScreen(!win.isFullScreen());else if(ctl&&!k.alt&&['=','+'].includes(k.key))w.setZoomLevel(Math.min(z+.5,4));else if(c&&k.key==='-')w.setZoomLevel(Math.max(z-.5,-3));else if(c&&k.key==='0')w.setZoomLevel(0);else hit=false;if(hit)e.preventDefault()});
 w.on('render-process-gone',()=>{if(!ending&&win&&!win.isDestroyed())win.loadURL(url)});
 if(MAC)for(const[n,v]of[['enter-full-screen',true],['leave-full-screen',false]])win.on(n,()=>w.send('full',v));
 win.on('close',keep);win.on('closed',()=>{win=null;leave()});
 win.loadURL(wait());marks();
 try{url=await serve()}catch(e){if(!win)return;dialog.showErrorBox(NAME+'无法启动',String(e.message||e).slice(-800));ending=true;return app.quit()}
 if(!win)return;win.loadURL(url);
 w.on('did-finish-load',()=>{if(mine(w.getURL())&&!away){away=true;w.clearHistory?.()}});
}
/* 关掉窗口：让服务存好、同步完再退出 */
function leave(){if(ending)return;ending=true;const c=child;if(!c)return app.quit();let n=0;const end=()=>{if(!n++)app.quit()};c.once('exit',end);run('--quit').on('error',()=>c.kill());setTimeout(end,20000)}
/* Mac：按 ⌘Q 或从程序坞退出时，也先让服务存好。没有这份菜单，⌘C、⌘V 都不能用 */
app.on('before-quit',e=>{if(!MAC||ending||!child)return;e.preventDefault();if(win)win.close();else leave()});
const menu=()=>{const s={type:'separator'};return Menu.buildFromTemplate([
 {label:NAME,submenu:[{label:'关于'+NAME,role:'about'},s,{label:'隐藏'+NAME,role:'hide'},{label:'隐藏其他',role:'hideOthers'},{label:'全部显示',role:'unhide'},s,{label:'退出'+NAME,role:'quit'}]},
 {label:'编辑',submenu:[{label:'撤销',role:'undo'},{label:'重做',role:'redo'},s,{label:'剪切',role:'cut'},{label:'复制',role:'copy'},{label:'粘贴',role:'paste'},{label:'全选',role:'selectAll'}]},
 {label:'窗口',submenu:[{label:'最小化',role:'minimize'},{label:'缩放',role:'zoom'},{label:'全屏',role:'togglefullscreen'},s,{label:'关闭',role:'close'}]}])};
app.on('window-all-closed',()=>{if(!ending)leave()});
/* 任务栏和通知认得出这是同一个应用 */
function marks(){if(!WIN||!app.isPackaged)return;const n=NAME+'.lnk';for(const f of[path.join(app.getPath('appData'),'Microsoft','Windows','Start Menu','Programs',n),path.join(app.getPath('desktop'),n)])try{if(fs.existsSync(f)&&shell.readShortcutLink(f).appUserModelId!==ID)shell.writeShortcutLink(f,'update',{target:process.execPath,appUserModelId:ID})}catch{}}

/* ---------- 页面用到的 ---------- */
const from=e=>win&&e.sender===win.webContents&&mine(e.senderFrame?.url||'');
ipcMain.handle('pickdir',async(e,title,at)=>{if(!from(e))return'';const r=await dialog.showOpenDialog(win,{title,...(at&&fs.existsSync(at)&&{defaultPath:at}),properties:['openDirectory','createDirectory']});return r.canceled?'':r.filePaths[0]||''});
ipcMain.on('theme',(e,t)=>{if(!from(e))return;const v=t==='dark'?'dark':t?'light':'system';if(nativeTheme.themeSource!==v)nativeTheme.themeSource=v;st.theme=v});
ipcMain.on('bar',(e,w)=>{if(from(e)&&!MAC)win.setTitleBarOverlay(lid(w===true))});
ipcMain.on('name',(e,t)=>{if(from(e))st.name=t.slice(0,60)});
