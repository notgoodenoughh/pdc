// HTTPS с системным доверием и отдельным клиентским сертификатом.
const {chromium} = require('playwright')
const assert = require('node:assert')
const origin = 'https://192.168.1.10:8443'
async function main(){
  const browser = await chromium.launch({channel:'chrome',headless:false})
  try {
    const page = await browser.newPage({clientCertificates:[{
      origin,certPath:'private/poco/tls/pc.pem',keyPath:'private/poco/tls/pc.key'
    }]})
    page.setDefaultTimeout(10000)
    await page.goto(origin)
    console.log("Войдите вручную в окне Chrome в течение двух минут")
    await page.waitForSelector('textarea',{timeout:120000})
    for (const width of [390,1280]){
      await page.setViewportSize({width,height:844})
      await page.goto(origin+'/delivery/')
      await page.waitForSelector('.delivery')
      assert(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth))
    }
    await page.locator('header button').click()
    await page.waitForSelector('#password')
    console.log('PASS Chrome POCO authenticated home, delivery, logout')
  } finally {await browser.close()}
}
main().then(()=>process.exit(0)).catch(e=>{console.error(e.message);process.exit(1)})
