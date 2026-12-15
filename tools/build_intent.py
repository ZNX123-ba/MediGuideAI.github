"""Optional release tool: compress SmolLM2's token table and constrain next-token decoding."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import onnx
from onnx import helper as h, numpy_helper as nh, TensorProto as T

source = Path(sys.argv[1])
dest = Path(__file__).resolve().parents[1] / "docs" / "intent"
dest.mkdir(exist_ok=True)
path = source / "model_q4.onnx"
assert hashlib.sha256(path.read_bytes()).hexdigest()=="933577110303a2964096d19b6f15d3b4639bef7f99481ac0b61d9f3ad72f392a"
tokens=json.loads((source / "tokenizer.json").read_text())["model"]
m=onnx.load(path)
g=m.graph
table=next(x for x in g.initializer if x.name=="model.embed_tokens.weight")
w=nh.to_array(table)
scales=np.maximum(np.max(abs(w),axis=1,keepdims=True),1e-8)/127
labels=[tokens['vocab']['Ġ'+c] for c in 'preparation time documents companion location other'.split()]
g.initializer.remove(table)
g.initializer.extend([nh.from_array(np.rint(w/scales).astype('int8'),'words'),
                      nh.from_array(scales,'scales'),nh.from_array(w[labels].T,'labels')])
for n in list(g.node):
    if table.name in n.input:
        g.node.remove(n)
    elif n.name=='/lm_head/MatMul':
        n.input[1]='labels'
for i,node in enumerate([
    h.make_node('Gather',['words','input_ids'],['rows']),
    h.make_node('Gather',['scales','input_ids'],['sizes']),
    h.make_node('Cast',['rows'],['floats'],to=T.FLOAT),
    h.make_node('Mul',['floats','sizes'],['/model/embed_tokens/Gather/output_0'])]):
    g.node.insert(i,node)
g.output[0].type.tensor_type.shape.dim[-1].dim_value=len(labels)
del g.output[1:]
del g.value_info[:]
# Validate fused operators with ONNX Runtime.
import onnxruntime as ort
ort.InferenceSession(m.SerializeToString())
blob=m.SerializeToString()
size=32000000
files={f'smol-{i//size}.bin':blob[i:i+size] for i in range(0,len(blob),size)}
files['tokens.json']=json.dumps({k:tokens[k] for k in ('vocab','merges')},ensure_ascii=False,separators=(',',':')).encode()
for name,body in files.items():
    (dest/name).write_bytes(body)
manifest={name:dict(bytes=len(body),sha256=hashlib.sha256(body).hexdigest()) for name,body in files.items()}
(dest/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
