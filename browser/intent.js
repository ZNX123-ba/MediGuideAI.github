// Local SmolLM2-Instruct worker. The only output is one of six prompt topics.
importScripts("ort.wasm.min.js")
ort.env.wasm.numThreads = 1
ort.env.wasm.wasmPaths = new URL("./", self.location.href).href
const system = `Identify the topic of a hospital visitor's last question. Choose preparation, time, documents, companion, location or other.
Fasting? Topic: preparation
When will it end? Topic: time
My paperwork? Topic: documents
Who can come with me? Topic: companion
What floor? Topic: location
Unrelated? Topic: other`
function tokenizer({vocab,merges}) {
  // Individual digits, then GPT-2 byte-level BPE. Encode role delimiters separately.
  const ranks = new Map(merges.map((m,i)=>[m,i]))
  const encoder = new TextEncoder()
  let extra = 256
  const alphabet = Array.from({length:256},(_,b)=>String.fromCodePoint(
    (b>=33 && b<=126) || (b>=161 && b<=172) || b>=174 ? b : extra++))
  function word(piece) {
    let parts = Array.from(encoder.encode(piece),b=>alphabet[b])
    while(parts.length>1) {
      let rank = Infinity
      for(let i=1;i<parts.length;i++){
        const r = ranks.get(parts[i-1]+" "+parts[i])
        if(r<rank) rank=r
      }
      if(!Number.isFinite(rank)) break
      const merged=[]
      for(let i=0;i<parts.length;i++){
        if(parts[i]+" "+parts[i+1]===merges[rank]) merged.push(parts[i]+parts[++i])
        else merged.push(parts[i])
      }
      parts=merged
    }
    return parts.map(p=>vocab[p])
  }
  return text=>text.split(/(\p{N})/u).flatMap(part=>
    (part.match(/'s|'t|'re|'ve|'m|'ll|'d| ?\p{L}+| ?\p{N}+| ?[^\s\p{L}\p{N}]+|\s+(?!\S)|\s+/gu)||[]).flatMap(word))
}

async function load() {
  const manifest=await (await fetch("intent/manifest.json"+self.location.search)).json()
  async function read(file) {
    const res=await fetch("intent/"+file+"?v="+manifest[file].sha256.slice(0,12))
    if(!res.ok) throw Error("Missing model asset")
    const bytes=new Uint8Array(await res.arrayBuffer())
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),v=>v.toString(16).padStart(2,"0")).join("")
    if(hash!==manifest[file].sha256) throw Error("Incomplete local model")
    return bytes
  }
  const encode=tokenizer(JSON.parse(new TextDecoder().decode(await read("tokens.json"))))
  const names=Object.keys(manifest).filter(k=>k.endsWith(".bin")).sort()
  const model=new Uint8Array(names.reduce((n,k)=>n+manifest[k].bytes,0))
  let offset=0
  for(const name of names) {
    const chunk=await read(name)
    model.set(chunk,offset)
    offset+=chunk.length
    postMessage({progress:Math.round(100*offset/model.length)})
  }
  const session=await ort.InferenceSession.create(model,{executionProviders:["wasm"]})
  const start=[1,...encode("system\n"+system),2,...encode("\n"),1]
  const end=[2,...encode("\n"),1,...encode("assistant\nTopic:")]
  const tensor=values=>new ort.Tensor("int64",BigInt64Array.from(values,BigInt),[1,values.length])
  return async ({visit,previous,question})=>{
    const message="user\nVisit: "+visit.slice(0,100)+". Previous: "+previous.slice(-100)+"\nQuestion: "+question.slice(0,200)
    const ids=[...start,...encode(message),...end]
    const feeds={input_ids:tensor(ids),attention_mask:tensor(ids.map(()=>1)),position_ids:tensor(ids.map((_,i)=>i))}
    for(const key of session.inputNames.slice(3)) feeds[key]=new ort.Tensor("float32",new Float32Array(),[1,3,0,64])
    const result=await session.run(feeds,["logits"])
    // Offset inherent next-word frequency bias, estimated on neutral demo questions.
    const bias=[0,1.1,8,4.8,5.6,5]
    const logits=Array.from(result.logits.data.slice(-6),(v,i)=>v+bias[i])
    const top=Math.max(...logits)
    return logits.indexOf(top)
  }
}

load().then(classify=>{
  self.onmessage=async ({data})=>{
    try {postMessage({turn:data.turn,topic:await classify(data)})}
    catch {postMessage({failed:true})}
  }
  postMessage({ready:true})
}).catch(()=>postMessage({failed:true}))
