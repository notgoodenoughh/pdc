// В памяти вкладки остаются только снимки GET без пользовательского ввода.
function quickTabs(){
  let panel=$('#tabPanel')
  if(!panel||!signed||!window.AbortController)return
  const paths=['/','/delivery/','/files/'].filter(path=>path==='/'||document.querySelector('.mobiletabs a[href="'+path+'"]'))
  const delivery=['/delivery/','/delivery/goals/','/delivery/plans/','/delivery/parameters/']
  const key=link=>link.pathname+link.search
  const allowed=path=>paths.includes(path)||delivery.includes(path)||
    /^\/delivery\/\?period=(day|week|month|all)&on=\d{4}-\d{2}-\d{2}$/.test(path)||
    /^\/delivery\/goals\/\?month=\d{4}-\d{2}-\d{2}$/.test(path)
  const tabs=new Map(),requests=new Map()
  const version=$('script[src]').src
  const links=document.querySelectorAll('header nav a,.mobiletabs a')
  const ttl=60000
  let active=key(location),visit=0,edited=false,stopped=false
  const notice=document.createElement('div')
  notice.setAttribute('role','status')
  notice.className='tabNotice'
  panel.before(notice)

  // Только память текущей вкладки. Снимки сервера не содержат ввод владельца.
  let draft=null
  function saveDraft(){
    const note=$('#id_note')
    if(!note)return
    draft=note.value===note.defaultValue?null:{
      text:note.value,revision:note.form.elements.revision.value
    }
  }
  function restoreDraft(){
    const note=$('#id_note')
    if(!note||!draft)return
    const form=note.form,version=form.elements.revision
    const current=version.value
    note.closest('details').open=true
    note.value=draft.text
    version.value=draft.revision
    const bar=document.createElement('div')
    bar.className='notice'
    bar.textContent='Черновик этой вкладки. '
    if(current!==draft.revision){
      bar.id='noteConflict'
      bar.textContent='Заметка изменилась в другой вкладке. Сохранено на сервере:'
      const saved=document.createElement('pre')
      saved.textContent=note.defaultValue
      bar.append(saved)
      const merge=document.createElement('button')
      merge.type='button'
      merge.className='secondary'
      merge.textContent='Продолжить со своим текстом'
      merge.onclick=()=>{
        version.value=current
        bar.remove()
        note.focus()
      }
      bar.append(merge)
    }
    const discard=document.createElement('button')
    discard.id='discardDraft'
    discard.type='button'
    discard.className='plain'
    discard.textContent='Отменить правки'
    discard.onclick=()=>{
      draft=null
      note.value=note.defaultValue
      version.value=current
      bar.remove()
    }
    bar.append(discard)
    note.before(bar)
  }

  function snapshot(doc){
    const node=doc.querySelector('#tabPanel').cloneNode(true)
    node.querySelectorAll(':scope > .notice').forEach(n=>n.remove())
    // Django каждый раз выдаёт другую маску CSRF. Для сравнения игнорируем только её.
    const signature=node.innerHTML.replace(/name="csrfmiddlewaretoken" value="[a-zA-Z0-9]+"/g,'')
    // У ещё не сохранённых настроек и пустых месяцев каждый GET создаёт новый UUID.
    // Сравниваем содержимое формы, оставляя исходный токен внутри самого снимка.
    const stable=signature.replace(/name="token" value="[a-f0-9-]{36}"/gi,'')
    return {node,signature:stable,title:doc.title,at:Date.now()}
  }
  function remember(path,data){
    if(!tabs.has(path)&&tabs.size>=10)tabs.delete(tabs.keys().next().value)
    tabs.set(path,data)
    const stamp=data.at
    setTimeout(()=>{if(tabs.get(path)?.at===stamp)tabs.delete(path)},ttl)
  }
  remember(active,snapshot(document))
  let signature=tabs.get(active).signature
  function clear(){
    visit++
    panel.removeAttribute('aria-busy')
    tabs.clear()
    for(const job of requests.values())job.controller.abort()
    requests.clear()
    queue.clear()
    notice.textContent=''
  }
  function logout(){
    draft=null
    signature=''
    stopped=true
    clear()
    panel.replaceChildren()
    setupFiles()
  }
  function load(path){
    if(requests.has(path))return requests.get(path).result
    const controller=new AbortController()
    const timer=setTimeout(()=>controller.abort(),8000)
    const result=fetch(path,{cache:'no-store',headers:{'X-PDC-Tab':'1'},signal:controller.signal})
      .then(async response=>{
        if(response.redirected||response.status===403){
          if(!controller.signal.aborted){
            logout()
            location.replace('/login/')
          }
          return
        }
        if(response.status===404){tabs.clear();return {reload:true}}
        if(!response.ok)throw Error()
        const html=await response.text()
        if(controller.signal.aborted||stopped||document.hidden)return
        const doc=new DOMParser().parseFromString(html,'text/html')
        if(doc.querySelector('#tabPanel')?.dataset.modules!==panel.dataset.modules||doc.querySelector('script[src]')?.src!==version){
          // Новая сборка. Сохраняем ввод до явного перехода.
          tabs.clear()
          return {reload:true}
        }
        const data=snapshot(doc)
        remember(path,data)
        return data
      }).catch(()=>null).finally(()=>{
        clearTimeout(timer)
        if(requests.get(path)?.controller===controller)requests.delete(path)
      })
    requests.set(path,{controller,result})
    return result
  }
  let warming=0
  const queue=new Set()
  function prepare(){
    if(!active.startsWith('/delivery/')||document.hidden||stopped||!navigator.onLine){queue.clear();return}
    while(queue.size&&warming<2){
      const path=queue.values().next().value
      queue.delete(path)
      if(path===active||tabs.has(path)||requests.has(path))continue
      warming++
      load(path).finally(()=>{warming--;prepare()})
    }
  }
  function warmDelivery(){
    if(!active.startsWith('/delivery/')||navigator.connection?.saveData||document.hidden||!navigator.onLine||stopped)return
    const periods=Array.from(panel.querySelectorAll('.delivery .filter a'),key)
      .filter(path=>allowed(path)&&!path.includes('period=all'))
    queue.clear()
    for(const path of [...delivery,...periods])queue.add(path)
    prepare()
  }
  function warm(){
    if(stopped||document.hidden||!navigator.onLine)return
    for(const path of paths)if(path!==active)load(path)
    warmDelivery()
  }
  function show(path,data){
    box?.close()
    saveDraft()
    const next=data.node.cloneNode(true)
    panel.replaceWith(next)
    panel=next
    restoreDraft()
    signature=data.signature
    active=path
    document.title=data.title
    for(const link of links){
      if(link.pathname===(path.startsWith('/delivery/')?'/delivery/':path))link.setAttribute('aria-current','page')
      else link.removeAttribute('aria-current')
    }
    setupFiles()
    setupDeliveryReport()
    warmDelivery()
  }
  async function go(path,push){
    const id=++visit
    edited=false
    const saved=tabs.get(path)
    const ready=saved&&Date.now()-saved.at<ttl
    notice.textContent=ready?'':'Открываем раздел…'
    function open(data){
      if(push)history.pushState(null,'',path)
      show(path,data)
      window.scrollTo(0,0)
    }
    if(ready){
      open(saved)
      panel.setAttribute('aria-busy','true')
    }
    const fresh=await load(path)
    if(id!==visit||stopped)return
    panel.removeAttribute('aria-busy')
    notice.textContent=''
    if(fresh?.reload){
      if(!edited)location.assign(path)
      else notice.textContent='Версия обновлена. Сохраните изменения.'
      return
    }
    if(!ready){
      if(edited&&push)return
      if(fresh)open(fresh)
      else location.assign(path)
    }else if(!fresh){
      notice.textContent='Не удалось обновить. Показаны последние данные.'
    }else if(fresh.signature!==signature){
      if(edited||panel.contains(document.activeElement)||$('#picker')?.disabled){
        notice.textContent='Данные изменились. Откройте раздел заново после ввода.'
      }else show(path,fresh)
    }
  }
  for(const name of ['pointerdown','keydown','input','change','paste']){
    document.addEventListener(name,e=>{if(panel.contains(e.target))edited=true},true)
  }
  document.addEventListener('click',e=>{
    const a=e.target.closest('header nav a,.mobiletabs a,.delivery .tabs a,.delivery .filter a')
    if(!a||stopped||e.defaultPrevented||e.button!==0||e.altKey||e.shiftKey||e.ctrlKey||e.metaKey||
       a.origin!==location.origin||!allowed(key(a))||a.target||!navigator.onLine)return
    e.preventDefault()
    if($('#picker')?.disabled){notice.textContent='Дождитесь загрузки файла.';return}
    go(key(a),key(a)!==key(location))
  })
  window.addEventListener('popstate',()=>{
    if(key(location)===active){visit++;panel.removeAttribute('aria-busy');notice.textContent='';return}
    if(stopped||!allowed(key(location))||!navigator.onLine)location.reload()
    else go(key(location),false)
  })
  document.addEventListener('visibilitychange',()=>document.hidden?clear():warm())
  window.addEventListener('pagehide',()=>{draft=null;clear()})
  window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()})
  window.addEventListener('storage',e=>{
    if(e.key==='pdc-device'&&!e.newValue){logout();location.replace('/login/')}
  })
  document.querySelector('form[action="/logout/"]').addEventListener('submit',logout)
  warm()
}
// Делегирование сохраняет жесты и после быстрой замены главного экрана.
function deliveryTabs(){
  function changed(root){
    if(root.querySelector('#schedule[data-draft],#schedule[aria-busy],.errorlist'))return true
    for(const input of root.querySelectorAll('form[method="post"] :is(input,textarea,select):not([type=hidden])')){
      if(input.matches('[type=checkbox],[type=radio]')){
        if(input.checked!==input.defaultChecked)return true
      }else if(input.matches('select')){
        const initial=input.querySelector('option[selected]')||input.options[0]
        if(initial&&input.value!==initial.value)return true
      }else if(input.value!==input.defaultValue)return true
    }
    return false
  }
  let reset
  document.addEventListener('click',event=>{
    const link=event.target.closest('.delivery .tabs a, header nav a, .mobiletabs a')
    if(!link||event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return
    const root=$('main .delivery')
    if(!root)return
    if(link.href===location.href){event.preventDefault();return}
    if(changed(root)&&!confirm('Есть несохранённые изменения. Перейти без сохранения?')){
      event.preventDefault()
      return
    }
    if(!link.closest('.delivery .tabs'))return
    // Ссылка открывается сразу. Подсветка сдвигается, пока загружается страница.
    const current=link.parentElement.querySelector('[aria-current]')
    if(!current||current===link)return
    const a=current.getBoundingClientRect(),b=link.getBoundingClientRect()
    current.style.setProperty('--slide',(b.left-a.left)+'px')
    current.style.setProperty('--stretch',b.width/a.width)
    reset=()=>{
      current.style.removeProperty('--slide')
      current.style.removeProperty('--stretch')
      reset=null
    }
  })
  window.addEventListener('pagehide',()=>reset?.())

  let start
  document.addEventListener('touchstart',event=>{
    start=null
    if(event.touches.length!==1||event.target.closest('a,button,input,textarea,select,label,summary,.scroll,#calendar,[contenteditable]'))return
    const nav=event.target.closest('.delivery')?.querySelector('.tabs[data-swipe]')
    if(!nav)return
    const {clientX:x,clientY:y}=event.touches[0]
    // Края экрана остаются для жестов «Назад» и «Вперёд» Safari.
    if(x>=30&&x<=innerWidth-30)start={nav,x,y,top:scrollY,time:event.timeStamp}
  },{passive:true})
  document.addEventListener('touchcancel',()=>{start=null},{passive:true})
  document.addEventListener('touchend',event=>{
    const from=start
    start=null
    if(!from||!from.nav.isConnected||event.touches.length||event.timeStamp-from.time>700||
       Math.abs(scrollY-from.top)>8||!window.getSelection().isCollapsed)return
    const finger=event.changedTouches[0]
    const dx=finger.clientX-from.x,dy=finger.clientY-from.y
    if(Math.abs(dx)<60||Math.abs(dx)<2*Math.abs(dy))return
    const current=from.nav.querySelector('[aria-current]')
    const next=dx<0?current?.nextElementSibling:current?.previousElementSibling
    next?.click()
  },{passive:true})
}
if(signed)deliveryTabs()
quickTabs()
setupDeliveryReport()

// Таблица и карточки остаются рабочими и без JS. Денежные значения от сервера в копейках.
function setupDeliveryReport(){
  const list=$('.delivery .shiftList'),tools=list?.querySelector('.orderTools')
  if(tools){
    const rows=Array.from(list.querySelectorAll('a[data-total]'))
    const [order,filter]=tools.querySelectorAll('select')
    const note=tools.nextElementSibling
    tools.hidden=false
    tools.onchange=()=>{
      const key=order.value==='day'?'date':order.value
      const sorted=rows.slice().sort((a,b)=>{
        const x=a.dataset[key],y=b.dataset[key]
        if(!x||!y)return Number(!x)-Number(!y)
        return BigInt(x)>BigInt(y)?-1:BigInt(x)<BigInt(y)?1:0
      })
      let count=0
      for(const row of sorted){
        const n=row.dataset.total
        row.hidden=filter.value==='loss'?(!n||BigInt(n)>=0n):filter.value==='missing'?!!n:false
        if(!row.hidden)count++
        list.append(row)
      }
      note.hidden=filter.value==='any'
      note.textContent='В списке '+count+' из '+rows.length+' · итоги за весь период'
    }
  }
  const trend=$('.delivery .dayTrend')
  if(trend)trend.ontoggle=()=>{
    const bars=trend.querySelector('.bars')
    if(!trend.open||!bars.hidden)return
    const days=Array.from(trend.querySelectorAll('tr[data-total]'))
    if(days.length<2)return
    let high=0n,low=0n
    for(const day of days){
      const n=BigInt(day.dataset.total||0)
      if(n>high)high=n
      if(n<low)low=n
    }
    const scale=n=>Number(96n*n/(high-low||1n))
    for(const row of days){
      const n=BigInt(row.dataset.total||0),bar=document.createElement('span')
      const h=Math.max(2,Math.abs(scale(n)))
      bar.className=!row.dataset.total?'gap':n<0n?'loss':''
      bar.style.height=h+'px'
      bar.style.marginTop=Math.max(0,scale(high)-(n>0n?h:0))+'px'
      bar.title=row.cells[0].textContent+' · '+row.cells[1].textContent
      bars.append(bar)
    }
    bars.hidden=false
  }
  for(const block of document.querySelectorAll('.delivery .whatIf'))setupTrial(block)
}

// Фиксируем только введённые значения. Остаток распределяем по свободным датам.
function setupTrial(block){
  const input=block.querySelector('input'),out=block.querySelector('output')
  const days=[...block.querySelectorAll('[data-day]')]
  const repeat=block.querySelector('.trialRepeat')
  const done=Number(block.dataset.done),target=Number(block.dataset.target)
  const plan=Array(days.length||1).fill(null)
  let current=0,suggestion=0
  function render(){
    const total=plan.reduce((sum,n)=>sum+(n??0),done)
    const free=plan.filter(n=>n===null).length
    const left=Math.max(0,target-total)
    const base=free?Math.floor(left/free):0
    const extra=free?left%free:0
    let rank=0
    const values=plan.map(n=>n??(base+Number(rank++ < extra)))
    suggestion=values[current]
    input.placeholder=String(suggestion)
    days.forEach((button,i)=>{
      button.setAttribute('aria-pressed',String(i===current))
      button.classList.toggle('fixed',plan[i]!==null)
      const number=button.querySelector('b')
      if(number.textContent!==String(values[i]))number.textContent=values[i]
      button.setAttribute('aria-label',button.dataset.day+(plan[i]===null?' нужно ':' план ')+values[i])
    })
    block.querySelector('label span').textContent=days[current]?.dataset.day||'за выход'
    if(repeat){
      repeat.disabled=false
      const caption='По '+suggestion+' на все выходы'
      if(repeat.textContent!==caption)repeat.textContent=caption
    }
    input.removeAttribute('aria-invalid')
    out.replaceChildren()
    const line=document.createElement('strong'),hint=document.createElement('span')
    const first=plan.findIndex(n=>n!==null)
    let title='Сейчас'
    if(first>=0){
      title=free?'По выбранным дням':days.length?'К сроку':'После выхода'
      if(days.length&&first===0&&free===plan.length-1)title='После '+days[0].dataset.day
    }
    line.textContent=title+' · '+total+' из '+target
    if(!left)hint.textContent=total===target?'Цель достигнута':'Сверх цели +'+(total-target)
    else if(!free)hint.textContent=(days.length?'Не хватит ':'Останется ')+left
    else if(free===plan.length)hint.textContent=days.length?'Осталось '+left+' · выберите день':'До цели '+left
    else if(free===1)hint.textContent='На '+days[plan.indexOf(null)].dataset.day+' останется '+left
    else hint.textContent='Осталось '+left+' · '+(extra?base+'–'+(base+1):'по '+base)+' за выход'
    out.append(line,hint)
  }
  function select(index){
    current=index
    input.value=plan[index]??''
    render()
  }
  function update(){
    const raw=input.value.trim()
    if(raw&&!/^\d{1,6}$/.test(raw)){
      plan[current]=null
      render()
      input.setAttribute('aria-invalid','true')
      out.textContent='Введите целое число от 0 до 999999'
      if(repeat)repeat.disabled=true
      return
    }
    plan[current]=raw?Number(raw):null
    render()
  }
  days.forEach((button,i)=>button.onclick=()=>select(i))
  for(const button of block.querySelectorAll('[data-step]')){
    button.onclick=()=>{
      input.value=Math.max(0,Math.min(999999,suggestion+Number(button.dataset.step)))
      update()
    }
  }
  input.oninput=update
  input.onchange=()=>{if(input.value!==String(plan[current]??''))update()}
  input.onclick=()=>input.select()
  input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();input.blur()}}
  if(repeat)repeat.onclick=()=>{plan.fill(suggestion);select(current)}
  block.querySelector('.trialReset').onclick=()=>{plan.fill(null);select(0);days[0]?.parentElement.scrollTo(0,0)}
  select(0)
  block.hidden=false
}
