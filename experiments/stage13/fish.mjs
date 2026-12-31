import {readFileSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
const base = resolve('local/p13')
process.env.HOME=process.env.USERPROFILE=process.env.APPDATA=base
const fish=await import(pathToFileURL(resolve('local/fish13/lib/index.js')))
const {days,questions}=JSON.parse(readFileSync(new URL('input.json',import.meta.url)))
const [port,key]=JSON.parse(readFileSync(resolve(base,'gateway')))
const store=fish.blank(), d={name:'fish',model:'deepseek-v4-flash',started:Date.now()/1000,writes:[],queries:[]}
const save=()=>writeFileSync(new URL('fish.json',import.meta.url),JSON.stringify(d,null,2))
for(const [i,text] of days.entries()){
 const at=new Date(Date.UTC(2025,0,i+1,12)).toISOString(),t=performance.now()
 const res=await fetch('http://127.0.0.1:'+port+'/fish/v1/chat/completions',{method:'POST',headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},body:JSON.stringify({model:d.model,messages:[{role:'system',content:fish.提炼系统('用户')},{role:'user',content:'1|'+at.slice(0,10)+' 用户说：'+text}]})})
 const raw=(await res.json()).choices[0].message.content
 const row=fish.解析提炼(raw,1)[0]
 if(row?.正文 && row.正文!=='跳过'){
 const imp=row.重要度??0.5
 store.memories.push({id:'f'+i,text:row.正文,at,createdAt:at,category:imp>=1?'stable_profile':'event',importance:imp,tags:row.词,事实键:row.键,source:'档案',emotion:null,reinforcedAt:null,lastReinforcedDay:null})
 fish.按键收敛(store,'benchmark')
 }
 d.writes.push({day:i+1,result:row??null,seconds:(performance.now()-t)/1000})
 save()
}
for(const q of questions){
 const t=performance.now(), hits=fish.recall(structuredClone(store),q,Date.UTC(2025,0,30,13),'bench13').selected
 d.queries.push({q,context:hits.slice(0,4).map(x=>x.m.text).join('\n').slice(0,900),seconds:(performance.now()-t)/1000})
}
d.finished=Date.now()/1000
save()
