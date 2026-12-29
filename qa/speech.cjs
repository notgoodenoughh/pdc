const fs=require('fs'),assert=require('assert')
module.exports=async(page,url,iphone)=>{
 page.on('pageerror',e=>console.log(e.message))
 page.on('console',m=>{if(m.type()==='error')console.log(m.text().slice(0,150))})
 await page.goto(url+'/voice/')
 page.setDefaultTimeout(25000)
 const wav=fs.readFileSync('private/phrases/1.wav').toString('base64')
 const result=await page.evaluate(async data=>{
   const w=new Worker('/voice/assets/c2e03f26/speech.js')
   const call=msg=>new Promise((resolve,reject)=>{
     w.onerror=()=>reject(Error('worker'))
     w.onmessage=e=>resolve(e.data)
     w.postMessage(msg)
   })
   const start=performance.now()
   if((await call({})).status!=='ready')throw Error('load')
   const load=performance.now()-start
   const audio=Uint8Array.from(atob(data),c=>c.charCodeAt(0))
   console.log('media',typeof MediaRecorder)
   const offset=new TextDecoder('latin1').decode(audio).indexOf('data')+8
   const raw=Float32Array.from(new Int16Array(audio.buffer,offset,(audio.length-offset)/2),v=>v/32768)
   const a=!(window.OfflineAudioContext||window.webkitOfflineAudioContext)?{duration:raw.length/16000,getChannelData:()=>raw}:await new (window.OfflineAudioContext||window.webkitOfflineAudioContext)(1,1,16000).decodeAudioData(audio.buffer)
   const pcm=a.getChannelData(0)
   const cold=await call({pcm}),warm=await call({pcm})
   w.terminate()
   return {load,cold,warm,duration:a.duration}
 },wav)
 console.log(result)
 assert(result.warm.text.includes('2300'))
 if(!await page.evaluate(()=>!!((window.OfflineAudioContext||window.webkitOfflineAudioContext)&&window.MediaRecorder))){
   console.log('NO MediaRecorder/OfflineAudioContext on this build')
   return
 }
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
 await page.evaluate(()=>{
   Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia:async()=>{throw new DOMException('denied','NotAllowedError')}}})
 })
 await page.route('**/en-ru-uk.tzf.gz',route=>route.abort())
 await page.click('#mic')
 await page.waitForFunction(()=>document.querySelector('#speechState').textContent.includes('Не удалось'))
 await page.unroute('**/en-ru-uk.tzf.gz')
 await page.click('#mic')
 await page.waitForFunction(()=>document.querySelector('#speechState').textContent.includes('Нет доступа'))
 await page.evaluate(data=>{
   navigator.mediaDevices.getUserMedia=async()=>{
     const ctx=new (window.AudioContext||window.webkitAudioContext)()
     await ctx.resume()
     const dest=ctx.createMediaStreamDestination(),s=ctx.createBufferSource()
     s.buffer=await ctx.decodeAudioData(Uint8Array.from(atob(data),c=>c.charCodeAt(0)).buffer)
     s.connect(dest)
     s.start(ctx.currentTime+0.3)
     window.qaCtx=ctx
     return dest.stream
   }
 },wav)
 await page.click('#mic')
 await page.waitForFunction(()=>document.querySelector('#mic').textContent==='Остановить')
 await page.click('#stopVoice')
 assert((await page.inputValue('#transcript'))==='')
 await page.click('#mic')
 await page.waitForFunction(()=>document.querySelector('#mic').textContent==='Остановить')
 await page.waitForTimeout(1000*result.duration+800)
 await page.click('#mic')
 await page.waitForFunction(()=>!document.querySelector('#mic').disabled)
 console.log(await page.inputValue('#transcript'),await page.textContent('#speechState'))
 assert((await page.inputValue('#transcript')).includes('2300'))
 await page.context().setOffline(true)
 await page.click('#parseVoice')
 await page.waitForFunction(()=>document.querySelector('#speechState').textContent.includes('Нет ответа'))
 await page.context().setOffline(false)
 await page.click('#parseVoice')
 await page.waitForSelector('#review')
 console.log(await page.textContent('#summary'))
 await page.click('#saveVoice')
 await page.waitForURL(/\/delivery\/shift\/\d+\//)
 console.log('PASS voice',iphone?'webkit':'chrome')
}
