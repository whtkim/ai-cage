// Production smoke test. Reads a registered instance and intercepts all mutations.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
;(async()=>{
  const browser=await chromium.launch({headless:true})
  try{
    const url=process.argv[2]||'http://127.0.0.1:16000'
    assert.match(url,/^http:\/\/127\.0\.0\.1:\d+$/)
    const page=await browser.newPage({viewport:{width:1360,height:860}})
    page.setDefaultTimeout(6000)
    const errors=[],writes=[]
    page.on('pageerror',e=>{console.error(e);errors.push(e.message)})
    page.on('response',r=>{if(!r.ok())errors.push(r.url())})
    const click=s=>page.locator(s).first().click()
    const act=(name,scope='')=>click(scope+' [data-act="'+name+'"]')
    const close=()=>page.keyboard.press('Escape')
    const shot=async name=>{
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
      if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+'/'+name+'.png'})
    }
    await page.route(url+'/api/action',async route=>{
      const data=route.request().postDataJSON()
      if(['images','logs','health','catalog','shares','browse','tailscaleStatus'].includes(data.action))return route.continue()
      writes.push(data)
      return route.fulfill({json:{ok:true}})
    })
    await page.goto(url)
    await page.waitForSelector('.instance')
    await shot('dashboard-live')
    await act('manage','.row .tools')
    await shot('panel-live')
    for(const name of ['edit','net','files','image','apps','snap','log','clone']){
      const b=page.locator('#panel [data-act='+name+']')
      if(await b.isDisabled())continue
      await b.click()
      await page.waitForSelector('#modal[open] form:not([inert])')
      console.log(name,await page.locator('#modal-title').textContent())
      assert.equal(await page.locator('#modal [role=alert]').textContent(),'')
      await close()
      await page.waitForSelector('#modal',{state:'hidden'})
    }
    await close()
    await act('create')
    await page.fill('[name=name]','uitestdesktop')
    await click('[name=zone]')
    await page.getByRole('option',{name:'Asia/Singapore'}).click()
    for(const [field,value] of [['mode','独立网关'],['upstream','Tailscale Exit Node']]){
      await click('label:has([name='+field+']) button')
      await page.getByRole('option',{name:value}).click()
    }
    await shot('create-live')
    await click('#modal .primary')
    await page.waitForSelector('#modal',{state:'hidden'})
    assert.equal(writes.length,1)
    assert.equal(writes[0].upstream,'tailscale')
    assert.equal(writes[0].timezone,'Asia/Singapore')
    assert(!('proxy-port' in writes[0]))
    await act('lang')
    await click('[data-locale="1"]')
    await act('theme')
    for(const section of ['images','backup','trash','logs','prefs','home'])await click('[data-section='+section+']')
    await shot('dark-live')
    await page.setViewportSize({width:390,height:844})
    await shot('mobile-live')
    await act('create')
    await page.waitForSelector('#modal[open]')
    await shot('mobile-form-live')
    assert.deepEqual(errors,[])
    console.log('Console smoke passed')
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
