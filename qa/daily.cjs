const assert=require("assert")
module.exports=async(page,url,manage,iphone)=>{
  const errors=[]
  page.on('pageerror',e=>errors.push(String(e)))
  manage("shell","-c",`from core.dates import today
from desk.models import Memo, Task
from drive.models import Document, Blob
from delivery.models import Schedule, Shift
from bills.models import Bill
from datetime import timedelta
day=today()
Schedule.objects.create(month=day.replace(day=1),days=[str(day)])
Task.objects.create(due=day,title='Проверить срок')
Memo.objects.create(text='Завтра на почту')
Bill.objects.create(due=day,anchor=day.day,kind='once',amount='14500.01',name='Кредит')
for i,name in enumerate(['Запись.pdf','Фото.jpg']):
 Document.objects.create(name=name,blob=Blob.objects.create(size=i+1,digest=str(i)*64))
Shift.objects.create(day=day-timedelta(days=1),amount=600,bonus=250,extra=0,km=100,price=50,burn=10,withdrawal=0,minutes=60)`)
  const fit=async()=>{
    for(const width of [320,390,430,1280]){
      await page.setViewportSize({width,height:844})
      await page.emulateMedia({colorScheme:width===430?'dark':'light'})
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),page.url()+width)
    }
  }
  await page.goto(url)
  assert((await page.innerText('.morning')).includes('День выхода'))
  if(iphone)await page.screenshot({path:'private/day-preview.png'})
  await fit()
  await page.goto(url+'/delivery/?period=all')
  await page.getByText('Доходность и бонусы',{exact:true}).click()
  assert(await page.getByText('Влияние за час').isVisible())
  await fit()
  await page.goto(url+'/desk/?inbox=1')
  await page.click('a[href*="task/?memo="]')
  assert(await page.inputValue('#id_due'))
  await fit()
  await page.goto(url+'/files/')
  await page.click('.fileFilters summary')
  await page.selectOption('select[name=type]','pdf')
  await page.selectOption('select[name=sort]','size')
  await page.click('.filterGrid button')
  await page.waitForURL(/type=pdf/)
  assert.equal(await page.locator('.filename').count(),1)
  await fit()
  assert.deepEqual(errors,[])
  console.log('daily OK',iphone?'WebKit':'Chrome')
}
