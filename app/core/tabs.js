// В памяти этой вкладки только три стартовых экрана. Формы и фильтры открываются обычным способом.
function quickTabs(){
  let panel=$('#tabPanel')
  if(!panel||!signed||!window.AbortController)return
  const paths=['/','/delivery/','/files/']
  const tabs=new Map(),requests=new Map()
  const version=$('script[src]').src
  const links=document.querySelectorAll('header nav a,.mobiletabs a')
  const ttl=60000
  let active=location.pathname,visit=0,edited=false,stopped=false
  const notice=document.createElement('div')
  notice.setAttribute('role','status')
  notice.className='tabNotice'
  panel.before(notice)

  function snapshot(doc){
    const node=doc.querySelector('#tabPanel').cloneNode(true)
    node.querySelectorAll(':scope > .notice').forEach(n=>n.remove())
    // Django каждый раз выдаёт другую маску CSRF. Для сравнения игнорируем только её.
    const signature=node.innerHTML.replace(/name="csrfmiddlewaretoken" value="[a-zA-Z0-9]+"/g,'')
    return {node,signature,title:doc.title,paper:doc.body.classList.contains('paper'),at:Date.now()}
  }
  function remember(path,data){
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
    notice.textContent=''
  }
  function logout(){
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
        if(!response.ok)throw Error()
        const html=await response.text()
        if(controller.signal.aborted||stopped||document.hidden)return
        const doc=new DOMParser().parseFromString(html,'text/html')
        if(!doc.querySelector('#tabPanel')||doc.querySelector('script[src]')?.src!==version){
          stopped=true
          clear()
          return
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
  function warm(){
    if(stopped||document.hidden||!navigator.onLine)return
    for(const path of paths)if(path!==active)load(path)
  }
  function show(path,data){
    box?.close()
    const next=data.node.cloneNode(true)
    panel.replaceWith(next)
    panel=next
    signature=data.signature
    active=path
    document.title=data.title
    document.body.classList.toggle('paper',data.paper)
    for(const link of links){
      if(link.pathname===path)link.setAttribute('aria-current','page')
      else link.removeAttribute('aria-current')
    }
    setupFiles()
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
    const a=e.target.closest('header nav a,.mobiletabs a')
    if(!a||stopped||e.defaultPrevented||e.button!==0||e.altKey||e.shiftKey||e.ctrlKey||e.metaKey||
       !paths.includes(a.getAttribute('href'))||a.target||!navigator.onLine)return
    e.preventDefault()
    if($('#picker')?.disabled){notice.textContent='Дождитесь загрузки файла.';return}
    const note=$('#id_note')
    if(note&&note.value!==note.defaultValue&&!confirm('Уйти без сохранения заметки?'))return
    go(a.pathname,a.pathname!==location.pathname)
  })
  window.addEventListener('popstate',()=>{
    if(location.pathname===active){visit++;panel.removeAttribute('aria-busy');notice.textContent='';return}
    if(stopped||!paths.includes(location.pathname)||location.search||!navigator.onLine)location.reload()
    else go(location.pathname,false)
  })
  document.addEventListener('visibilitychange',()=>document.hidden?clear():warm())
  window.addEventListener('pagehide',clear)
  window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()})
  window.addEventListener('storage',e=>{
    if(e.key==='pdc-device'&&!e.newValue){logout();location.replace('/login/')}
  })
  document.querySelector('form[action="/logout/"]').addEventListener('submit',logout)
  warm()
}
quickTabs()
