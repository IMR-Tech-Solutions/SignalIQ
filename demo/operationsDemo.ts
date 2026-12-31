const companies=[{id:'c',name:'Meridian Solar'}],services=[{id:'s',title:'Site selection'}],top=[{company_id:'c',company:'Meridian Solar',title:'Plans a second manufacturing site',score:85,parts:{fit:91,freshness:96,sources:75}}]
const content:any[]=[{id:'v',title:'Choosing an industrial location',data:{reach:1850},enquiries:1,qualified:0}]
const enquiries:any[]=[{company:'Meridian Solar',contact:'Sam',stage:'Nurture',data:{source:'Instagram',asked:'Which region has the strongest supplier base?'}}]
export function offlineOps(path:string,d:any,u:any){
 if(d){
 if(d.op==='content')content.unshift({id:crypto.randomUUID(),title:d.topic,data:d,enquiries:0,qualified:0})
 else if(d.op==='enquiry')enquiries.unshift({company:companies[0].name,contact:d.contact,stage:'Nurture',data:d})
 else throw Error('Use the server build for this action. The offline preview supports logging content and enquiries.')
 return {message:'Offline simulation saved'}
 }
 if(path.startsWith('ops/account/'))return {company:'Meridian Solar',facts:['Solar component manufacturer'],timeline:top}
 return {companies,services,top,ranked:top,weights:{fit:30,freshness:20},limit:20,digest:{approvals:1,due:[],alerts:top,replies:[],overdue:[]},internal:[],tasks:[],steps:[],results:[],outcomes:[],contacts:[],calls:[],templates:[],experiments:[],phones:[],countries:{},watch:[{title:'Meridian Solar',state:'Open'}],chains:[],types:['Published insight'],threshold:60,assets:[{title:'Manufacturing site guide',state:'Shareable'}],deals:[],events:[],counts:{industry:[{name:'Solar',sends:7,replies:1,rate:null}]},minimum:20,suggestions:[],decisions:[],cost:{},calendars:[{provider:'Gmail'},{provider:'Microsoft'}],CRM:{},API:{},Webhook:{},sync:[],sessions:[],members:[u],target:2,associations:[],seeds:['Site selection'],topics:[],content,enquiries,sources:['Instagram','Website','Referral','Other'],ideas:[{topic:'Selecting a manufacturing hub',evidence:enquiries[0].data.asked}]}
}
