// Offline controls and isolated fictional records for interface review.
type AnyRow=Record<string,any>
const days=(n:number)=>new Date(Date.now()-n*86400000).toISOString().slice(0,10)
const policy={days:7,review_at:70,merge_at:95,verify_days:90}
const providers=['Manual','Hunter.io','Apollo','Prospeo'].map(name=>({name,reuse:'Unchecked'}))
const segments:AnyRow[]=[],kinds:AnyRow[]=[],sources:AnyRow[]=[],history:AnyRow[]=[]
const companies:AnyRow[]=[],contacts:AnyRow[]=[],signals:AnyRow[]=[],reviews:AnyRow[]=[]
const data:Record<string,AnyRow[]>={companies,contacts,signals,reviews}
const identity=(s:string)=>s.toLowerCase().replace(/[^a-z0-9]+/g,' ').trim().replace(/ (pvt ltd|inc|ltd|limited)$/,'')
let id=0
function similar(a:AnyRow,b:AnyRow){
 const vec=(r:AnyRow)=>new Set(identity(r.headline+' '+r.summary).split(' '))
 const x=vec(a),y=vec(b)
 return [...x].filter(k=>y.has(k)).length/Math.sqrt(x.size*y.size)
}
function insert(tab:string,d:AnyRow,manual?:AnyRow|null){
 const next=()=>String(++id)
 const c=companies.find(r=>r.id===d.company_id)
 let r
 if(tab==='companies'){
  if(d.domain)d.domain=new URL(d.domain.includes('://')?d.domain:'https://'+d.domain).hostname.replace(/^www\./,'')
  r=companies.find(x=>d.domain&&d.domain===x.domain)||companies.find(x=>identity(x.legal_name)===identity(d.legal_name)&&identity(x.country)===identity(d.country))
  if(r)Object.assign(r,{...d,...r})
  else companies.push({...d,id:next()})
 } else if(tab==='contacts'){
  if(d.email)d.email=d.email.toLowerCase()
  if(d.email&&!d.found)throw Error('Enter a date found.')
  if(d.status!=='Unverified'&&(!d.verified||!d.verifier))throw Error('Enter the verification date and verifier.')
  if(!providers.some(x=>x.name===d.provider))providers.push({name:d.provider,reuse:'Unchecked'})
  r=contacts.find(x=>x.email&&x.email===d.email)
  const person=r||contacts.find(x=>x.company_id===c.id&&identity(d.full_name)===identity(x.full_name))
  const cid=person?.id||next()
  if(d.email)history.unshift({...d,id:cid})
  if(r){if(!['Bounced','Opted out'].includes(r.status)&&(!r.verified||d.verified>=r.verified||['Bounced','Opted out'].includes(d.status)))Object.assign(r,d)}
  else contacts.push({...d,id:cid})
  r=person
 } else {
  let type=kinds.find(x=>x.kind.toLowerCase()===d.kind.toLowerCase())
  if(!type){type={kind:d.kind,freshness:Number(d.freshness)};kinds.push(type)}
  Object.assign(d,type)
  if(manual===undefined){
   const events=signals.filter(x=>x.company_id===d.company_id)
   const exact=sources.find(x=>x.observation.company_id===d.company_id&&(x.url===d.source||x.observation.headline===d.headline&&x.observation.summary===d.summary))
   r=events.find(x=>x.id===exact?.id)||events.find(x=>x.kind===d.kind&&Math.abs(Date.parse(x.event_date)-Date.parse(d.event_date))/86400000<=policy.days)
   if(!r&&events.length){
    const candidate=events.sort((a,b)=>similar(b,d)-similar(a,d))[0]
    const score=similar(candidate,d)
    if(score*100>=policy.merge_at)r=candidate
    else if(score*100>=policy.review_at){
      if(!reviews.some(x=>x.incoming.source===d.source))reviews.push({id:next(),candidate_id:candidate.id,incoming:d,similarity:score})
      return {action:'Pending review'}
    }
   }
  }else r=manual
  if(r){
    if(!r.sources.split(' ').includes(d.source)){
     r.sources+=' '+d.source
     r.confidence=r.confidence==='Low'&&d.confidence!=='High'?'Medium':'High'
    }
    if(d.event_date<r.event_date)r.event_date=d.event_date
  }
  const eid=r?.id||next()
  if(!r){const {source,...fields}=d;signals.unshift({...fields,id:eid,sources:source,lifecycle:'New'})}
  if(!sources.some(x=>x.id===eid&&x.url===d.source))sources.unshift({id:eid,url:d.source,observation:{...d}})
 }
 return {action:r?'Merged':'Created'}
}
export function offline(path:string,d:AnyRow|undefined,method:string,actor:AnyRow){
 const [route,query]=path.split('?')
 const [,tab,uid]=route.split('/')
 if(tab==='meta')return structuredClone({providers,kinds,companies,policy,pending:reviews.length,segments:segments.filter(x=>x.member===actor.id)})
 if(d){
  if(tab==='segments'){
   const entry={...d,member:actor.id}
   const prev=segments.find(x=>x.name===entry.name&&x.member===actor.id)
   if(prev)Object.assign(prev,entry);else segments.push(entry)
   return {action:'Saved'}
  }
  if(!actor.platform_admin)throw Error('Platform Admin required.')
  if(tab==='policy'){
    if(+d.merge_at<+d.review_at)throw Error('Check thresholds.')
    Object.assign(policy,Object.fromEntries(Object.entries(d).map(([k,v])=>[k,+v])))
    return {}
  }
  if(tab==='providers'){providers.find(x=>x.name===d.name)!.reuse=d.reuse;return {}}
  if(tab==='reviews'){
    const r=reviews.splice(reviews.findIndex(x=>x.id===uid),1)[0]
    return insert('signals',r.incoming,d.same?signals.find(x=>x.id===r.candidate_id):null)
  }
  if(method==='PATCH'){signals.find(x=>x.id===uid)!.lifecycle=d.state;return {}}
  return insert(tab,d)
 }
 if(uid)return (tab==='contacts'?history:sources).filter(x=>x.id===uid)
 const f=new URLSearchParams(query)
 const items:AnyRow[]=data[tab].map(x=>{
 if(tab==='companies')return {...x,contacts:new Set(contacts.filter(y=>y.company_id===x.id).map(y=>y.id)).size,signals:signals.filter(y=>y.company_id===x.id).length}
 if(tab==='reviews')x={...signals.find(y=>x.candidate_id===y.id),...x}
 const c=companies.find(y=>y.id===x.company_id)!
 const shared={already_client:c.already_client,company:c.legal_name,industry:c.industry}
 if(tab==='contacts')return {...x,...shared,next_step:!x.email?'No email':['Bounced','Invalid','Opted out'].includes(x.status)?'Blocked':!x.verified?'Verify':x.verified<days(policy.verify_days)?'Re-verify':x.status==='Risky'?'Review':'Reusable'}
 return {...x,...shared,country:c.country,city:c.city,lifecycle:x.lifecycle!=='Archived'&&x.event_date<days(x.freshness)?'Stale':x.lifecycle}
 })
 const rows=items.filter(x=>Array.from(f).every(([k,v])=>{
  if(!v||['offset','limit'].includes(k))return true
  const dt=x.last_contacted||x.event_date
  if(k==='start'||k==='end')return dt&&(k==='start'?dt>=v:dt<=v)
  if(['company_id','status','next_step','lifecycle','confidence'].includes(k))return x[k]===v
  return (k==='q'?Object.values(x).join(' '):String(x[k]||'')).toLowerCase().includes(v.toLowerCase())
 }))
 if(tab==='signals')rows.sort((x,y)=>y.event_date.localeCompare(x.event_date))
 const start=Number(f.get('offset'))
 return structuredClone({rows:rows.slice(start,start+Number(f.get('limit'))),total:rows.length})
}
const source='Fictional demonstration record'
for(const [i,[legal_name,industry,city,country]] of [
 ['Demo Solara','Energy','Pune','India'],['Demo Velora','Healthcare','London','United Kingdom'],['Demo Meridian','Retail','Mumbai','India'],['Demo Tessera','Manufacturing','Berlin','Germany']
].entries())insert('companies',{legal_name,industry,city,country,region:['Maharashtra','England','Maharashtra','Berlin'][i],domain:'company'+i+'.example.com',source})
for(const [i,status] of ['Valid','Risky','Unverified','Valid'].entries())insert('contacts',{company_id:companies[i].id,full_name:'Demo contact '+(i+1),title:'Director',role:'Strategy',country:companies[i].country,provider:'Manual',source,email:'contact'+i+'@example.com',found:days(125),status,...(i===2?{}:{verified:days(i===3?100:3),verifier:'Demo'})})
for(const [i,headline] of ['New solar panel plant in Pune','Clinical equipment launch','New retail outlet in Mumbai','Manufacturing partnership','Solar storage product launch'].entries()){
 const d={company_id:companies[i%4].id,kind:['Geographical expansion or new facility','New product launch','Geographical expansion or new facility','Partnership','New product launch'][i],headline,summary:i===0?'Demo Solara adds a solar panel production line in Pune':headline+' · fictional demonstration',source:'https://example.com/demo/'+i,confidence:i%2?'High':'Medium',event_date:days(i*i*3+1),freshness:30}
 insert('signals',d)
 if(i===0)insert('signals',{...d,source:'https://example.com/demo/alternate',headline:'Solar panel factory in Pune',event_date:days(20),summary:'Demo Solara adds a solar panel production line in India'})
}

export {insert,companies,signals,contacts,history,providers,policy}
