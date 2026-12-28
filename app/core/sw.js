const cacheName='pdc-capture-6'
const files=['/capture/', '/pdc.js']
self.addEventListener('install',event=>event.waitUntil((async()=>{
  const cache=await caches.open(cacheName)
  await cache.addAll(files)
  await self.skipWaiting()
})()))
self.addEventListener('activate',event=>event.waitUntil((async()=>{
  for(const name of await caches.keys())if(name.startsWith('pdc-capture-')&&name!==cacheName)await caches.delete(name)
  await self.clients.claim()
})()))
self.addEventListener('fetch',event=>{
  const r=event.request,u=new URL(r.url)
  if(u.origin!==location.origin||r.method!=='GET')return
  const page=r.mode==='navigate'
  if(!page&&u.pathname!=='/pdc.js')return
  event.respondWith((async()=>{
    const fallback=()=>caches.open(cacheName).then(cache=>cache.match(page?'/capture/':'/pdc.js'))
    if(u.pathname==='/capture/'||u.pathname==='/pdc.js')return await fallback()||fetch(r)
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),6000)
    try{
      const response=await fetch(r,{signal:controller.signal})
      return [502,503,504].includes(response.status)?await fallback():response
    }catch{return fallback()}finally{clearTimeout(timer)}
  })())
})
