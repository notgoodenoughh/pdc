const assert=require("node:assert/strict")
module.exports=async function goals(page,url,manage,iphone){
  const tap=selector=>page.locator(selector)[iphone?'tap':'click']()
  manage("shell","-c",`from delivery.models import Goal,Schedule,Shift
from core.dates import today
from datetime import timedelta
now=today()
days=[now+timedelta(days=n) for n in range(1,5)]
Goal.objects.create(kind="offer",first=now-timedelta(days=2),last=days[-1],target=115,
                    amount=14000,confirmed=17,checked=now-timedelta(days=1))
Shift.objects.create(day=now,orders=9,amount=2250,minutes=240)
for month in {d.replace(day=1) for d in days}:
    Schedule.objects.create(month=month,days=[d.isoformat() for d in days if d.month==month.month])
`)
  await page.setViewportSize({width:390,height:844})
  await page.goto(url+'/delivery/goals/')
  assert((await page.innerText('.progressHead')).includes('17 из 115'))
  await page.fill('.counter input[name=confirmed]','27')
  await tap('.counter button')
  await page.waitForSelector('.progressHead strong:has-text("27 из 115")')
  assert.deepEqual(await page.locator('.goalPlan b').allTextContents(),['88','22'])
  await page.goto(url+'/delivery/goals/')
  for(const colorScheme of ['light','dark']){
    await page.emulateMedia({colorScheme})
    for(const width of [320,390,430,1280]){
      await page.setViewportSize({width,height:844})
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
      const size=await page.locator('.counter button').boundingBox()
      assert(size.height>=44 && size.y<680)
      if(width===390)await page.screenshot({path:'private/goals-'+(iphone?'wk':'chrome')+'-'+colorScheme+'.png'})
    }
  }
  await page.setViewportSize({width:390,height:844})
  await page.emulateMedia({colorScheme:'light'})
  await tap('.whatIf summary')
  const history=async()=>await (await page.request.get(url+'/delivery/export/json/')).json()
  const before=await history()
  for(const [text,expected] of [['0','Не хватит 88'],['88','Достигнут'],['-1','целое число'],['30','147 из 115']]){
    await page.fill('.whatIf input',text)
    assert((await page.innerText('.whatIf output')).includes(expected))
  }
  assert.deepEqual(await page.locator('.whatIf output b').allTextContents(),['57 из 115','58','20','147 из 115','Цель выполнена'])
  const after=await history()
  assert.deepEqual(after.counter_readings,before.counter_readings)
  assert.deepEqual(after.goals,before.goals)
  assert.deepEqual(after.schedules,before.schedules)
  await page.locator('.whatIf').screenshot({path:'private/forecast-'+(iphone?'wk':'chrome')+'.png'})
  await tap('.whatIf summary')
  console.log('PASS what-if, 0, target, invalid, 30 and unchanged history')
  await tap('.goalForecast summary')
  assert.equal(await page.locator('.goalForecast .line:has-text("22 вруч.")').count(),4)
  await page.goto(url+'/')
  assert((await page.innerText('.pair')).includes('22 вруч.'))
  console.log('PASS running total, planned handoffs, dashboard, light and dark')
  await page.setViewportSize({width:390,height:844})
  await page.goto(url+'/delivery/goals/?month=2032-12-01#calendar')
  const box=day=>'#schedule input[name=days][value="'+day+'"]'
  const move=async (direction,day)=>{
    await tap('#schedule [aria-label="'+direction+' месяц"]')
    await page.waitForSelector(box(day),{state:'attached'})
  }
  for(const d of [29,30,31])await tap(box('2032-12-'+d))
  await move('Следующий','2033-01-01')
  await tap(box('2033-01-01'))
  await move('Предыдущий','2032-12-31')
  assert.equal(await page.locator('#schedule input:checked').count(),3)
  await move('Следующий','2033-01-01')
  assert(await page.isChecked(box('2033-01-01')))
  await tap('#schedule .saveDays')
  await page.waitForURL(/month=2033-01-01#calendar/)
  await page.reload()
  assert(await page.isChecked(box('2033-01-01')))
  await move('Предыдущий','2032-12-31')
  assert.equal(await page.locator('#schedule input:checked').count(),3)
  await move('Следующий','2033-01-01')
  await tap(box('2033-01-01'))
  await move('Предыдущий','2032-12-31')
  await tap('#schedule .saveDays')
  await page.waitForURL(/month=2032-12-01#calendar/)
  await move('Следующий','2033-01-01')
  assert(!await page.isChecked(box('2033-01-01')))
  console.log('PASS calendar December, January, return, one save, reload, uncheck')
  await require('./delivery-tabs.cjs')(page,url,iphone)
  await require('./hybrid.cjs')(page,url,manage)
}
