/* 给 electron.exe 换上本应用的图标和版本信息：node pack.js 源exe 目标exe 图标 版本 */
const fs=require('fs'),R=require('resedit');const[,,src,dst,ico,ver]=process.argv;
(async()=>{const{NtExecutable,NtExecutableResource,Resource,Data}=R.NtExecutable?R:await import('resedit');
const exe=NtExecutable.from(fs.readFileSync(src)),res=NtExecutableResource.from(exe),v=[...ver.split('.').map(Number),0,0,0].slice(0,4);
const g=Resource.IconGroupEntry.fromEntries(res.entries)[0],icons=Data.IconFile.from(fs.readFileSync(ico)).icons.map(i=>i.data);
Resource.IconGroupEntry.replaceIconsForResource(res.entries,g.id,g.lang,icons);
const vi=Resource.VersionInfo.fromEntries(res.entries)[0];vi.setFileVersion(...v);vi.setProductVersion(...v);
for(const l of vi.getAllLanguagesForStringValues()){vi.removeStringValue(l,'SquirrelAwareVersion');vi.setStringValues(l,{ProductName:'科研管理系统',FileDescription:'科研管理系统',CompanyName:'furuibao',LegalCopyright:'',InternalName:'ResearchSecretary',OriginalFilename:'ResearchSecretary.exe'})}
vi.outputToResourceEntries(res.entries);res.outputResource(exe);fs.writeFileSync(dst,Buffer.from(exe.generate()))})().catch(e=>{console.error(e);process.exit(1)});
