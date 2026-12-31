import seeds from './seeds.json'
import {raw} from './knowledgeDemo'
import {signals,companies,insert} from './masterDemo'
type R=Record<string,any>
let serial=0
const id=()=>String(++serial),now=()=>new Date().toISOString()
const versions:R[]=seeds.map(definition=>({name:definition.name,definition,type_id:id(),id:id(),version:1,live:1,published_at:now(),created_at:now(),enabled:true,feedback:0}))
let library=versions.slice()
const feedback:R[]=[],runs:R[]=[],results:R={}
const classifier={demo:true,enabled:true,model:'Offline fixture',provider:'OpenAI',calls:0,unpriced:0,spend:0,available:{Claude:false,OpenAI:false}}
export function active(){return library.filter(x=>x.live&&!x.retired&&x.enabled).map(x=>versions.find(y=>y.type_id===x.type_id&&x.live===y.version)!)}
export function simulate(rows:R[],types:R[],write:boolean){
 return rows.map(x=>{
 const matches:R[]=[]
 for(const t of types){
 const d=t.definition,company=x.title.split(' ').slice(0,2).join(' ')
 if(!d.keywords.some((k:string)=>x.title.toLowerCase().includes(k.toLowerCase()))||!x.published||Date.now()-Date.parse(x.published)>(d.freshness+1)*86400000)continue
 const m:R={kind:t.name,type_version:t.version,headline:x.title,company,summary:x.body,confidence:'Medium',event_date:x.published,custom:{}}
 if(write){
 const source=x.url||x.origins?.[0]?.url||'https://news.example.com/'
 if(!companies.find(c=>c.legal_name===company))insert('companies',{legal_name:company,country:'Unknown',source})
 m.action=insert('signals',{...m,source,company_id:companies.find(c=>c.legal_name===company)!.id,freshness:d.freshness}).action
 }
 matches.push(m)
 }
 return {...x,id:id(),state:'Done',results:matches,total:rows.length}
 })
}
export function offlineTypes(path:string,data:R={},method:string,user:R){
 const [_,route,key]=path.split('?')[0].split('/')
 if(route==='feedback'){
  const s=signals.find(x=>x.id===key)!
  feedback.unshift({...data,id:id(),kind:s.kind,headline:s.headline})
  return {message:'Feedback saved as a negative example'}
 }
 if(user.role==='Executive')throw Error('Manager access required.')
 if(route==='settings'){
  if(method==='PATCH')throw Error('Provider changes require the installed application. This demo uses fictional data.')
  return classifier
 }
 if(route==='library')return structuredClone({types:library.map(t=>({...t,feedback:feedback.filter(x=>x.kind===t.name).length})),classifier,items:raw.length})
 if(route==='runs')return runs.slice()
 if(route==='run')return results[key]||[]
 if(route==='history')return {versions:versions.filter(x=>x.type_id===key),feedback:feedback.filter(x=>x.kind===library.find(t=>t.type_id===key)?.name)}
 if(route==='draft'){
  const t=library.find(x=>x.type_id===data.type_id)
  if(library.some(x=>x!==t&&x.name.toLowerCase()===data.definition.name.toLowerCase()))throw Error('That name is in use.')
  const x={...t,name:data.definition.name,definition:data.definition,version:data.base+1,id:id(),type_id:data.type_id||id(),published_at:null,created_at:now(),enabled:t?.enabled??true}
  library=[x,...library.filter(y=>y!==t)]
  versions.unshift(x)
  return x
 }
 const t=versions.find(x=>x.id===key)!
 if(data.action==='Publish'){t.live=t.version;t.published_at=now();t.retired=false}
 if(data.action==='Retire')t.retired=true
 if(['Enable','Disable'].includes(data.action))t.enabled=data.action==='Enable'
 if(['Test','Backfill'].includes(data.action)){
  const k=id(),back=data.action==='Backfill'
  const rows=simulate(back?raw.filter(x=>Date.now()-Date.parse(x.fetched_at)<data.days*86400000):raw.slice(0,200),[t],back)
  results[k]=rows.sort((a,b)=>b.results.length-a.results.length)
  runs.unshift({id:k,mode:data.action,created_at:now(),name:t.name,version:t.version,versions:[t.id],total:rows.length,done:rows.length,matches:rows.reduce((n,x)=>n+x.results.length,0)})
  return {run:k}
 }
 return {message:'Demo updated'}
}
