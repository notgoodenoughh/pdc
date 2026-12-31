// Список общих ресурсов берётся из той же сборки, что и разметка.
const files=['/capture/', '__CSS__', '__JS__']
const cacheName='pdc-capture-13-__MODULES__-'+files.slice(1).map(path=>path.split('/').pop()).join('-')
self.addEventListener('install',event=>event.waitUntil((async()=>{
  const cache=await caches.open(cacheName)
  await cache.addAll(files.map(path=>new Request(path,{redirect:'error'})))
  await self.skipWaiting()
})()))
self.addEventListener('activate',event=>event.waitUntil((async()=>{
  for(const name of await caches.keys())if(name.startsWith('pdc-capture-')&&name!==cacheName)await caches.delete(name)
  // При поддержке браузером сеть запускается параллельно с пробуждением worker.
  try{await self.registration.navigationPreload?.enable()}catch{}
  await self.clients.claim()
})()))
async function navigation(event){
  const fallback=()=>caches.match('/capture/',{cacheName})
  const controller=new AbortController()
  let timer
  try{
    const network=async()=>await event.preloadResponse||fetch(event.request,{signal:controller.signal})
    const cutoff=new Promise(resolve=>{
      timer=setTimeout(()=>{controller.abort();resolve(null)},6000)
    })
    const response=await Promise.race([network(),cutoff])
    if(response&&![502,503,504].includes(response.status))return response
    return await fallback()||response||Response.error()
  }catch{return await fallback()||Response.error()}
  finally{clearTimeout(timer)}
}
self.addEventListener('fetch',event=>{
  const r=event.request,u=new URL(r.url)
  if(u.origin!==location.origin||r.method!=='GET')return
  if(u.pathname==='/capture/'){
    event.respondWith(navigation(event))
  }else if(!u.search&&files.includes(u.pathname)){
    event.respondWith((async()=>{
      const saved=await caches.match(u.pathname,{cacheName})
      if(saved)return saved
      return await event.preloadResponse||fetch(r)
    })())
  }else if(r.mode==='navigate')event.respondWith(u.pathname==='/'&&!u.search&&self.ReadableStream?start(event):navigation(event))
})
// Только для медленного запуска корневой страницы. Не сохраняем ответ с данными.
const launch=`<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
__ICONS__
<title>Сегодня · PDC</title><style>
#launch{position:fixed;inset:0;z-index:100;background:#f4f5f2;color:#123e35;display:grid;place-content:center;justify-items:center;gap:18px;font:700 26px system-ui}
#launch i{width:88px;height:3px;border-radius:4px;overflow:hidden;background:#10594d25}
#launch i:after{content:"";display:block;width:45%;height:100%;background:#148674;animation:travel .9s ease-in-out infinite alternate}
@keyframes travel{to{transform:translateX(125%)}}
@media(prefers-reduced-motion:reduce){#launch i:after{animation:none;width:100%}}
@media(prefers-color-scheme:dark){#launch{background:#101615;color:#edf5f1}}
</style></head><body class="signed paper"><div id="launch" role="status" aria-label="Открываем PDC">
<svg width="64" height="64" viewBox="0 0 32 32"><rect width="32" height="32" rx="10" fill="#115d57"/><path d="M8 23V10h11a5 5 0 010 10h-6v-5h6" fill="none" stroke="#dcffc2" stroke-width="3" stroke-linecap="round"/></svg>PDC<i></i></div>`

async function start(event){
  const pending=navigation(event)
  const fast=await Promise.race([pending,new Promise(resolve=>setTimeout(resolve,130))])
  if(fast)return fast
  const blank=await caches.match('/capture/',{cacheName})
  if(!blank)return pending
  const headers=new Headers({'Content-Type':'text/html; charset=utf-8','Cache-Control':'private, no-store'})
  for(const key of ['Content-Security-Policy','X-Frame-Options','X-Content-Type-Options','Referrer-Policy','Cross-Origin-Opener-Policy']){
    if(blank.headers.has(key))headers.set(key,blank.headers.get(key))
  }
  if(!headers.has('Content-Security-Policy'))return pending
  const encoder=new TextEncoder()
  return new Response(new ReadableStream({
    async start(stream){
      const send=text=>stream.enqueue(encoder.encode(text))
      send(launch)
      let target='/capture/'
      try{
        const res=await pending
        if(res.type==='opaqueredirect'||res.redirected)target='/login/'
        else if(res.status===200&&res.url===event.request.url){
          const html=await res.text()
          const body='<body class="signed paper">'
          const at=html.indexOf(body)
          const resources=html.match(/<link rel="stylesheet" href="\/ui\/[a-f0-9]+\.css">\s*<script defer src="\/ui\/[a-f0-9]+\.js"><\/script>/)
          if(at>0&&resources&&res.headers.get('Content-Security-Policy')===headers.get('Content-Security-Policy')){
            send(resources[0]+'<style>#launch{display:none}</style>'+html.slice(at+body.length))
            stream.close()
            return
          }
          target='/?open=1'
        }else if(res.status===403)target='/login/'
      }catch{}
      send('<meta http-equiv="refresh" content="0;url='+target+'"><style>#launch{display:none}</style><a href="'+target+'">Продолжить</a></body></html>')
      stream.close()
    }
  }),{headers})
}
