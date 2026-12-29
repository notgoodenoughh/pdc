const fs=require('fs'), z=require('zlib'), engine=require('../app/core/speech.js')
const read=name=>fs.readFileSync('private/tinyasr/'+name)
const load=name=>z.gunzipSync(read('models/'+name+'.gz'))
async function test(){
 const start=performance.now()
 const recognize=await engine(read('web/tinyasr.wasm'),load('en-ru-uk.tzf'),load('silero_vad.onnx'),Number(process.argv[2]||1))
 console.log('load',performance.now()-start)
 const results=[]
 for(let i=0;i<2*fs.readFileSync('qa/phrases.md','utf8').trim().split('\n').length;i++){
  const wav=fs.readFileSync('private/phrases/'+i+'.wav')
  const offset=wav.indexOf('data')+8
  const pcm=Float32Array.from(new Int16Array(wav.buffer,wav.byteOffset+offset,(wav.length-offset)/2),v=>v/32768)
  const r=recognize(pcm)
  console.log(i,r.ms,r.text)
  results.push({...r,seconds:pcm.length/16000})
 }
 console.log(process.resourceUsage(),recognize(new Float32Array(32000)))
 fs.writeFileSync('private/recognition'+(process.argv[2]||1)+'.json',JSON.stringify(results))
}
test()
