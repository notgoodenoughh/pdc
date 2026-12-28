// Список общих ресурсов берётся из той же сборки, что и разметка.
const files=['/capture/', '__CSS__', '__JS__']
const cacheName='pdc-capture-9-'+files.slice(1).map(path=>path.split('/').pop()).join('-')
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
  if(u.pathname==='/capture/'||(!u.search&&files.includes(u.pathname))){
    event.respondWith((async()=>{
      const saved=await caches.match(u.pathname,{cacheName})
      if(saved)return saved
      return await event.preloadResponse||fetch(r)
    })())
  }else if(r.mode==='navigate')event.respondWith(navigation(event))
})
