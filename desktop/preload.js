/* 页面能用到的桌面功能只有这几样 */
const {contextBridge,ipcRenderer}=require('electron');
ipcRenderer.on('full',(e,v)=>document.documentElement.classList.toggle('full',!!v));
contextBridge.exposeInMainWorld('Desk',{
 pickDir:(title,at)=>ipcRenderer.invoke('pickdir',String(title||''),String(at||'')),
 theme:t=>ipcRenderer.send('theme',String(t||'')),
 bar:w=>ipcRenderer.send('bar',!!w),
 name:t=>ipcRenderer.send('name',String(t||''))});
