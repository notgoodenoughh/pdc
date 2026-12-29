// Изолированный Worker, один декодер. Тот же адаптер для Node.
async function engine(wasm, model, vad, beam=1) {
  if (!WebAssembly.validate(wasm)) throw Error('WASM SIMD')
  const {instance} = await WebAssembly.instantiate(wasm,{env:{now:()=>performance.now()/1000}})
  const x = instance.exports
  function put(bytes) {
    const p=x.tinyasr_alloc(bytes.length)
    new Uint8Array(x.memory.buffer,p,bytes.length).set(bytes)
    return p
  }
  const err=x.tinyasr_alloc(256), lang=put(new TextEncoder().encode('ru\0'))
  const a=put(model), v=put(vad)
  const m=x.tinyasr_load(a,model.length,v,vad.length,err,256)
  x.tinyasr_dealloc(a,model.length)
  x.tinyasr_dealloc(v,vad.length)
  if (!m) throw Error('model')
  return pcm=>{
    if (!pcm.length || pcm.length>16000*60) throw Error('duration')
    const start=performance.now(), words=[]
    const f=x.tinyasr_file_new(m,lang,beam,err,256)
    if(!f) throw Error('decoder')
    function drain(){
      for(let r;(r=x.tinyasr_file_next(f));){
        const bytes=new Uint8Array(x.memory.buffer,r)
        words.push(...JSON.parse(new TextDecoder().decode(bytes.subarray(0,bytes.indexOf(0)))))
      }
    }
    try {
      const p=put(new Uint8Array(pcm.buffer,pcm.byteOffset,pcm.byteLength))
      x.tinyasr_file_push(f,p,pcm.length)
      x.tinyasr_dealloc(p,pcm.byteLength)
      drain()
      x.tinyasr_file_finish(f)
      drain()
      const text=words.map(w=>w.text).join(' ').trim()
      return {text,language:'ru',model:'tinyasr-c2e03f26',status:text?'ok':'empty',
        ms:Math.round(performance.now()-start),memory:x.memory.buffer.byteLength}
    } finally { x.tinyasr_file_free(f) }
  }
}
if(typeof module!=='undefined') module.exports=engine
else {
  let recognize
  self.onmessage=async({data})=>{
    try {
      if(data.pcm) return postMessage(recognize(data.pcm))
      async function get(name,hash){
        const response=await fetch('/voice/assets/c2e03f26/'+name)
        if(!response.ok) throw Error('download')
        const bytes=await response.arrayBuffer()
        const digest=await crypto.subtle.digest('SHA-256',bytes)
        if(Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('')!==hash)
          throw Error('integrity')
        if(name.endsWith('.gz')){
          const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
          return new Uint8Array(await new Response(stream).arrayBuffer())
        }
        return new Uint8Array(bytes)
      }
      recognize=await engine(await get('tinyasr.wasm','feaf674f85b66ff80243397f3c10f103d5eef92ffae277490601ea45af2eb0e7'),
        await get('en-ru-uk.tzf.gz','5215d4e6c90b9c119f1267862d83833ba5b6ea9c28c5df4ebefe4265e26f2f53'),
        await get('silero_vad.onnx.gz','4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13'))
      postMessage({status:'ready'})
    } catch { postMessage({status:'error'}) }
  }
}
