import {offlineOps} from "./operationsDemo"
import {offlineGrowth} from './growthDemo'
import {offlineSales} from './salesDemo'
import {offlinePartners} from "./partnersDemo"
import {offlineMail} from "./mailDemo"
import {offlineDrafts} from "./draftsDemo"
import {offlineContacts} from "./contactsDemo"
import {offlineEngine} from './engineDemo'
import {offlineProjects} from './projectsDemo'
import {offlineProfile} from "./profileDemo"
import {offlineTypes} from './typesDemo'
import {offlineKnowledge} from './knowledgeDemo'
import {offline} from './masterDemo'
import {createRoot} from 'react-dom/client'
const members = ['Admin','Manager','Executive'].map((role,i)=>({
  id:String(i+1),name:'Demo '+role,role,email:role.toLowerCase()+'@example.com',
  platform_admin:i===0,commercial_owner:i===1,active:true,must_change:false
}))
const passwords = new Map(members.map(m=>[m.id,'Stage28DemoOnly']))
let current: Member|null = null
let zone = 'Asia/Kolkata'
async function api(path:string,data?:any,method='POST'){
 if(path==='logout'){current=null;return}
 if(path==='login'){
  const m=members.find(m=>m.active&&m.email===data.email.trim().toLowerCase())
  if(!m||passwords.get(m.id)!==data.password)throw Error('Check the demo email and password.')
  current=m;return
 }
 if(!current)throw Error('Sign in first.')
 if(path==='me')return {user:{...current},workspace:'Introspective Market Research Pvt. Ltd.',timezone:zone}
 if(path==='password'){
  if(data.current!==passwords.get(current.id))throw Error('Current password is incorrect.')
  if(data.current===data.password)throw Error('Choose a different password.')
  passwords.set(current.id,data.password)
  current.must_change=false;return
 }
 if((path.startsWith('discovery/')||path==='providers')&&!current.must_change)return offlineContacts(path,data,current)
 if((path.startsWith('sales')||path.startsWith('studio'))&&!current.must_change)return structuredClone(offlineSales(path,data,current,members))
 if(path.startsWith("ops")&&!current.must_change)return offlineOps(path,data,current)
 if(path.startsWith('growth')&&!current.must_change)return offlineGrowth(path,data,current,members)
 if(path.startsWith('partners')&&!current.must_change)return offlinePartners(path,data,current,members)
 if(path.startsWith('mail')&&!current.must_change)return offlineMail(path,data,current)
 if(path.startsWith('drafts')&&!current.must_change)return offlineDrafts(path,data,current)
 if(path.startsWith('engine')&&!current.must_change)return offlineEngine(path,data,current)
 if(path.startsWith('projects')&&!current.must_change)return offlineProjects(path,data,method,current)
 if(path.startsWith('profile')&&!current.must_change)return offlineProfile(path,data,current)
 if(path.startsWith('types/')&&!current.must_change)return offlineTypes(path,data,method,current)
 if(path.startsWith('knowledge/')&&!current.must_change)return offlineKnowledge(path,data,method,current)
 if(path.startsWith('master/')&&!current.must_change)return offline(path,data,method,current)
 if(current.must_change||current.role==='Executive')throw Error('Access denied.')
 if(path==='team'&&!data)return structuredClone(members)
 if(current.role!=='Admin')throw Error('Access denied.')
 if(path==='settings'){
  if(data){zone=data.timezone;return}
  return {zones:Array.from(new Set(['Asia/Kolkata','UTC',...Intl.supportedValuesOf('timeZone')])).sort()}
 }
 if(path==='platform')return {vector:'offline'}
 if(path==='team'||path.startsWith('team/')){
  let target
  if(method==='PATCH'){
   target=members.find(m=>m.id===path.split('/')[1])
   if(!target||target===current)throw Error('Select another member.')
  }else{
   const email=data.email.toLowerCase().trim()
   if(members.some(m=>m.email===email))throw Error('Email already in use.')
   target={id:String(members.length+1),email,name:data.name,must_change:true}
   passwords.set(target.id,data.password)
   members.push(target)
  }
  if(data.commercial_owner)members.forEach(m=>m.commercial_owner=false)
  Object.assign(target,{active:data.active,commercial_owner:data.commercial_owner,role:data.role,platform_admin:data.role==='Admin'})
  return
 }
 throw Error('This feature needs the live workspace.')
}
