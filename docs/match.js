/* Browser counterpart of MiniLM's uncased WordPiece, pooling and similarity. */
function encode(text, vocab) {
  const tokens = [101]
  const words = text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').match(/[\p{L}\p{N}]+|[^\s\p{L}\p{N}]/gu) || []
  for (const word of words) {
    const sub = []
    let start = 0
    while (start < word.length) {
      let end = word.length > 100 ? 0 : word.length, id
      while (end > start) {
        id = vocab[(start ? '##' : '') + word.slice(start, end)]
        if (typeof id === 'number') break
        end--
      }
      if (end <= start) {sub.length = 0; sub.push(100); break}
      sub.push(id)
      start = end
    }
    tokens.push(...sub)
    if (tokens.length >= 255) break
  }
  return tokens.slice(0,255).concat(102)
}

async function loadMatcher(version='') {
  ort.env.wasm.numThreads = 1
  ort.env.wasm.wasmPaths = new URL('./', location.href).href
  const read = async name => {
    const asset = await fetch(name+version)
    if (!asset.ok) throw Error('Model download unavailable')
    return asset.arrayBuffer()
  }
  const [session, terms, matrix] = await Promise.all([
    read('model.onnx').then(buf=>ort.InferenceSession.create(new Uint8Array(buf), {executionProviders:['wasm']})),
    fetch('terms.json'+version).then(res=>res.json()), read('embeddings.bin').then(buf=>new Float32Array(buf))
  ])
  if(matrix.length !== terms.keys.length*5*384) throw Error('Incomplete index')
  return async text => {
    const tokens = encode(text,terms.vocab)
    const tensor = a => new ort.Tensor('int64',BigInt64Array.from(a,BigInt),[1,a.length])
    const y = await session.run({input_ids:tensor(tokens),attention_mask:tensor(tokens.map(()=>1)),token_type_ids:tensor(tokens.map(()=>0))})
    const h = y.last_hidden_state.data
    const pooled = new Float32Array(384)
    for(let i=0;i<h.length;i++) pooled[i%384]+=h[i]
    const norm = Math.hypot(...pooled) || 1
    const out = {}
    let i=0
    for(const key of terms.keys) {
      const scores=[]
      for(let j=0;j<5;j++){
        let dot = 0
        for(let k=0;k<384;k++) dot+=matrix[i++]*pooled[k]
        scores.push(dot/norm)
      }
      out[key]=scores
    }
    return out
  }
}
