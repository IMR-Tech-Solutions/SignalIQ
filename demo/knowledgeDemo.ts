import {active,simulate} from './typesDemo'
type Row=Record<string,any>
let retention=180,serial=0
const id=()=>String(++serial), now=(delta=0)=>new Date(Date.now()+delta*3600000).toISOString()
const sources:Row[]=[],queue:Row[]=[],raw:Row[]=[],log:Row[]=[],notices:Row[]=[]
function kind(s:string){return /pdf/i.test(s)?'PDF':/json|api/i.test(s)?'JSON API':/sitemap/i.test(s)?'Sitemap':/rss|feed|atom/i.test(s)?'RSS':/news|press/i.test(s)?'Listing':'Article'}
function source(url:string,name:string,status='Active',tags=['Industry']){
 const x={id:id(),url,name,status,tags,kind:kind(url),hours:24,priority:3,item_count:0,failures:0,next_fetch:now(24),group_name:'Market news'}
 sources.unshift(x);return x as Row
}
function items(url:string){
 return ['Northshore Materials opens a new production line','Cedar Labs announces a distribution partnership','Atlas Forge launches its first electric press','Harbour Systems expands to two new regions','Stonebridge Robotics closes a funding round'].slice(0,['Article','PDF'].includes(kind(url))?1:5).map((title,i)=>({title,url:i?url+'#'+i:url,body:title+'. This is a fictional sample for '+new URL(url).hostname+'. No website was contacted. The installed worker reads the text published by each source.',published:now(-i*24).slice(0,10),language:'en'}))
}
function save(s:Row,values:Row[]){
 let added=0
 for(const v of values){
  if(!raw.find(a=>a.body===v.body&&a.title===v.title)){
   raw.unshift({id:id(),...v,origins:[{name:s.name,url:v.url||s.url}],excerpt:v.body.slice(0,110),fetched_at:now(),content_hash:'Simulated in this demo'})
   added++
  }
 }
 s.item_count=(s.item_count||0)+added;s.last_success=now();return added
}
function report(s:Row,purpose:string,found:number,added:number,status=200,error=''){
 log.unshift({id:id(),url:s.url,purpose,found,added,http_status:status,at:now(),error,method:s.kind,requests:[{url:s.url,status}]})
}
const manual=source('https://weekly.example.com/bulletin','Weekly trade bulletin','Manual only',['Research'])
manual.last_error='Automated reading is disallowed by robots.txt.';manual.due=true
const fail=source('https://industry.example.com/news','Industry wire','Failing',['Trade'])
function failure(){fail.failures++;fail.last_error='Service unavailable';report(fail,'Refresh',0,0,503,fail.last_error)
 if(fail.failures>=5){fail.status='Paused';notices.unshift({id:id(),message:'Industry wire paused after five consecutive failures.'})}}
