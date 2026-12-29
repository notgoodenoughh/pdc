const assert=require('node:assert/strict')
module.exports=async function hybrid(page,url,manage){
  manage("shell","-c",`from delivery.models import Shift
from datetime import date
for n,amount in enumerate([1200,0,550]):
    Shift.objects.create(day=date(2023,1,n+1), amount=amount, minutes=120, km=0, extra=50, withdrawal=0)`)
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  await page.setViewportSize({width:390,height:844})
  await page.goto(url+'/delivery/?period=month&on=2023-01-03')
  await page.evaluate(()=>window.hybridMarker=42)
  await page.selectOption('.orderTools select:first-child','total')
  assert.deepEqual(await page.locator('.shiftList [data-total]').evaluateAll(ls=>ls.map(l=>l.dataset.total)),['115000','50000','-5000'])
  await page.selectOption('.orderTools select:last-child','loss')
  assert.equal(await page.locator('.shiftList a[data-total]:visible').count(),1)
  await page.click('.dayTrend summary')
  await page.waitForSelector('.bars .loss')
  assert.equal(await page.locator('.bars span').count(),3)
  await page.click('.delivery .filter a[href*="period=day"]')
  await page.waitForSelector('.delivery .filter a[href*="period=day"][aria-current]')
  assert.equal(await page.locator('.shiftList [data-total]').count(),1)
  assert.equal(await page.evaluate(()=>window.hybridMarker),42)
  await page.goBack()
  await page.waitForSelector('.delivery .filter a[href*="period=month"][aria-current]')
  assert.equal(await page.evaluate(()=>window.hybridMarker),42)
  await page.click('.tabs a[href="/delivery/goals/"]')
  await page.waitForSelector('.whatIf summary')
  assert.equal(await page.evaluate(()=>window.hybridMarker),42)
  await page.click('#schedule [name=browse]:last-of-type')
  await page.waitForFunction(()=>!document.querySelector('#schedule').inert)
  // Поздний ответ не должен уничтожить пробный ввод.
  await page.click('.tabs a[href="/delivery/"]')
  await page.waitForSelector('.metric')
  let release
  const pause=new Promise(resolve=>{release=resolve})
  await page.route('**/delivery/goals/',async route=>{
    await pause
    await route.continue()
  })
  const fresh=page.waitForResponse(r=>r.url()===url+'/delivery/goals/')
  await page.click('.tabs a[href="/delivery/goals/"]')
  await page.waitForSelector('.whatIf summary',{timeout:2000})
  await page.click('.whatIf summary')
  await page.fill('.whatIf input','30')
  release()
  await fresh
  await page.waitForFunction(()=>!document.querySelector('#tabPanel').hasAttribute('aria-busy'))
  assert.equal(await page.inputValue('.whatIf input'),'30')
  await page.unroute('**/delivery/goals/')
  await page.goto(url+'/delivery/new/')
  await page.fill('#id_amount','2350')
  await page.fill('#id_km','100')
  await page.fill('#id_start','18:00')
  await page.fill('#id_end','22:00')
  await page.evaluate(()=>{
    const form=document.querySelector('.shiftpad')
    for(const [k,v] of Object.entries({price:'60',burn:'11',withdrawal_rate:'',withdrawal:'',extra:'',litres:''}))
      form.elements[k].value=v
    form.elements.zero_costs.checked=true
  })
  for(const [field,value,expected] of [['km','100','1690'],['litres','0,001','2349,94'],['withdrawal_rate','1','2326,44'],['withdrawal','2350','-0,06']]){
    const response=page.waitForResponse(r=>r.url().endsWith('/delivery/preview/')&&r.request().postData().includes(value))
    const local=await page.evaluate(([k,v])=>{
      const el=document.querySelector('.shiftpad').elements[k]
      el.value=v
      el.dispatchEvent(new Event('input',{bubbles:true}))
      return document.querySelector('#balance').textContent
    },[field,value])
    assert.equal(local,expected+' ₽')
    const verified=await (await response).json()
    assert.equal(verified.balance.replace(/\s/g,''),expected)
  }
  assert.deepEqual(errors,[])
  console.log('PASS hybrid history, sorting, filtering, bars, instant estimate and server parity')
}
