const {chromium}=require('playwright');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const [port,work]=process.argv.slice(2);
const root=path.resolve(__dirname,'../..');
let stage='startup';
(async()=>{
 const http=require('node:http'),fs=require('node:fs');
 const server=http.createServer((request,response)=>{
  if(request.url.startsWith('/mobile-sync/')){
   const proxy=http.request({hostname:'127.0.0.1',port,path:request.url.replace('/mobile-sync',''),method:request.method,headers:{...request.headers,host:`127.0.0.1:${port}`}},upstream=>{response.writeHead(upstream.statusCode,upstream.headers);upstream.pipe(response)});
   proxy.on('error',()=>{response.writeHead(502);response.end()});request.pipe(proxy);return;
  }
  const pathname=new URL(request.url,'http://127.0.0.1').pathname;
  const file=path.join(root,'web/dist',pathname==='/'?'index.html':pathname);
  if(!file.startsWith(path.join(root,'web/dist'))||!fs.existsSync(file)){response.writeHead(404);response.end();return}
  response.setHeader('Content-Type',file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':file.endsWith('.html')?'text/html':'application/octet-stream');
  fs.createReadStream(file).pipe(response);
 });
 await new Promise(resolve=>server.listen(5187,'127.0.0.1',resolve));
 let browser;
 try{
  browser=await chromium.launch({headless:true,...(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{})});
  const page=await browser.newPage({viewport:{width:1280,height:900}});
  const errors=[];page.on('pageerror',e=>errors.push(e.name));
  await page.route('**/*',async route=>{
   const url=new URL(route.request().url());
   if(url.hostname!=='127.0.0.1')return route.abort();
   if(url.pathname==='/api/plans')return route.fulfill({json:{plans:['a','b','c'].map(id=>({plan_id:id,destination:`Synthetic ${id}`,start_date:'2030-01-01',days:2,generated_at:'2030-01-01',saved_at:'2030-01-01'}))}});
   if(url.pathname==='/api/preferences')return route.fulfill({json:{preferences:[]}});
   if(url.pathname.startsWith('/api/'))return route.abort();
   return route.continue();
  });
  stage='open';await page.goto('http://127.0.0.1:5187/');
  await page.getByRole('button',{name:'随身行程 · 同步到手机'}).click();
  const first=page.getByRole('checkbox',{name:/Synthetic a/}),second=page.getByRole('checkbox',{name:/Synthetic b/});
  await first.check();await second.check();
  stage='pair';await page.getByRole('button',{name:'同步到手机（2）',exact:true}).click();
  const qr=page.getByRole('img',{name:'电脑配对二维码'});await qr.waitFor();
  assert.equal(await page.getByRole('dialog').count(),1);
  assert.equal(await page.locator('.mobile-sync-pin').count(),0);
  await page.getByRole('button',{name:'核对指纹',exact:true}).click();assert.ok((await page.locator('.mobile-sync-pin').textContent()).length>64);
  await page.getByRole('button',{name:'核对指纹',exact:true}).click();
  const rect=await qr.boundingBox();assert.ok(rect.width>=400&&rect.height>=400);
  // Only synthetic QR material in this temporary screenshot.
  await page.screenshot({path:path.join(work,'web-synthetic-modal.png')});
  stage='close';await page.keyboard.press('Escape');assert.equal(await page.getByRole('dialog').count(),0);
  stage='update';await first.uncheck();await page.getByRole('button',{name:'已配对，仅更新所选资料'}).click();
  await page.getByRole('status').filter({hasText:'已更新选择'}).waitFor();
  stage='expiry';await page.getByRole('button',{name:'同步到手机（1）',exact:true}).click();await qr.waitFor();
  await page.clock.install();await page.clock.fastForward(181000);await page.waitForTimeout(1000);assert.equal(await qr.count(),0);
  await page.getByRole('button',{name:'重新生成',exact:true}).click();await qr.waitFor();
  await page.getByRole('button',{name:'关闭二维码'}).click();
  assert.deepEqual(errors,[]);
  console.log('PASS: Web UI with real control API; multi-select, QR modal, collapsed pin, Escape, selected-only update, expiry refresh');
 }finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve))}
})().catch(error=>{console.error(`FAIL: Web integration stage=${stage} type=${error.name}`);process.exitCode=1});
