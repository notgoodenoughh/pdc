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
  box.querySelector('[data-close]').onclick=()=>box.close()
  box.onclick=e=>{if(e.target===box)box.close()}
}
for(const copy of document.querySelectorAll('[data-copy]')){
  copy.onclick=async()=>{
    const field=document.getElementById(copy.dataset.copy)
    try{
      await navigator.clipboard.writeText(field.value)
      copy.textContent='Скопировано'
    }catch{field.select();copy.textContent='Выделено'}
  }
}
// Подсказка при вводе выплаты. Процент и расчёт не отправляются с формой.
if($('#saveRate')){
  const rate=$('#saveRate'),amount=$('#id_amount'),copy=$('#copyReserve')
  const result=$('#reserveSum'),manual=$('#reserveManual'),status=$('#reserveStatus')
  const help=$('#reserveHelp')
  let timer,revision=0
  function hundredths(raw){
    const text=raw.trim().replace(',','.')
    if(!/^\d{1,11}(?:\.\d{1,2})?$/.test(text))return null
    const [whole,part='']=text.split('.')
    return BigInt(whole+part.padEnd(2,'0'))
  }
  function updateReserve(){
    revision++
    clearTimeout(timer)
    copy.classList.remove('copied')
    status.textContent=''
    const cents=hundredths(amount.value),percent=hundredths(rate.value)
    const error=percent===null||percent>10000n
    rate.setAttribute('aria-invalid',String(error))
    help.textContent=error?'Укажите от 0 до 100%, до двух знаков после запятой.':''
    copy.setAttribute('aria-label','Скопировать сумму')
    manual.hidden=true
    manual.value=''
    result.textContent='—'
    copy.disabled=true
    if(error||!cents)return
    const saved=(cents*percent+5000n)/10000n
    const whole=String(saved/100n)
    const tail=saved%100n?','+String(saved%100n).padStart(2,'0'):''
    manual.value=whole+tail
    result.textContent=whole.replace(/\B(?=(\d{3})+(?!\d))/g,'\u00a0')+tail+' ₽'
    copy.setAttribute('aria-label','Скопировать '+result.textContent)
    copy.disabled=false
  }
  rate.onclick=()=>rate.select()
  rate.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();rate.blur()}}
  rate.oninput=amount.oninput=updateReserve
  copy.onclick=async()=>{
    updateReserve()
    const value=manual.value,attempt=revision
    if(!value)return
    try{
      await navigator.clipboard.writeText(value)
      if(attempt!==revision)return
      copy.classList.add('copied')
      status.textContent='Скопировано'
      timer=setTimeout(()=>{
        copy.classList.remove('copied')
        status.textContent=''
      },2500)
    }catch{
      if(attempt!==revision)return
      manual.hidden=false
      manual.focus()
      manual.select()
      manual.setSelectionRange(0,value.length)
      help.textContent='Скопируйте выделенную сумму вручную.'
    }
  }
  updateReserve()
  rate.closest('.reserve').hidden=false
}
let fileEvents
function setupFiles(){
  fileEvents?.abort()
  fileEvents=new AbortController()
  const fileLink=$('#create a[href="/files/"]')
  if(fileLink)fileLink.onclick=null
  const uploader=$('#uploader')
if(!uploader)return
  const listen=(type,handler)=>document.addEventListener(type,handler,{signal:fileEvents.signal})
  const picker=$('#picker'),status=$('#feedback'),bar=$('#transfer')
  const shortcut=$('#create a[href="/files/"]')
  if(shortcut)shortcut.onclick=e=>{
    e.preventDefault()
    box.close()
    if(!picker.disabled)picker.click()
    else status.scrollIntoView({block:'center'})
  }
  const viewer=$('#viewer')
  if(viewer){
    const body=viewer.querySelector('.viewerBody')
    const save=viewer.querySelector('a')
    const close=viewer.querySelector('button')
    let current,reading
    const reset=()=>{
      reading?.abort()
      body.querySelector('img')?.removeAttribute('src')
      body.replaceChildren()
      body.scrollTo(0,0)
    }
    function dismiss(){
      if(!viewer.open)return
      viewer.close()
      reset()
      current?.focus({preventScroll:true})
    }
    function back(){
      if(history.state?.filePreview)history.back()
      else dismiss()
    }
    close.onclick=back
    viewer.oncancel=e=>{e.preventDefault();back()}
    function showFile(button){
      reset()
      current=button
      const link=button.closest('.item').querySelector('a[download]')
      save.href=link.href
      save.download=link.download
      $('#viewerName').textContent=link.download
      const status=document.createElement('p')
      status.setAttribute('role','status')
      status.textContent='Открываем…'
      body.append(status)
      viewer.showModal()
      const unavailable=()=>{status.textContent='Не удалось открыть файл. Проверьте связь или скачайте оригинал.'}
      if(/\.(txt|md|csv|json|log)$/i.test(link.download)){
        reading=new AbortController()
        fetch(button.dataset.preview,{signal:reading.signal,cache:'no-store'}).then(async response=>{
          if(response.status===415){
            status.textContent='Для просмотра нужен текст в UTF-8 до 1 МиБ.'
            return
          }
          if(!response.ok||response.redirected)throw Error()
          const data=await response.json()
          const text=document.createElement('pre')
          text.textContent=data.text
          status.replaceWith(text)
        }).catch(unavailable)
      }else if(/\.(jpe?g|jfif|png|gif|webp|heic|heif|avif)$/i.test(link.download)){
        const photo=new Image()
        photo.alt=link.download
        photo.onload=()=>status.replaceWith(photo)
        photo.onerror=unavailable
        photo.onclick=()=>{
          const zoom=photo.classList.toggle('zoom')
          body.scrollTo(zoom?body.clientWidth/2:0,zoom?body.clientHeight/2:0)
        }
        photo.src=button.dataset.preview
      }else status.textContent='Просмотр этого формата недоступен. Оригинал можно скачать кнопкой вверху.'
    }
    const previews=[...document.querySelectorAll('.filename[data-preview]')]
    for(const button of previews)button.onclick=()=>{
      history.pushState({filePreview:button.dataset.preview},'',location.href)
      showFile(button)
    }
    function restorePreview(){
      const button=previews.find(el=>el.dataset.preview===history.state?.filePreview)
      if(button)showFile(button)
      else dismiss()
    }
    window.addEventListener('popstate',restorePreview,{signal:fileEvents.signal})
    fileEvents.signal.addEventListener('abort',reset)
    restorePreview()
  }
  const sheet=$('#fileSheet')
  if(sheet){
    sheet.querySelector('[data-close]').onclick=()=>sheet.close()
    sheet.onclick=e=>{
      if(e.target===sheet||e.target.closest('a'))sheet.close()
    }
    for(const trigger of document.querySelectorAll('.item summary')){
      trigger.onclick=e=>{
        if(!matchMedia('(max-width:850px)').matches)return
        e.preventDefault()
        const menu=trigger.parentElement
        menu.open=false
        const actions=menu.querySelector('.tools')
        $('#fileTitle').textContent=actions.querySelector('.share').dataset.name
        sheet.append(actions)
        sheet.onclose=()=>{
          menu.append(actions)
          trigger.focus({preventScroll:true})
        }
        sheet.showModal()
      }
    }
  }
  picker.onchange=()=>uploadFiles(Array.from(picker.files))
  listen('paste',event=>{
    if(event.clipboardData?.files.length){
      event.preventDefault()
      if(confirm('Загрузить файлы из буфера обмена в PDC?'))uploadFiles(Array.from(event.clipboardData.files))
    }
  })
  async function uploadFiles(files){
    if(picker.disabled)return
    if(!files.length)return
    picker.disabled=true
    const step=Number(uploader.dataset.chunk)
    let saved=0
    try{
      for(const file of files){
        if(file.size>Number(uploader.dataset.max))throw Error(file.name+' больше 64 МиБ.')
        const token=crypto.randomUUID()
        bar.hidden=false
        bar.max=file.size||1
        bar.value=0
        for(let offset=0;offset<Math.max(1,file.size);offset+=step){
          status.textContent='Загрузка '+(saved+1)+' из '+files.length+' · '+file.name
          const data=new FormData(uploader)
          data.set('part',file.slice(offset,offset+step),'part')
          for(const [key,value] of Object.entries({name:file.name,size:file.size,offset,token,folder:uploader.dataset.folder}))data.set(key,value)
          const res=await fetch(uploader.action,{method:'POST',body:data})
          if(res.redirected||res.status===403)throw Error('Войдите в PDC заново.')
          const result=await res.json()
          if(!res.ok)throw Error(result.error||'Ошибка загрузки.')
          bar.value=offset+step
          if(result.saved)break
          if(offset+step>=file.size)throw Error('Загрузка не подтверждена.')
        }
        saved++
      }
      location.assign('/files/'+(uploader.dataset.folder?'?folder='+uploader.dataset.folder:''))
    }catch(e){
      status.textContent='Сохранено: '+saved+'. '+(e instanceof TypeError?'Проверьте соединение.':e.message)+' Повторите выбор файла.'
    }finally{picker.value='';picker.disabled=false;bar.hidden=true}
  }
  listen('click',e=>{
    for(const menu of uploader.ownerDocument.querySelectorAll('.item details[open]')){
      if(!menu.contains(e.target))menu.open=false
    }
  })
  listen('keydown',e=>{
    if(e.key==='Escape')document.querySelectorAll('.item details[open]').forEach(menu=>menu.open=false)
  })
  let prepared
  for(const button of document.querySelectorAll('.drive .share')){
    button.onclick=async()=>{
      const link=button.previousElementSibling
      const fallback=()=>{button.lastElementChild.textContent='Через скачанный файл';link.click()}
      if(!navigator.canShare||!navigator.share)return fallback()
      try{
        if(prepared?.button===button){
          await navigator.share({files:[prepared.file]})
          prepared=null
          button.lastElementChild.textContent='Поделиться'
          return
        }
        if(prepared)prepared.button.lastElementChild.textContent='Поделиться'
        prepared=null
        button.disabled=true
        button.lastElementChild.textContent='Подготовка…'
        const r=await fetch(link.href)
        if(!r.ok||r.redirected)throw Error()
        const file=new File([await r.blob()],button.dataset.name,{type:'application/octet-stream'})
        if(!navigator.canShare({files:[file]}))return fallback()
        prepared={button,file}
        button.lastElementChild.textContent='Отправить сейчас'
      }catch(e){if(e.name!=='AbortError')fallback()}
      finally{button.disabled=false}
    }
  }
}
setupFiles()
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
async function enqueue(payload,previous){
  if(localStorage.getItem('pdc-device')!=='yes')throw Error('Required login')
  const iv=crypto.getRandomValues(new Uint8Array(12))
  const bytes=new TextEncoder().encode(JSON.stringify(payload))
  const encrypted=await crypto.subtle.encrypt({name:'AES-GCM',iv},await key(),bytes)
  const item={iv,encrypted,id:payload.token}
  if(!previous)return db('pending','readwrite',s=>s.add(item,item.id))
  // Исправление не воскрешает уже отправленную или убранную в другой вкладке запись.
  await db('pending','readwrite',s=>{
    const check=s.get(item.id)
    check.onsuccess=()=>{
      if(check.result&&previous.iv.every((v,i)=>check.result.iv[i]===v))s.put(item,item.id)
      else s.transaction.abort()
    }
    return check
  })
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
  if([422,409].includes(response.status)&&data.error)return data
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
      if(error){problems.push({...error,payload,row});continue}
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
    for(const {error,correct_day,payload,row} of problems){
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
      if(['shift','car-entry'].includes(payload.capture_type))text.className='money'
      details.append(text)
      if(correct_day){
        const date=document.createElement('input'),retry=document.createElement('button')
        date.type='date'
        date.value=payload.day
        date.setAttribute('aria-label','Дата смены')
        retry.type='button'
        retry.textContent='Исправить дату и повторить'
        retry.onclick=async()=>{
          if(!date.value){date.focus();return}
          retry.disabled=true
          try{
            await enqueue({...payload,day:date.value},row)
            await flush()
          }catch{statusText('Проверьте очередь после обновления страницы.')}
        }
        details.append(date,retry)
      }
      details.append(remove)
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
  const mode=$('#mode'),button=capture.querySelector('button[type=submit]')||capture.querySelector('button')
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
  if(shared&&capture.elements.text){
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
      if(error){feedback(error.error);return}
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
      if(event.submitter?.name==='next_day'){
        const next=document.createElement('input')
        next.type='hidden';next.name='next_day';next.value='1';form.append(next)
      }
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

// Мгновенная оценка только для дневного итога после удержаний.
// Все вычисления в целых единицах, округление пополам от нуля.
function estimateShift(form,minutes){
  const fields=form.elements
  if(fields.basis.value!=='net'||!fields.amount.value||typeof BigInt!=='function')return
  const read=(key,digits=2)=>{
    const text=fields[key].value.trim().replace(',','.')
    if(!text)return null
    if(!/^\d{1,10}(\.\d+)?$/.test(text))throw Error()
    const [whole,fraction='']=text.split('.')
    if(fraction.length>digits)throw Error()
    return BigInt(whole+fraction.padEnd(digits,'0'))
  }
  const round=(n,d)=>n<0n?-round(-n,d):(n+d/2n)/d
  const rub=n=>(n<0n?'-':'')+String((n<0n?-n:n)/100n)+
    (n%100n?','+String((n<0n?-n:n)%100n).padStart(2,'0'):'')+' ₽'
  try{
    const net=read('amount'),extra=read('extra'),fee=read('withdrawal'),percent=read('withdrawal_rate')
    const km=read('km'),litres=read('litres',3),burn=read('burn'),price=read('price')
    if(net===null||read('bonus')>net||percent>10000n)return
    if(!fields.zero_costs.checked&&(extra===null||(fee===null&&percent===null)))return
    const used=litres!==null?litres*1000n:km===0n?0n:km!==null&&burn!==null?km*burn:null
    if(used===null||(used!==0n&&price===null))return
    const result=net-(extra??0n)-(fee??round(net*(percent??0n),10000n))-round(used*(price??0n),1000000n)
    $('#balance').textContent=rub(result)
    if(minutes)$('#hourly').textContent=rub(round(result*60n,BigInt(minutes)))
    return true
  }catch{return false}
}

function setupShift(times){
  const form=times.closest('form'),day=form.elements.day
  const list=times.querySelector('.intervals'),copy=times.querySelector('.copyTime')
  const rows=()=>Array.from(list.children)
  const inputs=row=>Array.from(row.querySelectorAll('input'))
  const template=list.firstElementChild.cloneNode(true)
  template.querySelectorAll('.errorlist').forEach(e=>e.remove())
  const main=form.classList.contains('shiftpad')
  let previous=[],timer,seq=0,showWeek=main&&form.elements.week.value==='1'
  function numberRows(){
    rows().forEach((row,i)=>inputs(row).forEach((input,j)=>{
      input.name=(j?'end':'start')+(i?'_'+i:'')
      input.id='id_'+input.name
      input.setCustomValidity('')
    }))
  }
  function add(pair=['','']){
    const row=template.cloneNode(true)
    inputs(row).forEach((input,i)=>{input.value=pair[i];input.disabled=false})
    list.append(row)
    numberRows()
    return row
  }
  function clear(){
    list.replaceChildren()
    add()
  }
  function elapsed(){
    let first=null,total=0,until=0,overnight=false
    const output=times.querySelector('.elapsed')
    const mins=t=>Number(t.slice(0,2))*60+Number(t.slice(3,5))
    for(const row of rows())for(const input of inputs(row))input.setCustomValidity('')
    for(const row of rows()){
      const [a,b]=inputs(row)
      if(!a.value&&!b.value)continue
      if(!a.value||!b.value){
        output.textContent='Укажите оба времени'
        ;(a.value?b:a).setCustomValidity(output.textContent)
        return
      }
      const start=mins(a.value),end=mins(b.value)
      first??=start
      const begin=(start-first+1440)%1440,length=(end-start+1440)%1440
      if(begin<until||begin+length>1440){
        output.textContent='Проверьте порядок и пересечения'
        a.setCustomValidity(output.textContent)
        return
      }
      until=begin+length
      total+=length
      overnight=first+until>=1440
    }
    output.textContent=first===null?'':Math.floor(total/60)+' ч '+String(total%60).padStart(2,'0')+' мин'+(overnight?' · +1 день':'')
    copy.hidden=first!==null||!previous.length||!!form.elements.minutes?.value
    return total
  }
  times.querySelector('.addTime').onclick=()=>{const row=add();inputs(row)[0].focus();changed()}
  list.onclick=e=>{
    if(!e.target.matches('.removeTime'))return
    if(rows().length===1)clear()
    else e.target.closest('.periodRow').remove()
    numberRows();changed()
  }
  copy.onclick=()=>{list.replaceChildren();previous.forEach(pair=>add(pair));changed()}
  form.addEventListener('reset',()=>{clear();setTimeout(()=>{if(!main&&$('#mode').value!=='shift')inputs(list.firstElementChild).forEach(i=>i.disabled=true);changed()},0)})
  form.addEventListener('input',changed)
  form.addEventListener('change',changed)
  function move(value,delta){
    const d=new Date(value+'T12:00:00Z')
    d.setUTCDate(d.getUTCDate()+delta)
    if(!isNaN(d)&&d.getUTCFullYear()>0&&d.getUTCFullYear()<10000)return d.toISOString().slice(0,10)
  }
  function choose(value){
    if(value){day.value=value;changed()}
  }
  function week(days){
    const block=$('#week')
    block.hidden=!showWeek
    block.replaceChildren()
    const history=$('#weekList')
    history.replaceChildren()
    history.hidden=!showWeek
    if(!showWeek||!day.value)return
    const start=(new Date(day.value+'T12:00:00Z').getUTCDay()+6)%7
    ;['Пн','Вт','Ср','Чт','Пт','Сб','Вс'].forEach((name,i)=>{
      const date=move(day.value,i-start)
      if(!date)return
      const b=document.createElement('button')
      const entries=days[date]||[]
      b.type='button';b.textContent=name+'\n'+date.slice(-2)+(entries.length?' •':'')
      if(day.value!==date)b.className='secondary'
      b.setAttribute('aria-label',date+(entries.length?', есть запись':''))
      b.onclick=()=>choose(date)
      block.append(b)
      for(const row of entries){
        const link=document.createElement('a')
        link.href=row.edit
        link.title='Изменить смену'
        for(const [i,value] of [name+' '+date.slice(-2),row.amount+' ₽',(row.orders??'—')+' зак.',row.km+' км',row.time].entries()){
          const span=document.createElement('span')
          span.textContent=value
          if(i===1)span.className='money'
          link.append(span)
        }
        history.append(link)
      }
    })
  }
  function changed(){
    const minutes=elapsed()
    if(!main)return
    clearTimeout(timer)
    const id=++seq
    const warning=$('#sameDay'),hint=$('#calcHint')
    warning.hidden=true
    copy.hidden=true
    $('#balance').textContent=$('#hourly').textContent='—'
    hint.textContent=''
    if(!day.value){week({});return}
    const local=estimateShift(form,minutes)
    if(local)hint.textContent='Предварительно · сверяем'
    if(showWeek&&$('#week').dataset.day!==day.value){
      $('#week').dataset.day=day.value
      week({})
    }
    timer=setTimeout(async()=>{
      try{
        const data=new FormData(form)
        data.delete('comment')
        if(list.querySelector('input').value)data.delete('minutes')
        const r=await fetch(form.dataset.preview,{method:'POST',body:data})
        if(!r.ok||r.redirected)throw Error()
        const p=await r.json()
        if(id!==seq)return
        week(p.days||{})
        warning.hidden=!p.count
        warning.textContent='За этот день уже есть запись. Не повторяйте дневной итог.'
        previous=p.previous||[]
        copy.textContent='Как '+(p.previous_day||'')
        elapsed()
        hint.textContent=''
        if(!p.valid){$('#balance').textContent=$('#hourly').textContent='—';hint.textContent='Проверьте введённые данные';return}
        const rub=n=>n==='—'?n:n+' ₽'
        $('#balance').textContent=rub(p.balance)
        $('#hourly').textContent=rub(p.hourly)
        if(p.balance==='—')hint.textContent='Для остатка нужны итог и данные о расходах'
        else if(p.estimated)hint.textContent='Расчётная сумма'
      }catch{if(id===seq)hint.textContent=local?'Оценка на телефоне · нет подтверждения':'Предпросмотр недоступен'}
    },260)
  }
  if(main){
    form.querySelectorAll('[data-step]').forEach(b=>b.onclick=()=>choose(move(day.value,Number(b.dataset.step))))
    form.querySelectorAll('[data-relative]').forEach(b=>b.onclick=()=>choose(move(form.dataset.today,Number(b.dataset.relative))))
    const toggle=$('#weekToggle')
    if(toggle)toggle.setAttribute('aria-expanded',String(showWeek))
    if(toggle)toggle.onclick=()=>{
      showWeek=!showWeek;toggle.setAttribute('aria-expanded',String(showWeek))
      form.elements.week.value=showWeek?'1':'0'
      week({});changed()
    }
    form.elements.km.addEventListener('input',()=>{$('#estimatedKm').hidden=true})
    form.elements.estimated.addEventListener('change',()=>{$('#estimatedKm').hidden=true})
    $('#sumKm').onclick=()=>{
      const values=$('#parts').value.trim().split(/\s*\+\s*|\s+/)
      const hint=$('#sumHint')
      if(!values.every(v=>/^\d{1,9}([.,]\d{1,2})?$/.test(v))){
        hint.textContent='Пример ввода — 4,2 + 7,8 + 3';return
      }
      const sum=values.reduce((n,v)=>{
        const [km,m='']=v.split(/[.,]/)
        return n+Number(km)*100+Number(m.padEnd(2,'0'))
      },0)
      if(sum>=1e12){hint.textContent='Слишком большой пробег';return}
      form.elements.km.value=(sum/100).toFixed(2).replace('.',',')
      form.elements.estimated.checked=true
      hint.textContent='Пробег отмечен как оценка'
      $('#estimatedKm').hidden=false
      $('#distance').open=false
      changed()
    }
  }
  numberRows()
  changed()
}
document.querySelectorAll('.times').forEach(setupShift)

const pulse=$('#pulse')
if(pulse){
  const health=$('#health')
  let timer,active
  function indicate(state,text,checked){
    pulse.dataset.state=state
    pulse.title=checked?text+' · '+checked+' МСК':text
    pulse.setAttribute('aria-label','Сервер · '+pulse.title)
    if(health){
      health.querySelector('h2').textContent=text
      if(checked)health.querySelector('time').textContent=checked
    }
  }
  function scheduleCheck(fast){
    clearTimeout(timer)
    if(!document.hidden)timer=setTimeout(checkServer,fast?8000:health?30000:90000)
  }
  async function checkServer(){
    if(document.hidden||active)return
    const controller=new AbortController()
    active=controller
    const slow=setTimeout(()=>indicate('busy','Проверяем связь'),450)
    const timeout=setTimeout(()=>controller.abort(),7000)
    let retry=false
    try{
      const response=await fetch('/system/?pulse=1',{redirect:'manual',cache:'no-store',signal:controller.signal})
      if(response.type==='opaqueredirect'||[401,403].includes(response.status)){
        indicate('warn','Войдите в PDC заново')
        return
      }
      if(!response.ok){
        indicate('down','Ошибка сервера · '+response.status)
        return
      }
      const {state,text,checked,running}=await response.json()
      retry=running
      indicate(state,text,checked)
    }catch{indicate('down','Нет связи с PDC')}
    finally{
      clearTimeout(slow)
      clearTimeout(timeout)
      active=null
      scheduleCheck(retry)
    }
  }
  window.addEventListener('offline',()=>{active?.abort();indicate('down','Нет связи с PDC')})
  window.addEventListener('online',checkServer)
  document.addEventListener('visibilitychange',()=>document.hidden?clearTimeout(timer):checkServer())
  scheduleCheck(health?.dataset.running==='1')
}
for(const form of document.querySelectorAll('form[data-process]')){
  const row=form.closest('.journal-row'),button=form.querySelector('button')
  const original=button.textContent
  const message=document.createElement('span')
  message.setAttribute('role','status')
  form.before(message)
  form.onsubmit=async e=>{
    e.preventDefault()
    if(button.disabled)return
    button.disabled=true
    message.textContent='Сохранение…'
    try{
      const response=await request(form.action,{method:'POST',body:new FormData(form),headers:{Accept:'application/json'}})
      if(!response.ok)throw Error()
      const result=await response.json()
      form.elements.revision.value=result.revision
      const changed=row.classList.toggle('completedMemo')
      for(const field of row.querySelectorAll('small,a'))field.hidden=changed
      const transfer=row.querySelector('[data-file-import]')
      if(transfer){
        transfer.hidden=changed
        transfer.elements.process_revision.value=result.revision
      }
      message.textContent=changed?(result.processed?'Разобрано':'Возвращено'):''
      button.textContent=changed?'Отменить':original
      const next=$('[data-next]')
      if(next&&changed){
        next.href=location.href
        next.textContent='Обновить список →'
      }
      button.disabled=false
    }catch{message.textContent='Обновите список для сверки.'}
  }
}

// При смене месяца меняется только календарь. Черновики не уходят в URL и кэш.
{
  document.addEventListener('submit',async event=>{
    if(event.target.id!=='schedule')return
    const button=event.submitter
    if(!button||button.name!=='browse')return
    event.preventDefault()
    const form=event.target
    if(form.inert)return
    const body=new FormData(form)
    body.set('browse',button.value)
    const notice=$('#calendarNotice')
    notice.textContent=''
    form.inert=true
    form.setAttribute('aria-busy','true')
    try{
      const response=await request(form.action,{method:'POST',body,headers:{'X-PDC-Calendar':'1'}})
      if(!response.ok)throw Error()
      const doc=new DOMParser().parseFromString(await response.text(),'text/html')
      const next=doc.querySelector('#schedule')
      if(!next)throw Error()
      form.replaceWith(next)
      next.querySelector('[aria-label="'+button.getAttribute('aria-label')+'"]').focus({preventScroll:true})
    }catch{
      notice.textContent='Не удалось сменить месяц. Выбор остался на экране.'
    }finally{
      form.inert=false
      form.removeAttribute('aria-busy')
    }
  })
}

const monthPlan=$('#monthPlan')
if(monthPlan){
  const fields=[...monthPlan.querySelectorAll('input')]
  const dates=[...monthPlan.querySelectorAll('.workDates button')]
  const initial=dates.map(btn=>btn.getAttribute('aria-pressed'))
  const base=BigInt(monthPlan.dataset.base)
  const daily=monthPlan.dataset.day
  const earnings=BigInt(monthPlan.dataset.earnings)
  const duration=BigInt(monthPlan.dataset.minutes)
  const money=n=>(n/100n).toLocaleString('ru-RU')+','+String(n%100n).padStart(2,'0')+' ₽'
  const ceil=(n,d)=>(n+d-1n)/d
  function updatePlan(){
    const count=BigInt(dates.filter(btn=>btn.getAttribute('aria-pressed')==='true').length)
    $('#dayCount').textContent=String(count)
    const amounts=fields.map(input=>{
      const raw=input.value.trim().replace(',','.')
      const valid=!raw||/^\d{1,11}(\.\d{0,2})?$/.test(raw)
      input.setAttribute('aria-invalid',String(!valid))
      if(!valid)return null
      const [rub,cents='']=raw.split('.')
      return BigInt(rub)*100n+BigInt(cents.padEnd(2,'0'))
    })
    $('#forecast').hidden=amounts.includes(null)
    $('#planError').hidden=!$('#forecast').hidden
    if($('#forecast').hidden)return
    const [work,reserve,early]=amounts
    const gap=reserve+early-base-work
    $('#targetLabel').textContent=gap>0n?'Нужно после расходов':'Останется без выходов'
    $('#targetAmount').textContent=money(gap>0n?gap:-gap)
    const split=gap>0n&&count>0n
    $('#paceRow').hidden=!split
    $('#pace').textContent=split?money(ceil(gap,count)):''
    let hint=''
    if(gap>0n&&!count)hint=dates.length?'Выберите дни выхода.':'Свободных дней нет.'
    if(split&&earnings>0n){
      const minutes=ceil(gap*duration,earnings*count)
      hint='При вашем темпе ≈ '+(minutes/60n)+' ч '+(minutes%60n)+' мин на выход'
    }else if(split)hint='Для оценки времени нужен положительный доход со временем смен.'
    $('#hours').textContent=hint
    $('#estimateRow').hidden=!count||!daily
    const rest=BigInt(daily)*count-gap
    $('#estimateLabel').textContent=rest<0n?'При среднем темпе не хватит':'При среднем темпе останется'
    $('#estimate').textContent=money(rest<0n?-rest:rest)
  }
  monthPlan.addEventListener('input',updatePlan)
  dates.forEach(btn=>btn.onclick=()=>{
    btn.setAttribute('aria-pressed',String(btn.getAttribute('aria-pressed')!=='true'))
    updatePlan()
  })
  $('#resetPlan').onclick=()=>{
    fields.forEach(input=>input.value='')
    dates.forEach((btn,i)=>btn.setAttribute('aria-pressed',initial[i]))
    updatePlan()
  }
  updatePlan()
}
