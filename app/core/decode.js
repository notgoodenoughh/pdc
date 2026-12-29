// Один запрос, PCM float32 mono 16 кГц через stdin. Только JSON в stdout.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib')
const engine=require('./speech.js')
async function run(){
 const pcm=fs.readFileSync(0)
 if(!pcm.length || pcm.length%4 || pcm.length>3840000) throw Error()
 const folder=path.join(process.env.PDC_DATA,'speech','c2e03f26')
 const read=name=>fs.readFileSync(path.join(folder,name))
 const load=name=>zlib.gunzipSync(read(name),{maxOutputLength:128*1024*1024})
 const start=performance.now()
 const recognize=await engine(read('tinyasr.wasm'),load('en-ru-uk.tzf.gz'),load('silero_vad.onnx.gz'))
 const loadMs=Math.round(performance.now()-start)
 const result=recognize(new Float32Array(pcm.buffer,pcm.byteOffset,pcm.length/4))
 process.stdout.write(JSON.stringify({...result,loadMs,usage:process.resourceUsage()}))
}
run().catch(()=>{process.exitCode=1})
