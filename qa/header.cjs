// Сравнение с главной в том же браузере, с теми же размерами и цветовой схемой.
const assert=require('node:assert/strict')
const routes=['/delivery/','/delivery/new/','/delivery/payment/','/delivery/parameters/',
  '/delivery/goals/','/delivery/goals/new/offer/','/delivery/plans/','/delivery/plans/new/',
  '/desk/','/desk/new/','/desk/task/','/garage/','/garage/profile/','/garage/new/',
  '/files/','/bills/','/bills/trend/','/bills/new/loan/','/bills/new/subscription/',
  '/system/','/data/','/settings/']
function measure(){
  const result={}
  for(const selector of ['header','header .bar','.logo','.logo svg','header nav','#pulse','#eye','.toptools form','.quickbar [data-open]','.mobiletabs']){
    const el=document.querySelector(selector),css=getComputedStyle(el)
    if(!el.getClientRects().length){result[selector]='none';continue}
    const {x,y,width,height}=el.getBoundingClientRect()
    result[selector]=[x,y,width,height,css.fontSize,css.color,css.backgroundColor,css.marginBottom]
  }
  result.canvas=getComputedStyle(document.documentElement).backgroundColor
  return result
}
module.exports=async function check(page,url){
  let count=0
  for(const colorScheme of ['light','dark']){
    await page.emulateMedia({colorScheme})
    for(const width of [320,390,850,851,1024,1280]){
      await page.setViewportSize({width,height:844})
      await page.goto(url+'/')
      const home=await page.evaluate(measure)
      for(const path of routes){
        const res=await page.goto(url+path)
        const label=[colorScheme,width,path].join(' ')
        assert.equal(res.status(),200,label)
        assert.equal(page.url(),url+path,label)
        assert.deepEqual(await page.evaluate(measure),home,label)
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),label+' overflow')
        count++
      }
      await page.goto(url+'/')
      for(const path of ['/delivery/','/files/','/']){
        await page.locator((width>850?'header nav':'.mobiletabs')+' a[href="'+path+'"]').click()
        await page.waitForURL(url+path)
        assert.deepEqual(await page.evaluate(measure),home,path)
        count++
      }
    }
  }
  await page.setViewportSize({width:390,height:844})
  await page.goto(url+'/system/')
  const ratio=await page.locator('#health').evaluate(el=>{
    const luminance=color=>{
      const [r,g,b]=color.match(/\d+/g).map(x=>x/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4)
      return .2126*r+.7152*g+.0722*b
    }
    const bg=luminance(getComputedStyle(el).backgroundColor)
    return (luminance(getComputedStyle(el.querySelector('h2')).color)+.05)/(bg+.05)
  })
  assert(ratio>=4.5,'status contrast '+ratio)
  console.log('Dark status contrast',ratio.toFixed(2))
  await page.screenshot({path:'private/header-system-dark.png'})
  await page.goto(url+'/delivery/')
  await page.screenshot({path:'private/header-delivery-dark.png'})
  console.log('PASS header',count)
  // Наблюдение аудита. Пробуем вернуться к несохранённому тексту жестом «Назад».
  await page.locator('.mobiletabs a[href="/"]').click()
  await page.click('.notes summary')
  await page.fill('#id_note','Черновик')
  await page.goBack()
  await page.waitForSelector('.delivery')
  await page.goForward()
  await page.waitForSelector('.notes')
  assert.equal(await page.inputValue('#id_note'),'Черновик')
  assert(await page.isVisible('#id_note'))
  await page.locator('.mobiletabs a[href="/delivery/"]').click()
  const other=await page.context().newPage()
  await other.goto(url+'/')
  await other.click('.notes summary')
  await other.fill('#id_note','Из другой вкладки')
  await other.click('.notes button[type=submit],.notes button:not([type])')
  await other.waitForSelector('.notice')
  await other.close()
  await page.locator('.mobiletabs a[href="/"]').click()
  await page.waitForSelector('#noteConflict')
  assert.equal(await page.inputValue('#id_note'),'Черновик')
  assert.match(await page.textContent('#noteConflict'),/Из другой вкладки/)
  await page.click('#discardDraft')
  assert.equal(await page.inputValue('#id_note'),'Из другой вкладки')
  await page.fill('#id_note','Удалить при выходе')
  await page.click('form[action="/logout/"] button')
  await page.waitForSelector('#password')
  console.log('PASS draft, conflict and logout')
}
