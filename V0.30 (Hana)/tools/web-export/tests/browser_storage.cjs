const path=require("node:path");
const deps=process.env.TRE_WEB_TEST_RUNTIME;
if(!deps)throw Error("Set TRE_WEB_TEST_RUNTIME");
const {chromium}=require(path.join(deps,"node_modules/playwright"));
const bundled=require(path.join(deps,"node_modules/@sparticuz/chromium"));
(async()=>{
 const browser=await chromium.launch({executablePath:await bundled.executablePath(),headless:true,args:[...bundled.args,"--enable-unsafe-swiftshader"]});
 const url=(process.env.TRE_WEB_TEST_URL||"http://127.0.0.1:8765/export-storage2/");
 const start=async(page)=>{
   page.on("pageerror",m=>console.log("pageerror",m.message));
   await page.goto(url);
   await page.locator("#start").click();
   await page.waitForFunction(()=>["running","fail"].includes(document.body.dataset.result));
   if(await page.locator("body").getAttribute("data-result")==="fail")throw Error(await page.locator("#status").textContent());
 };
 try{
   if(process.argv[2]==="denied"){
   const denied=await browser.newContext();
   const page=await denied.newPage();
   await page.addInitScript(()=>Object.defineProperty(globalThis,"indexedDB",{value:undefined,configurable:true}));
   await start(page);
   if(await page.locator("body").getAttribute("data-storage")!=="temporary" ||
      await page.locator("body").getAttribute("data-persistent")!=="0")throw Error("denial was not exposed");
   console.log("TRE_WEB_STORAGE_DENIED_EXPLICIT_OK");
   await page.locator("#stop").click();
   await page.waitForFunction(()=>document.body.dataset.result==="stopped");
   return;
   }
   const ctx=await browser.newContext(), qpage=await ctx.newPage();
   await start(qpage);
   const session=await ctx.newCDPSession(qpage);
   await session.send("Storage.overrideQuotaForOrigin",{origin:new URL(url).origin,quotaSize:128*1024});
   await qpage.evaluate(()=>document.body.dataset.writeLarge="1");
   await qpage.waitForFunction(()=>document.body.dataset.writeLarge==="done");
   await qpage.locator("#stop").click();
   await qpage.waitForFunction(()=>["stopped-unsaved","stopped","fail"].includes(document.body.dataset.result),{timeout:20000});
   if(await qpage.locator("body").getAttribute("data-storage")!=="error" ||
      await qpage.locator("body").getAttribute("data-result")!=="stopped-unsaved")throw Error("quota failure not explicit: "+await qpage.locator("#storage").textContent());
   console.log("TRE_WEB_STORAGE_QUOTA_EXPLICIT_OK");
   await session.send("Storage.overrideQuotaForOrigin",{origin:new URL(url).origin,quotaSize:16*1024*1024});
   await qpage.locator("#retry-save").click();
   await qpage.waitForFunction(()=>document.body.dataset.result==="stopped");
   if(await qpage.locator("body").getAttribute("data-storage")!=="synchronized")throw Error("retry save not synchronized");
   console.log("TRE_WEB_STORAGE_QUOTA_RETRY_OK");
   await ctx.close();
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
