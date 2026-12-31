const {chromium,webkit,devices}=require('playwright')
const iphone=process.argv.includes('--iphone')
const {execFileSync,spawn}=require('child_process'),fs=require('fs'),path=require('path'),assert=require('assert'),{once}=require('events')
fs.mkdirSync('private',{recursive:true})
const root=fs.mkdtempSync(path.join(require('os').tmpdir(),'pdc-qa-')),pw=require('crypto').randomBytes(20).toString('hex')
const port=process.argv.includes('--daily')?'18769':'18765'
const py=path.resolve('.venv/Scripts/python.exe'), url='http://127.0.0.1:'+port
let server,browser
process.env.PDC_DATA=root
const marker=path.join(root,'success.json')
if(iphone){
  process.env.PYTHONPATH=root
  process.env.DJANGO_SETTINGS_MODULE='qa_settings'
  fs.writeFileSync(path.join(root,'qa_settings.py'),'from core.settings import *\nVAULT_STATE=DATA\n')
  const stamp=new Date().toISOString().replace(/[-:]/g,'').slice(0,15)+'Z'
  fs.writeFileSync(marker,JSON.stringify({name:stamp+'-'+'e'.repeat(64)+'.age',sha256:'f'.repeat(64)}))
}
function manage(...args){execFileSync(py,['app/manage.py',...args])}
async function start(){
server=spawn(py,['app/manage.py','serve','--port',port],{stdio:'inherit'})
for(let i=0;i<60;i++){if(server.exitCode!==null)throw Error('server exited');try{if((await fetch(url+'/login/')).ok)return}catch{}await new Promise(r=>setTimeout(r,100))}
throw Error('server')
}
async function stop(){if(server.exitCode!==null)return;let done=once(server,'exit');server.kill();await done;server=null}
async function run(){
manage('migrate','--noinput')
process.env.QA_PASS=pw
manage('shell','-c','import os;from django.contrib.auth.models import User;User.objects.create_user("owner",password=os.environ["QA_PASS"])')
delete process.env.QA_PASS
await start()
browser=iphone?await webkit.launch():await chromium.launch({channel:'chrome',headless:true})
const context=await browser.newContext(iphone?{...devices['iPhone 13'],deviceScaleFactor:1}:{viewport:{width:390,height:844}})
let page=await context.newPage()
page.setDefaultTimeout(6000)
async function enter(){
await page.goto(url)
assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
await page.fill('#password',pw)
await page.click('button')
await page.waitForSelector('.desk .notes')
}
await enter()
if(process.argv.includes('--viewer'))return require('./viewer.cjs')(page,url,manage,iphone)
if(process.argv.includes('--modules'))return require('./modules.cjs')({page,url,manage,iphone,start,stop})
if(process.argv.includes('--daily'))return require('./daily.cjs')(page,url,manage,iphone)
if(process.argv.includes('--finance'))return require('./finance.cjs')(page,url,manage,iphone)
if(process.argv.includes('--speech')){
  execFileSync(py,['ops/speech_assets.py',root])
  return require('./speech.cjs')(page,url,iphone)
}
if(process.argv.includes('--latency')){
  await page.route('**/delivery/**',async route=>{
    await new Promise(resolve=>setTimeout(resolve,300))
    await route.continue()
  })
  await page.goto(url+'/delivery/')
  await page.waitForTimeout(1400)
  for(const name of ['Цели','Сценарии','Параметры','Смены','Неделя','День','Месяц']){
    const selector=['Неделя','День','Месяц'].includes(name)?'.delivery .filter a':'.delivery .tabs a'
    const a=page.locator(selector).filter({hasText:name}).first()
    await a.waitFor()
    const t=Date.now()
    await a.evaluate(el=>el.click())
    await page.locator(selector+'[aria-current]').filter({hasText:name}).waitFor()
    console.log(name, Date.now()-t)
  }
  return
}
if(process.argv.includes('--goals'))return require('./goals.cjs')(page,url,manage,iphone)
if(process.argv.includes('--header'))return require('./header.cjs')(page,url)
assert((await page.innerText('.range-m')).includes('пока нет смен'))
await page.click('.notes summary')
await page.fill('textarea','Тест сохранения')
await page.click('button:text("Сохранить")')
await page.waitForSelector('.notice')
for(let width of [320,390,1280]){
await page.setViewportSize({width,height:844})
for(let route of ['/','/data/','/settings/']){
assert((await page.goto(url+route)).ok())
assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
if(route=='/'&&width==390)await page.screenshot({path:'private/mobile.png'})
}}
await page.fill('#id_title','Тест PDC')
await page.click('button:text("Сохранить")')
await page.waitForSelector('.notice')
await page.goto(url+'/delivery/parameters/')
await page.fill('#id_price','60,00')
await page.fill('#id_burn','11')
await page.fill('#id_wear','3')
await page.click('button:text("Сохранить")')
await page.waitForURL(url+'/delivery/')
await page.goto(url)
await page.setViewportSize({width:390,height:844})
await page.locator('.record')[iphone?'tap':'click']()
await page.waitForSelector('#id_amount')
assert((await page.textContent('.moreShift')).includes('Параметры от'))
assert.equal(await page.inputValue('#id_basis'),'net')
await page.fill('#id_amount','2350')
await page.fill('#id_orders','8')
await page.fill('#id_km','100')
await page.fill('#id_start','18:00')
await page.fill('#id_end','22:00')
assert(await page.isChecked('#id_zero_costs'))
await page.click('.moreShift > summary')
await page.locator('summary').filter({hasText:'Бонусы и расходы'}).click()
await page.fill('#id_bonus','0')
await page.click('button:text("Сохранить смену")')
await page.waitForSelector('.metric')
assert((await page.innerText('.metric')).replace(/\s/g,'').includes('1690₽'))
await page.goto(url)
for (const width of [320,375,390,430,1280]){
 await page.setViewportSize({width,height:844})
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'home '+width)
 assert(await page.locator('.record').evaluate(e=>e.getBoundingClientRect().height>=44))
 assert((await page.innerText('.range-m strong')).replace(/\s/g,'').includes('1690₽'))
 if(iphone && width===390)await page.screenshot({path:'private/iphone-home.png', fullPage:true})
 if(!iphone && width===1280)await page.screenshot({path:'private/desktop-home.png',fullPage:true})
}
await page.setViewportSize({width:390,height:844})
if(iphone){
 assert.equal(await page.locator('.caution').count(),0)
 fs.writeFileSync(marker,JSON.stringify({name:'20200101T010000Z-'+'e'.repeat(64)+'.age',sha256:'f'.repeat(64)}))
 await page.reload()
 assert((await page.innerText('.caution')).includes('просрочена'))
 await page.screenshot({path:'private/iphone-warning.png'})
 await page.locator('.caution').tap()
 await page.waitForSelector('#vault')
 await page.goto(url)
}
await page.locator('.tile[href^="/delivery/shift/"]')[iphone?'tap':'click']()
await page.waitForSelector('.metric')
await page.goto(url)
await page.locator('.range-m')[iphone?'tap':'click']()
await page.waitForSelector('.metrics')
assert((await page.innerText('.metrics')).replace(/\s/g,'').includes('1690₽'))
await page.goto(url+'/delivery/new/')
await page.fill('#id_amount','1350')
await page.click('.moreShift > summary')
await page.locator('summary').filter({hasText:'Бонусы и расходы'}).click()
await page.fill('#id_bonus','1400')
await page.click('button:text("Сохранить смену")')
await page.waitForSelector('.errorlist')
assert(await page.locator('#id_bonus').isVisible())
assert.equal(await page.inputValue('#id_amount'),'1350')
assert((await page.innerText('body')).includes('бонус превышает итог'))
await page.goto(url+'/delivery/plans/new/?history=1')
await page.fill('#id_shifts','5')
await page.click('button:text("Сохранить")')
await page.waitForSelector('table')
for (const width of [320,390,1280]){
  await page.setViewportSize({width,height:844})
  for(const path of ['/delivery/','/delivery/new/','/delivery/plans/','/delivery/payment/','/delivery/parameters/','/delivery/plans/new/','/delivery/shift/1/']){
    assert((await page.goto(url+path)).ok())
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),width+' '+path)
    if(width===390 && ['/delivery/','/delivery/new/'].includes(path))
      await page.screenshot({path:'private/'+(path==='/delivery/'?'report':'entry')+'.png'})
  }
}
await page.goto(url+'/data/')
await page.click('button:text("Создать копию")')
let msg=await page.textContent('.notice[role=status]')
assert(msg.includes('SHA-256'))
await stop()
await start()
async function verify(){
await page.goto(url)
assert.equal(await page.inputValue('textarea'),'Тест сохранения')
assert.equal(await page.innerText('h1'),'Тест PDC')
const data=await (await page.request.get(url+'/delivery/export/json/')).json()
assert.equal(data.shifts.length,1)
assert.equal(Number(data.shifts[0].calculated.result),1690)
assert.equal(data.scenarios.length,1)
}
await verify()
await stop()
const copy=path.join(root,'backups',fs.readdirSync(path.join(root,'backups'))[0])
process.env.PDC_DATA=path.join(root,'recovered')
fs.mkdirSync(process.env.PDC_DATA)
execFileSync(py,['pdc.py','restore',copy,path.join(process.env.PDC_DATA,'pdc.sqlite3')])
await start()
await page.goto(url)
assert(page.url().includes('/login/'))
await enter()
await verify()
if(process.argv.includes("--mobile"))await require("./mobile.cjs")({page,url,start,stop,iphone})
if(process.argv.includes("--mobile"))await require("./receipt.cjs")(page,url,manage,iphone)
if(process.argv.includes("--mobile"))await require("./goals.cjs")(page,url,manage,iphone)
console.log('PASS',iphone?'WebKit iPhone':'Chrome','restart, backup + restore')
}
run().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{if(browser)await browser.close();if(server)server.kill()})