failure();failure()
source('https://research.example.com/reports.pdf','Quarterly outlook','Paused',['Reports'])
const live=source('https://northshore.example.com/feed','Northshore press releases','Active',['Manufacturing'])
live.hours=6;live.priority=5;report(live,'Refresh',5,save(live,items(live.url)))
export function offlineKnowledge(path:string,data:Row={},method:string,user:Row){
 const [key,params]=path.slice(10).split('?'),[action,arg]=key.split('/'),query=new URLSearchParams(params)
 if(action==='notices'){if(arg){notices.splice(notices.findIndex(x=>x.id===arg),1);return {}}return notices.slice()}
 if(!user.platform_admin&&!(action==='bulk'&&data.action==='Fetch now'))throw Error('Platform administrator access required.')
 if(action==='summary')return {types:active().map(x=>x.name),total:sources.length,...Object.fromEntries(['Active','Paused','Failing','Manual only'].map(s=>[s.toLowerCase().split(' ')[0],sources.filter(x=>x.status===s).length])),today:raw.length,ready:queue.filter(x=>x.status==='Ready'||x.status==='Manual only'&&x.purpose==='Preview').length,pending:queue.filter(x=>x.status==='Queued').length,due:sources.filter(x=>x.due).length,retention,groups:[...new Set(sources.map(x=>x.group_name).filter(Boolean))]}
 if(action==='list'){
  const offset=Number(query.get('offset')),q=query.get('q')?.toLowerCase()||'',status=query.get('status')
  const rows=({sources,queue,raw,log,manual:sources.filter(x=>x.status==='Manual only')} as Record<string,Row[]>)[arg].filter(x=>(!status||x.status===status)&&JSON.stringify(x).toLowerCase().includes(q))
  return {rows:structuredClone(rows.slice(offset,offset+30)),total:rows.length}
 }
 if(action==='intake')return {results:data.urls.map((u:string)=>{
  let url
  try{const v=new URL(u);v.hash='';if(!/^https?:$/.test(v.protocol)||v.username||v.password||/^(localhost|127\.|10\.|192\.168\.)/.test(v.hostname))throw Error();url=v.href}
  catch{return {url:u,error:'Use a public HTTP or HTTPS URL.'}}
  if(!data.once&&(sources.some(s=>s.url===url)||queue.some(s=>s.url===url&&['Queued','Ready','Manual only'].includes(s.status))))return {url,error:'Already added or queued.'}
  const x:Row={id:id(),url,purpose:data.once?'Once':'Preview',created_at:now(),status:'Queued',kind:kind(url)}
  queue.unshift(x)
  setTimeout(()=>{
   const blocked=url.includes('manual')||url.includes('linkedin.com')
   x.items=blocked?[]:items(url);x.found=x.items.length
   x.status=blocked?'Manual only':data.once?'Complete':'Ready'
   if(blocked)x.problem='Automated reading is disallowed by this sample site.'
   x.offers=!blocked&&new URL(url).pathname==='/'?[url+'feed',url+'sitemap.xml',url+'news']:[]
   report(x,x.purpose,x.found,data.once&&!blocked?save(x,x.items):0,blocked?403:200,x.problem)
  },550)
  return {url,id:x.id}
 })}
 const job=queue.find(x=>x.id===arg)!,s=sources.find(x=>x.id===arg)!
 if(action==='preview')return {...job,signals:simulate(job.items,active(),false)}
 if(action==='confirm'){
  const src=source(job.url,data.name,job.status==='Ready'?'Active':'Manual only')
  Object.assign(src,data,{next_fetch:now(data.hours)})
  if(job.problem){src.last_error=job.problem;src.due=true}else {save(src,job.items);simulate(job.items,active().filter(x=>!src.signal_types.length||src.signal_types.includes(x.name)),true)}
  job.status='Saved'
 }
 if(action==='discard')job.status='Cancelled'
 if(action==='source')Object.assign(s,data,{next_fetch:now(data.hours)})
 if(action==='retention')retention=data.days
 if(action==='log')return log.find(x=>x.id===arg)
 if(action==='raw')return raw.find(x=>x.id===arg)
 if(action==='manual'){const added=save(s,[data]);s.last_manual=now();s.due=false;report(s,'Manual',1,added)}
 if(action==='bulk')for(const x of sources.filter(y=>data.ids.includes(y.id))){
  if(data.action==='Retag')x.tags=data.tags
  if(data.action==='Frequency'){x.hours=data.hours;x.next_fetch=now(data.hours)}
  if(x.status==='Manual only')continue
  if(data.action==='Pause')x.status='Paused'
  if(data.action==='Resume'){x.status='Active';x.failures=0;x.last_error=null}
  if(data.action==='Fetch now'){
   if(x===fail){failure();if(x.failures<5)x.status='Failing'}
   else {const vs=items(x.url);report(x,'Refresh',vs.length,save(x,vs))}
  }
 }
 return {message:'Demo updated'}
}

export {raw,sources}
