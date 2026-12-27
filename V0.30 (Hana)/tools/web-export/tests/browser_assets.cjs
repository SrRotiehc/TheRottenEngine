const path=require("node:path");
const deps=process.env.TRE_WEB_TEST_RUNTIME;
if(!deps)throw Error("Set TRE_WEB_TEST_RUNTIME");
const {chromium}=require(path.join(deps,"node_modules/playwright"));
const bundled=require(path.join(deps,"node_modules/@sparticuz/chromium"));
(async()=>{
 const browser=await chromium.launch({executablePath:await bundled.executablePath(),headless:true,args:[...bundled.args,"--enable-unsafe-swiftshader"]});
 try{
  const page=await browser.newPage();
  page.on("console",m=>console.log("console",m.text()));
  page.on("pageerror",m=>console.log("pageerror",m.message));
  const session=await page.context().newCDPSession(page);
  let contexts=0,nodes=0;
  await session.send("WebAudio.enable");
  session.on("WebAudio.contextCreated",()=>contexts++);
  session.on("WebAudio.audioNodeCreated",()=>nodes++);
  await page.goto((process.env.TRE_WEB_TEST_URL||"http://127.0.0.1:8765/export-assets2/"));
  await page.locator("#start").click();
  await page.waitForFunction(()=>document.body.dataset.assets==="pass" ||document.body.dataset.result==="fail");
  if(await page.locator("body").getAttribute("data-result")==="fail")throw Error(await page.locator("#status").textContent());
  console.log("TRE_WEB_GLTF_GLB_JPEG_WEBP_AND_JPEG_EXPORT_OK");
  await page.keyboard.down("s");
  await page.waitForFunction(()=>["playing","finished"].includes(document.body.dataset.audio) ||document.body.dataset.result==="fail");
  await page.keyboard.up("s");
  if(await page.locator("body").getAttribute("data-result")==="fail")throw Error(await page.locator("#status").textContent());
  await page.waitForFunction(()=>document.body.dataset.audio==="finished" ||document.body.dataset.result==="fail",{timeout:10000});
  if(await page.locator("body").getAttribute("data-result")==="fail")throw Error(await page.locator("#status").textContent());
  if(contexts<1||nodes<1)throw Error("expected real WebAudio context and nodes");
  console.log("TRE_WEB_NATIVE_AUDIO_OK",contexts,nodes);
  await page.locator("#stop").click();
  await page.waitForFunction(()=>document.body.dataset.result==="stopped");
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
