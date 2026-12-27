'use strict'
const $=selector=>document.querySelector(selector)
const signed=document.body.classList.contains('signed')
try{
  if(signed) localStorage.setItem('pdc-device','yes')
  document.querySelector('form[action="/logout/"]')?.addEventListener('submit',()=>localStorage.removeItem('pdc-device'))
}catch{}
const box=$('#addbox')
for(const button of document.querySelectorAll('[data-open]')){
  button.onclick=()=>{
    const more=button.dataset.open==='more'
    $('#create').hidden=more
    $('#more').hidden=!more
    $('#box-title').textContent=more?'Разделы':'Добавить'
    box.showModal()
  }
}
if(box){
  $('[data-close]').onclick=()=>box.close()
  box.onclick=e=>{if(e.target===box)box.close()}
}
const eye=$('#eye')
function mask(on){
  document.documentElement.classList.toggle('masked',on)
  if(eye){
    eye.setAttribute('aria-pressed',String(on))
    eye.setAttribute('aria-label',on?'Показать суммы':'Скрыть суммы')
  }
}
try{ mask(localStorage.getItem('hideMoney')==='1') }catch{}
if(eye)eye.onclick=()=>{
  const on=eye.getAttribute('aria-pressed')!=='true'
  mask(on)
  try{localStorage.setItem('hideMoney',on?'1':'0')}catch{}
}
if($('#fillup')){
  const toggle=()=>{
    const hide=$('#id_kind').value!=='fuel'
    $('#fillup').hidden=hide
    for(const input of document.querySelectorAll('#fillup input'))input.disabled=hide
  }
  $('#id_kind').onchange=toggle
  toggle()
}
const statusBox=$('#sync')
const statusText=text=>{statusBox.textContent=text}
const capture=$('#capture')
const info=$('#info')
function feedback(text){
  if(info)info.textContent=text
  else statusText(text)
}
if(signed&&'serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{
  statusText('Ввод без сети недоступен. Проверьте соединение и настройки браузера.')
})
function openDB(){
  return new Promise((resolve,reject)=>{
    const req=indexedDB.open('pdc-outbox',1)
    req.onupgradeneeded=()=>{
      req.result.createObjectStore('key')
      req.result.createObjectStore('pending')
    }
    req.onerror=()=>reject(req.error)
    req.onsuccess=()=>resolve(req.result)
  })
}
let database
async function db(name,mode,operation){
  database??=openDB()
  const connection=await database
  return new Promise((resolve,reject)=>{
    const tx=connection.transaction(name,mode)
    const result=operation(tx.objectStore(name))
    tx.oncomplete=()=>resolve(result.result)
    tx.onabort=()=>reject(tx.error)
  })
}
const readKey=()=>db('key','readonly',s=>s.get('device'))
async function key(){
  const found=await readKey()
  if(found)return found
  const created=await crypto.subtle.generateKey({name:'AES-GCM',length:256},false,['encrypt','decrypt'])
  try{await db('key','readwrite',s=>s.add(created,'device'))}catch(error){
    if(error.name!=='ConstraintError')throw error
  }
  return readKey()
}
async function enqueue(payload){
  if(localStorage.getItem('pdc-device')!=='yes')throw Error('Required login')
  const iv=crypto.getRandomValues(new Uint8Array(12))
  const bytes=new TextEncoder().encode(JSON.stringify(payload))
  const encrypted=await crypto.subtle.encrypt({name:'AES-GCM',iv},await key(),bytes)
  await db('pending','readwrite',s=>s.add({iv,encrypted,id:payload.token},payload.token))
}
async function request(path,options={}){
  const controller=new AbortController()
  const timer=setTimeout(()=>controller.abort(),7000)
  try{return await fetch(path,{...options,redirect:'error',cache:'no-store',signal:controller.signal})}
  finally{clearTimeout(timer)}
}
async function session(){
  const response=await request('/sync/')
  if(!response.ok)throw Error()
  const data=await response.json()
  if(!data.csrf)throw Error()
  return data.csrf
}
async function send(payload,csrf){
  const response=await request('/sync/',{method:'POST',headers:{'X-CSRFToken':csrf},body:new URLSearchParams(payload)})
  const data=await response.json()
  if([422,409].includes(response.status)&&data.error)return data.error
  if(!response.ok||data.saved!==payload.token)throw Error()
  return ''
}
let busy=false
async function flush(){
  if(busy)return
  busy=true
  try{
    const rows=await db('pending','readonly',s=>s.getAll())
    if(!rows.length)return
    const waiting='Ожидают отправки: '+rows.length+'. Нужны связь с PDC и вход.'
    statusText(waiting)
    let csrf
    try{csrf=await session()}catch{return}
    let saved=0,problems=[]
    for(const row of rows){
      const bytes=await crypto.subtle.decrypt({name:'AES-GCM',iv:row.iv},await readKey(),row.encrypted)
      const payload=JSON.parse(new TextDecoder().decode(bytes))
      let error
      try{error=await send(payload,csrf)}catch{break}
      if(error){problems.push({error,payload});continue}
      await db('pending','readwrite',s=>s.delete(row.id))
      saved++
    }
    const left=await db('pending','readonly',s=>s.count())
    statusText((saved?'Отправлено: '+saved+'. ':'')+(left?'Осталось: '+left+'. ':''))
    if(saved){
      const link=document.createElement('a')
      link.href='/'
      link.textContent='Обновить главную'
      statusBox.append(link)
    }
    for(const {error,payload} of problems){
      const details=document.createElement('details'),summary=document.createElement('summary')
      summary.textContent='Проверить запись · '+error
      details.append(summary)
      const text=document.createElement('pre')
      text.textContent=Object.entries(payload).filter(([k,v])=>v&&!['token','revision','capture_type'].includes(k)).map(([k,v])=>v).join(' · ')
      const remove=document.createElement('button')
      remove.textContent='Убрать из очереди'
      remove.onclick=async()=>{
        if(confirm('Данные ещё не отправлены. Удалить эту запись с устройства?')){
          await db('pending','readwrite',s=>s.delete(payload.token))
          details.remove()
          statusText('Запись убрана из очереди.')
          flush()
        }
      }
      details.append(text,remove)
      statusBox.append(details)
    }
  }catch{statusText('Не удалось прочитать очередь. Не очищайте данные сайта.')}
  finally{busy=false}
}
function prepare(payload,kind){
  delete payload.csrfmiddlewaretoken
  delete payload.attachment
  payload.capture_type=kind
  payload.revision='0'
  payload.token||=crypto.randomUUID()
  return payload
}
function validate(form){
  for(const field of form.querySelectorAll('input[inputmode=decimal]:enabled')){
    const value=field.value.trim()
    const decimal=field.name==='litres'?3:2
    if(value&&(!/^\d+([.,]\d+)?$/.test(value)||(value.split(/[.,]/)[1]||'').length>decimal)){
      field.focus()
      feedback('Проверьте число. Знаков после запятой до '+decimal+'.')
      return false
    }
  }
  return true
}
if(capture){
  const mode=$('#mode'),button=capture.querySelector('button')
  function fields(){
    for(const group of capture.querySelectorAll('[data-for]')){
      group.hidden=!group.dataset.for.split(' ').includes(mode.value)
      for(const field of group.querySelectorAll('input,textarea'))field.disabled=group.hidden
    }
    const now=new Date()
    capture.elements.day.value=new Date(now-now.getTimezoneOffset()*60000).toISOString().slice(0,10)
  }
  try{
    if(!signed&&localStorage.getItem('pdc-device')!=='yes')feedback('Перед работой без сети войдите в PDC на этом устройстве.')
  }catch{}
  const shared=location.hash.startsWith('#text=')?location.hash.slice(6):''
  if(shared){
    history.replaceState(null,'','/capture/')
    try{capture.elements.text.value=decodeURIComponent(shared)}
    catch{feedback('Не удалось прочитать текст. Вставьте его вручную.')}
  }
  mode.onchange=fields
  fields()
  button.disabled=false
  capture.onsubmit=async event=>{
    event.preventDefault()
    if(!validate(capture))return
    const payload=prepare(Object.fromEntries(new FormData(capture)),mode.value)
    if(mode.value==='car-entry'&&!payload.paid&&!payload.litres&&!payload.odometer){
      feedback('Укажите сумму, литры или пробег.');return
    }
    button.disabled=true
    try{
      let error
      try{error=await send(payload,await session())}
      catch{
        await enqueue(payload)
        feedback('Сохранено только на устройстве. Ожидает отправки.')
        capture.reset();fields();flush();return
      }
      if(error){feedback(error);return}
      feedback('Запись сохранена на сервере.')
      capture.reset();fields()
    }catch{feedback('Не удалось сохранить. Оставьте форму открытой и повторите.')}
    finally{button.disabled=false}
  }
}
for(const form of document.querySelectorAll('form[data-capture]')){
  form.addEventListener('submit',async event=>{
    event.preventDefault()
    if(form.dataset.sending)return
    form.dataset.sending='1'
    try{
      await session()
      HTMLFormElement.prototype.submit.call(form)
    }catch{
      delete form.dataset.sending
      if(form.querySelector('input[type=file]')?.files.length){
        alert('Вложения требуют подключения. Сохраните файл до возвращения сети.');return
      }
      if(!validate(form))return
      try{
        await enqueue(prepare(Object.fromEntries(new FormData(form)),form.dataset.capture))
        form.hidden=true
        statusText('Сохранено только на устройстве. При подключении откройте PDC для отправки.')
        window.scrollTo(0,0)
      }catch{alert('Не сохранено. Оставьте форму открытой и повторите после подключения.')}
    }
  })
}
window.addEventListener('online',flush)
window.addEventListener('pageshow',flush)
document.addEventListener('visibilitychange',()=>{if(!document.hidden)flush()})
setInterval(()=>{if(!document.hidden)flush()},30000)
flush()
