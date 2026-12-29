const path=require("node:path");
const deps=process.env.TRE_WEB_TEST_RUNTIME;
if(!deps)throw Error("Set TRE_WEB_TEST_RUNTIME");
const {chromium}=require(path.join(deps,"node_modules/playwright"));
const bundled=require(path.join(deps,"node_modules/@sparticuz/chromium"));
(async()=>{
const browser=await chromium.launch({executablePath:await bundled.executablePath(),headless:true,args:[...bundled.args,"--enable-unsafe-swiftshader"]});
try{
 const page=await browser.newPage();
 await page.goto(process.env.TRE_WEB_TEST_URL);
 await page.locator("#start").click();
 await page.waitForFunction(()=>document.body.dataset.textures==="pass"||document.body.dataset.result==="fail");
 if(await page.locator("body").getAttribute("data-result")==="fail")throw Error(await page.locator("#status").textContent());
 console.log("TRE_WEB_SIZED_TEXTURE_PIXELS_AND_VALIDATION_OK");
 const sample=async()=>await page.evaluate(async()=>{
   const a=Number(document.body.dataset.frames);
   const t=performance.now();await new Promise(r=>setTimeout(r,2100));
   return (Number(document.body.dataset.frames)-a)*1000/(performance.now()-t);
 });
 const capped=await sample();
 if(capped<15||capped>22)throw Error("unexpected cap "+capped);
 await page.keyboard.down("u");
 await page.waitForTimeout(500);
 await page.keyboard.up("u");
 const uncapped=await sample();
 if(uncapped<capped+5)throw Error("uncapped did not speed up: "+uncapped);
 console.log("TRE_WEB_COOPERATIVE_FPS_OK",capped,uncapped);
 await page.locator("#stop").click();
 await page.waitForFunction(()=>document.body.dataset.result==="stopped");
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
