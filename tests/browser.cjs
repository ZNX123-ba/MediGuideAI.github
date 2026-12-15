const path = require('node:path')
process.chdir(path.resolve(__dirname, '../docs'))
const {loadPyodide}=require('../docs/pyodide.js')
const fs=require('fs')
const assert=require('assert')
;(async()=>{
const py=await loadPyodide({indexURL:process.cwd()+'/'}), files=JSON.parse(fs.readFileSync('guide.json'))
for(const dir of ["mediguide","skills","data"])py.FS.mkdirTree(py.FS.cwd()+"/"+dir);
for(const [path,body] of Object.entries(files))py.FS.writeFile(path,body)
py.runPython(files["bridge.py"])
const run=py.globals.get('respond')
const lib=require(process.cwd()+'/ort.wasm.min.js')
const read=async n=>new Response(fs.readFileSync(n))
const get=Function('ort','location','fetch',fs.readFileSync("match.js","utf8")+";return loadMatcher()")
const match=await get(lib,{href:'file://'+process.cwd()+'/'},read)
async function query(data,path='/api/chat') {
 let result=JSON.parse(run(path,JSON.stringify(data)))
 if(result.encode)result=JSON.parse(run(path,JSON.stringify({...data,similarities:await match(result.encode)})))
 return result
}
for(const [msg,key] of [['I need my annual glaucoma check','KB052'],['My GP told me to see someone because my thyroid labs came back abnormal','KB024'],['I want to book a vaccine for my toddler','KB060'],['I see blood when I pee','R011'],['I have acid reflux and nausea. My doctor referred me to a specialist. I feel stable right now.','KB010'],['My doctor found protein in my pee several times','KB014']]){
 const r=await query({message:msg})
 console.log(msg,r.reply.split('\n')[1])
 assert(r.reply.includes(key))
}
const clinics=await query({},'/api/departments'),services=await query({},'/api/services')
assert.equal(clinics.length,17)
assert.equal(services.length,26)
for(const [service] of services){
 const r=await query({booking:{clinic:'Cardiology',service,time:'10:00',day:'Monday',sedated:false}})
 assert(r.reply.includes(service)&&r.reply.includes('5. Navigation'))
}
for(const line of files['data/knowledge_base.jsonl'].trim().split('\n')){
 const k=JSON.parse(line).id
 assert.equal((await query({query:k},'/api/search'))[0].id,k)
}
const scenario = "I am a 28-year-old female withrecurring upper stomach pain andbloating after meals for two weeksNo severe pain or fever. Whichdepartment should I book, and howdo I make an appointment?"
for(const phrase of ['weeksNo','weeks No','weeks. No','weeksno','weeksNO','weeks\nNo','weeksNow','weeks. I have','weeksNo relief from']) {
 const reply = (await query({message:scenario.replace('weeksNo',phrase)})).reply
 console.log(phrase,reply.split('\n')[1])
 assert(reply.includes(['weeksNow','weeks. I have','weeksNo relief from'].includes(phrase)?'[E01]':'[KB009]'))
}
const extra=await query({message:scenario+" But I vomited blood."})
assert(extra.reply.includes("R007"))
const library=await query({},'/api/files')
assert.equal(library.length,13)
for(const file of library){
 const [doc]=await query({query:file},'/api/search')
 assert(doc.reference_text && doc.id===file && !/https?:/.test(doc.reference_text))
}
for(const r of JSON.parse(files["data/routing_rules.json"])){
 const result=await query({message:r.utterance})
 assert(result.reply.includes("["+r.id+"]"),r.id)
}
for(const f of ['knowledge_base.jsonl','first_visit.jsonl','service_directory.jsonl']){
 for(const line of files["data/"+f].trim().split("\n")){
  const row=JSON.parse(line),id=row.id||row.service_id
  const [record]=await query({query:id},'/api/search')
  assert.equal(record.id,id)
  assert(!/https?:/.test(JSON.stringify(record)))
  if(row.service_id){
   const pack=await query({booking:{clinic:"TEST_ONLY",service:id,day:'Friday',time:'09:00'}})
   assert(pack.reply.includes(row.preparation) && pack.reply.includes(row.companion))
   assert(!pack.reply.includes("https:"))
  }
 }
}
const [ecg]=await query({query:"Resting ECG"},'/api/search')
assert.equal(ecg.id,"SVC011")
assert(ecg.related.includes("KB001"))
assert.equal((await query({query:"SVC999"},'/api/search')).length,0)
const ct=await query({message:"How should I prepare for CT?"})
assert(ct.reply.includes("contrast"))
assert((await query({message:"with contrast",session:ct.session})).reply.includes("SVC006"))
console.log('QA passed')
})().catch(e=>{console.error(e);process.exitCode=1})
