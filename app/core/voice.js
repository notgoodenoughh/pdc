(()=>{
 const el=id=>document.getElementById(id)
 const root=el('speech'), mic=el('mic'), stop=el('stopVoice'), state=el('speechState')
 const text=el('transcript'), review=el('review'), parse=el('parseVoice'), save=el('saveVoice')
 let worker, stream, recorder, timer, idle, nonce, voice=false, generation=0, busy=false
 function reset(message){
   generation++
   clearTimeout(timer)
   clearTimeout(idle)
   worker?.terminate()
   worker=null
   if(recorder) recorder.onstop=null
   stream?.getTracks().forEach(t=>t.stop())
   stream=recorder=null
   stop.hidden=true
   mic.disabled=parse.disabled=text.disabled=false
   state.textContent=message
   mic.textContent='Начать запись'
 }
 function invalidate(){
   review.hidden=true
   nonce=null
 }
 text.oninput=()=>{invalidate();voice=false}
 stop.onclick=()=>reset('Запись отменена')
 addEventListener('pagehide',()=>{reset('Запись остановлена');invalidate();text.value=''})
 document.addEventListener('visibilitychange',()=>{
   if(document.hidden && worker) reset('Распознавание остановлено')
 })
 function fail(){reset('Не удалось распознать речь. Проверьте доступ к микрофону, память и сеть или введите текст.')}
 async function record(n){
   let input
   try{
     state.textContent='Запрашиваю микрофон…'
     input=await navigator.mediaDevices.getUserMedia({audio:true})
     if(n!==generation){input.getTracks().forEach(t=>t.stop());return}
     stream=input
     const chunks=[]
     recorder=new MediaRecorder(stream)
     recorder.ondataavailable=e=>chunks.push(e.data)
     recorder.onerror=()=>{if(n===generation) fail()}
     recorder.onstop=async()=>{
       if(n!==generation)return
       clearTimeout(timer)
       stream.getTracks().forEach(t=>t.stop())
       mic.disabled=true
       state.textContent='Распознаю на устройстве…'
       timer=setTimeout(fail,90000)
       try{
         const context=new (window.OfflineAudioContext||window.webkitOfflineAudioContext)(1,1,16000)
         const buffer=await context.decodeAudioData(await new Blob(chunks).arrayBuffer())
         if(n!==generation)return
         const pcm=buffer.getChannelData(0).slice(0,960000)
         worker.postMessage({pcm},[pcm.buffer])
       }catch{if(n===generation) fail()}
     }
     recorder.start()
     mic.disabled=false
     mic.textContent='Остановить'
     state.textContent='Идёт запись · до 60 секунд'
     timer=setTimeout(()=>{if(recorder?.state==='recording') recorder.stop()},60000)
   }catch(e){if(n===generation)reset(e.name==='NotAllowedError'?'Нет доступа к микрофону. Введите текст.':'Микрофон недоступен. Введите текст.')}
 }
 mic.onclick=()=>{
   if(recorder?.state==='recording'){mic.disabled=true;recorder.stop();return}
   invalidate()
   clearTimeout(idle)
   mic.disabled=parse.disabled=text.disabled=true
   stop.hidden=false
   const n=generation
   if(!window.MediaRecorder||!(window.OfflineAudioContext||window.webkitOfflineAudioContext)||!navigator.mediaDevices?.getUserMedia){
     reset('В этом браузере запись недоступна. Введите текст.')
     return
   }
   if(worker){record(n);return}
   state.textContent='Загружаю модель · около 35 МБ…'
   timer=setTimeout(fail,180000)
   try{
     worker=new Worker('/voice/assets/c2e03f26/speech.js')
     worker.onerror=fail
     worker.onmessage=({data})=>{
       if(n!==generation)return
       clearTimeout(timer)
       if(data.status==='ready')return record(n)
       if(data.status==='error')return fail()
       if(data.text){text.value=data.text;voice=true}
       state.textContent=data.text?'Проверьте текст перед разбором.':'Речь не обнаружена.'
       stop.hidden=true
       mic.disabled=parse.disabled=text.disabled=false
       mic.textContent='Начать запись'
       stream=recorder=null
       idle=setTimeout(()=>{worker?.terminate();worker=null},60000)
     }
     worker.postMessage({})
   }catch{fail()}
 }
 async function send(op){
   if(busy)return
   if(op==='parse'&&!text.value.trim()){text.focus();return}
   busy=true
   clearTimeout(idle)
   reset('Проверяю…')
   mic.disabled=parse.disabled=save.disabled=text.disabled=el('cancelVoice').disabled=true
   const abort=new AbortController(),timeout=setTimeout(()=>abort.abort(),20000)
   try{
     const res=await fetch('/voice/command/',{method:'POST',signal:abort.signal,redirect:'error',
       body:new URLSearchParams({event:root.dataset.event,op,nonce:nonce||'',voice:voice?'1':'0',
         text:op==='parse'?text.value:'',csrfmiddlewaretoken:root.querySelector('input').value})})
     const result=await res.json()
     if(!res.ok){state.textContent=result.error;return}
     if(result.saved){location.replace(result.saved);return}
     if(result.cancelled){invalidate();text.value='';state.textContent='Отменено';return}
     nonce=result.nonce
     review.hidden=false
     save.hidden=!result.confirm
     el('summary').textContent=result.summary
     el('reviewTitle').textContent=result.url?'Результат':'Черновик смены'
     el('voiceLink').hidden=!result.url
     if(result.url)el('voiceLink').href=result.url
     state.textContent='Для исправления измените текст и повторите проверку.'
     review.scrollIntoView({block:'nearest'})
   }catch{state.textContent=op==='confirm'?'Нет подтверждения. Проверьте список смен.':'Нет ответа PDC. Текст остался на экране.'}
   finally{clearTimeout(timeout);busy=false;mic.disabled=parse.disabled=save.disabled=text.disabled=el('cancelVoice').disabled=false}
 }
 parse.onclick=()=>send('parse')
 save.onclick=()=>send('confirm')
 el('cancelVoice').onclick=()=>send('cancel')
})()
