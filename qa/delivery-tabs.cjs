const assert=require('node:assert/strict')
module.exports=async function deliveryTabs(page,url,iphone){
  const paths=['/delivery/','/delivery/goals/','/delivery/plans/','/delivery/parameters/']
  const nav='.delivery .tabs'
  const tab=i=>nav+' a[href="'+paths[i]+'"]'
  const tap=i=>page.locator(tab(i))[iphone?'tap':'click']()
  const check=async i=>{
    await page.waitForURL(url+paths[i])
    await page.waitForSelector(tab(i)+'[aria-current="page"]')
    assert.equal(await page.locator(nav+' [aria-current]').count(),1)
    assert(await page.locator(nav).evaluate(bar=>{
      const links=Array.from(bar.children)
      return links.length===4&&links.every(el=>el.offsetTop===links[0].offsetTop&&
        el.offsetHeight>=44&&el.offsetWidth>=44&&el.scrollWidth<=el.clientWidth+1)&&
        bar.scrollWidth<=bar.clientWidth+1&&document.documentElement.scrollWidth<=innerWidth
    }),paths[i]+' width '+page.viewportSize().width)
  }
  // Одинаковая последовательность для обоих движков без нативных жестов ОС.
  const swipe=(selector,dx,dy=0,x=190)=>page.locator(selector).first().evaluate((el,[dx,dy,x])=>{
    function send(type,touches,changedTouches){
      const e=new Event(type,{bubbles:true})
      Object.assign(e,{touches,changedTouches})
      el.dispatchEvent(e)
    }
    const a={clientX:x,clientY:240},b={clientX:x+dx,clientY:240+dy}
    send('touchstart',[a],[a])
    send('touchend',[],[b])
  },[dx,dy,x])
  await page.setViewportSize({width:390,height:844})
  await page.goto(url+'/')
  await page.click('.mobiletabs a[href="/delivery/"]')
  await check(0)
  for(const width of [320,360,375,390,393,430,480]){
    await page.setViewportSize({width,height:844})
    assert(await page.locator('.delivery .filter').evaluate(bar=>{
      const links=Array.from(bar.children)
      return links.length===4&&links.every(el=>el.offsetTop===links[0].offsetTop&&
        el.offsetHeight>=44&&el.offsetHeight===links[0].offsetHeight&&el.offsetWidth>=44&&el.scrollWidth<=el.clientWidth+1)&&
        bar.scrollWidth<=bar.clientWidth+1
    }),'Кнопки периода на ширине '+width)
  }
  await page.setViewportSize({width:390,height:844})
  await swipe('.metric',105)
  await check(0)
  if(iphone){
    await swipe('.metric',-105)
  }else{
    // Дополнительно посылаем жест через подсистему ввода Chrome.
    const session=await page.context().newCDPSession(page)
    const area=page.locator('.metric').first()
    await area.scrollIntoViewIfNeeded()
    const {x,y,width,height}=await area.boundingBox()
    const finger=async(type,shift)=>session.send('Input.dispatchTouchEvent',{
      type,touchPoints:shift==null?[]:[{x:x+width*.75-shift,y:y+height/2}]
    })
    await finger('touchStart',0)
    for(const n of [20,45,75,105])await finger('touchMove',n)
    await finger('touchEnd',null)
    await session.detach()
  }
  await check(1)
  await swipe('.progressHead',130,0,10)
  await swipe('.progressHead',-120,190)
  await swipe('.progressHead',-20)
  await swipe('.counter input[name=confirmed]',-110)
  await swipe('#calendar',120)
  await check(1)
  await swipe('.progressHead',-110)
  await check(2)
  if(await page.locator('.delivery .scroll').count()){
    await swipe('.delivery .scroll',115)
    await check(2)
  }
  await swipe('.delivery h2',115)
  await check(1)
  for(const width of [320,390,430,1280]){
    await page.setViewportSize({width,height:844})
    for(const i of [3,0,2,1]){
      await tap(i)
      await check(i)
      if((width===320||width===1280)&&i===3)await page.screenshot({path:'private/parameters-'+(iphone?'wk':'chrome')+'-'+width+'.png'})
    }
  }
  await page.setViewportSize({width:390,height:844})
  await page.emulateMedia({reducedMotion:'reduce'})
  assert.equal(await page.locator(tab(1)).evaluate(el=>getComputedStyle(el,'::before').transitionDuration),'0s')
  await page.emulateMedia({reducedMotion:'no-preference'})
  await page.locator(tab(3)).press('Enter')
  await check(3)
  await swipe('.delivery h2',-90)
  await check(3)
  await page.fill('#id_price','63')
  let prompts=0
  const cancel=async d=>{prompts++;await d.dismiss()}
  page.on('dialog',cancel)
  await swipe('.delivery h2',100)
  assert.equal(prompts,1)
  assert.equal(await page.inputValue('#id_price'),'63')
  await page.goBack()
  await check(1)
  await page.click('#schedule input[name=days]')
  await page.click('#schedule [name=browse]:last-of-type')
  await page.waitForSelector('#schedule[data-draft]')
  await tap(2)
  assert.equal(prompts,2)
  assert.equal(page.url(),url+paths[1])
  page.off('dialog',cancel)
  page.once('dialog',d=>d.accept())
  await tap(2)
  await check(2)
  await tap(0)
  await check(0)
  const all='.delivery .filter a[href*="period=all"]'
  await page.locator(all)[iphone?'tap':'click']()
  await page.waitForSelector(all+'[aria-current="page"]')
  assert.equal(new URL(page.url()).searchParams.get('period'),'all')
  console.log('PASS delivery periods in one row and all-time selection')
  await page.goto(url+'/delivery/plans/new/')
  assert.equal(await page.locator(nav+'[data-swipe]').count(),0)
  assert.equal(await page.locator(nav+' [aria-current]').getAttribute('href'),paths[2])
  await swipe('.delivery h2',100)
  assert.equal(page.url(),url+'/delivery/plans/new/')
  console.log('PASS delivery tabs, swipes, layout, reduced motion, draft guards')
  await page.goto(url+'/bills/salary/')
  assert.equal(await page.inputValue('#saveRate'),'10')
  await page.evaluate(()=>Object.defineProperty(navigator,'clipboard',{configurable:true,value:{
    writeText:async value=>{window.copiedAmount=value}
  }}))
  for(const [amount,rate,expected] of [
    ['20000','10','2000'],['117,25','10','11,73'],['350,20','12.5','43,78'],
    ['0.05','10','0,01'],['99999999999,99','100','99999999999,99'],['123','0','0']
  ]){
    await page.fill('#id_amount',amount)
    await page.fill('#saveRate',rate)
    await page.click('#reserveSum')
    await page.waitForSelector('#copyReserve.copied .tick')
    assert.equal(await page.textContent('#reserveStatus'),'Скопировано')
    assert(await page.isHidden('#copyReserve .sheets'))
    assert.equal(await page.evaluate(()=>window.copiedAmount),expected)
    assert.equal(await page.inputValue('#id_amount'),amount)
  }
  await page.waitForSelector('#copyReserve:not(.copied) .sheets',{timeout:4500})
  assert(await page.isHidden('#copyReserve .tick'))
  for(const rate of ['-1','101','1,111','']){
    await page.fill('#saveRate',rate)
    assert(await page.isDisabled('#copyReserve'))
  }
  await page.fill('#saveRate','10')
  await page.fill('#id_amount','')
  assert(await page.isDisabled('#copyReserve'))
  await page.fill('#id_amount','20000')
  await page.evaluate(()=>{navigator.clipboard.writeText=async()=>{throw Error('refused')}})
  await page.click('#copyReserve')
  assert.equal(await page.inputValue('#reserveManual'),'2000')
  assert(await page.isVisible('#reserveManual'))
  assert(await page.isHidden('#copyReserve .tick'))
  assert.equal(await page.textContent('#reserveStatus'),'')
  assert((await page.textContent('#reserveHelp')).includes('вручную'))
  await page.fill('#id_amount','20001')
  assert.equal(await page.textContent('#reserveStatus'),'')
  for(const width of [320,390,430]){
    await page.setViewportSize({width,height:844})
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    assert(await page.evaluate(()=>{
      const a=document.querySelector('#saveRate').getBoundingClientRect()
      const b=document.querySelector('#reserveSum').getBoundingClientRect()
      return a.right<b.left&&a.top<=b.top&&a.bottom>=b.bottom
    }))
    if(width===390)await page.locator('.ledger .narrow').screenshot({path:'private/salary-preview.png'})
  }
  await page.setViewportSize({width:390,height:844})
  console.log('PASS savings rounding, clipboard, fallback and widths')
  for(const [kind,value] of [['advance','117,25'],['salary','200']]){
    await page.selectOption('#id_kind',kind)
    await page.fill('#id_amount',value)
    await page.click('.ledger .actions button')
    await page.waitForSelector('#salary')
    if(kind==='advance')await page.click('#salary a[href="/bills/salary/"]')
  }
  assert((await page.innerText('#salary')).includes('317,25'))
  await page.goto(url+'/')
  assert((await page.innerText('.tasks')).includes('317,25'))
  for(const width of [320,390,1280]){
    await page.setViewportSize({width,height:844})
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  }
  console.log('PASS wages and advance')
}
