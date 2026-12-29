const path=require("node:path");
const deps=process.env.TRE_WEB_TEST_RUNTIME;
if(!deps)throw Error("Set TRE_WEB_TEST_RUNTIME to the directory containing node_modules");
const {chromium}=require(path.join(deps,"node_modules/playwright"));
const bundled=require(path.join(deps,"node_modules/@sparticuz/chromium"));
(async()=>{
 const browser=await chromium.launch({executablePath:await bundled.executablePath(),headless:true,args:[...bundled.args,"--enable-unsafe-swiftshader"]});
 try{
  const context=await browser.newContext({hasTouch:true,viewport:{width:480,height:800}});
  const page=await context.newPage();
  page.on("console",m=>console.log("console",m.text().slice(0,300)));
  page.on("pageerror",m=>console.log("pageerror",m.message));
  const start=async()=>{
   await page.locator("#start").click();
   await page.waitForFunction(()=>["running","fail"].includes(document.body.dataset.result),{timeout:30000});
   if(await page.locator("body").getAttribute("data-result")==="fail")throw Error(await page.locator("#status").textContent());
   await page.waitForFunction(()=>Number(document.body.dataset.frames)>=6 || document.body.dataset.result==="fail");
   if(await page.locator("body").getAttribute("data-result")==="fail")throw Error(await page.locator("#status").textContent());
   return Number(await page.locator("body").getAttribute("data-visits"))
  };
  await page.goto(process.env.TRE_WEB_TEST_URL||"http://127.0.0.1:8765/export-lifecycle/");
  if(await start()!==1)throw Error("first save counter");
  await page.keyboard.down("d");
  await page.waitForFunction(()=>Number(document.body.dataset.position)>.3);
  await page.keyboard.up("d");
  console.log("TRE_WEB_KEYBOARD_OK");
  const box=await page.locator("#canvas").boundingBox();
  const session=await context.newCDPSession(page);
  await session.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x:box.x+box.width*.3,y:box.y+box.height*.5}]});
  await page.waitForFunction(()=>Number(document.body.dataset.touches)>0,{timeout:5000});
  const x=Number(await page.locator("body").getAttribute("data-touchx"));
  if(Math.abs(x-.3)>.08)throw Error("touch not normalized "+x);
  await session.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
  await page.waitForFunction(()=>document.body.dataset.touches==="0");
  console.log("TRE_WEB_TOUCH_OK normalized",x);
  await page.locator("#stop").click();
  await page.waitForFunction(()=>document.body.dataset.result==="stopped");
  if(await page.locator("body").getAttribute("data-storage")!=="synchronized")throw Error("save sync failed");
  await page.reload();
  if(await start()!==2)throw Error("persisted save not restored");
  console.log("TRE_WEB_SAVE_RELOAD_EXTRACT_OK");
  await page.locator("#stop").click();
  await page.waitForFunction(()=>document.body.dataset.result==="stopped");
  console.log("TRE_WEB_LIFECYCLE_OK");
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
