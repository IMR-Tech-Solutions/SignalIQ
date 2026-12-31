import schema from './profile_fields.json'
import seeds from './seeds.json'
type R=Record<string,any>
let seq=0
const id=()=>String(++seq),now=()=>new Date().toISOString(),sections:R=structuredClone(schema),entries:R[]=[],history:R={},sources:R[]=[],queue:R[]=[],matches:R[]=[]
let policy:R={enabled:false,provider:'OpenAI',threshold:80}
function store(d:R,actor:string){
 const old=entries.find(x=>x.id===d.id)
 if(old&&old.version!==d.version)throw Error('Reopen the latest entry.')
 if(!Object.keys(d.data).length)throw Error('Add at least one field.')
 const x={...d,id:d.id||id(),updated_at:now(),version:(d.version||0)+1}
 let parent=x.parent_id
 while(parent){if(parent===x.id)throw Error('Circular service hierarchy.');parent=entries.find(y=>y.id===parent)?.parent_id}
 if(!history[x.id])history[x.id]=[]
 history[x.id].unshift(structuredClone({at:now(),actor,reason:d.reason,previous:old,current_value:x}))
 if(old)Object.assign(old,x);else entries.unshift(x)
 return x
}
const defaults={evidence:'Fictional example only',evidence_date:now().slice(0,10),active:true,related:[],triggers:[],shareable:true,reason:'Demo entry'}
store({...defaults,section:'Identity',title:'Sample company · fictional',data:{'Legal name':'Sample Company','Website':'https://example.com','Brand names':'Sample'}},'Demo Manager')
store({...defaults,section:'Services',title:'Sample market assessment',data:{'Full description':'A fictional service for exploring the catalogue.','One-line description':'Test a launch opportunity in a new market.','Buyer roles':'Head of product','Owner':'Demo Manager'},triggers:[{kind:'Signal',name:'New product launch',reason:'Assess demand ahead of market entry.',pitch:'Compare buyer needs and adoption barriers.\nIdentify the segments most likely to adopt.'}]},'Demo Manager')
store({...defaults,section:'Services',title:'Buyer interviews',data:{'One-line description':'Explore how purchasing teams compare suppliers.'},triggers:[{kind:'Signal',name:'New product launch',reason:'Identify purchasing criteria.',pitch:'Understand how buyers shortlist products.'}]},'Demo Manager')
entries.reverse()
function proposal(name:string){
 const s={id:id(),title:name,status:'Ready',created_at:now()}
 sources.unshift(s)
 queue.push({id:id(),source_id:s.id,source_title:name,section:'Capabilities',field:'Languages',excerpt:'English and Hindi · fictional sample only'})
}
proposal('Sample capability deck · fictional')
export function offlineProfile(path:string,d:R={},u:R){
 const [,op,key]=path.split('/')
 const editor=u.role!=='Executive'
 if(!op)return structuredClone({demo:true,sections,policy,entries:entries.filter(x=>editor||x.shareable||x.section==='Services'),signals:[],types:seeds.map(x=>x.name),usage:{},matches:matches.filter(x=>x.actor===u.id||u.role==='Manager'),queue:editor?queue:[],sources:editor?sources:[]})
 if(op==='history')return history[key]
 if(op==='schema'){if(!sections[d.section])sections[d.section]=[];if(!sections[d.section].includes(d.field))sections[d.section].push(d.field)}
 if(op==='policy')policy={...d,enabled:false}
 if(op==='import'){if(!d.signature)proposal(d.url||d.title);return {id:id()}}
 if(op==='entry'||op==='reject'){
  const candidate=d.candidate||key
  if(candidate&&u.role!=='Manager')throw Error('Manager approval required.')
  if(op==='entry')store(d,u.name)
  if(candidate){const index=queue.findIndex(x=>x.id===candidate);if(index>=0)queue.splice(index,1)}
 }
 if(op==='match'){
  const options=entries.filter(x=>x.section==='Services'&&x.active)
  const result=options.flatMap(x=>x.triggers.filter((m:R)=>m.name.toLowerCase()===d.name.toLowerCase()&&m.kind===d.kind).map((m:R)=>({id:x.id,title:x.title,reason:m.reason,pitch:m.pitch,score:85}))).filter(x=>x.score>=policy.threshold).slice(0,3)
  const row={...d,id:id(),actor:u.id,trigger_name:d.name,candidates:options.map(x=>x.id),created_at:now(),result,status:result.length?'Simulated match':'No service fits'}
  matches.unshift(row);return row
 }
 if(op==='override')Object.assign(matches.find(x=>x.id===key)!,{override_id:d.service,reason:d.reason,reviewed:false})
 if(op==='review')matches.find(x=>x.id===key)!.reviewed=true
 return {message:'Demo updated'}
}
export {entries}
