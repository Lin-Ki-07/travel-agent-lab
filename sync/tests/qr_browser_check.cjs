const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),https=require('node:https'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const [url,work,java,jar]=process.argv.slice(2); let stage='launch';
async function request(payload,route,body,token){return new Promise((resolve,reject)=>{const data=body?JSON.stringify(body):null;const r=https.request(payload.address+route,{method:body?'POST':'GET',ca:payload.certificatePem,headers:{...(data?{'Content-Type':'application/json','Content-Length':Buffer.byteLength(data)}:{}),...(token?{'Authorization':'Bearer '+token}:{})}},res=>{let text='';res.on('data',chunk=>text+=chunk);res.on('end',()=>resolve({status:res.statusCode,body:JSON.parse(text)}))});r.on('error',reject);r.end(data)})}
(async()=>{const browser=await chromium.launch({headless:true,...(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{})});try{
const page=await browser.newPage({viewport:{width:1200,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
stage='page';await page.goto(url);await page.waitForTimeout(1200);assert.equal(await page.locator('#qr svg').count(),0);
async function generateDecode(){await page.locator('#generate').click();await page.locator('#qr svg').waitFor();await page.locator('#qr').screenshot({path:path.join(work,'qr.png')});execFileSync(java,['-cp',work+path.delimiter+jar,'QrDecode',path.join(work,'qr.png'),path.join(work,'decoded.json')],{stdio:'pipe'});return JSON.parse(fs.readFileSync(path.join(work,'decoded.json'),'utf8'))}
stage='decode';const old=await generateDecode(),fresh=await generateDecode();
stage='refresh';assert.equal(old.confirmedSha256,fresh.confirmedSha256);assert.notEqual(old.secret,fresh.secret);
stage='parse';const {parsePairFile}=await import('../../mobile/src/pairFile.ts');parsePairFile(JSON.stringify(fresh));
stage='old request';assert.equal((await request(old,'/pair',{protocol_version:1,secret:old.secret})).status,401);
stage='pair';const paired=await request(fresh,'/pair',{protocol_version:1,secret:fresh.secret});assert.equal(paired.status,200);
assert.equal((await request(fresh,'/sample',null,paired.body.device_token)).status,200);
stage='hide';await page.waitForFunction(()=>document.querySelector('#qr').textContent.includes('已使用'));
assert.deepEqual(errors,[]);
// Expiry is checked separately without waiting three minutes.
stage='expiry';await generateDecode();await page.clock.install();await page.clock.fastForward(181000);await page.waitForTimeout(1200);assert.equal(await page.locator('#qr svg').count(),0);
console.log('PASS: actual browser SVG rendered and ZXing decoded, refresh invalidation, HTTPS pairing/download, consumed/expired QR hidden');
}finally{await browser.close()}})().catch(error=>{console.error('FAIL stage='+stage+' type='+error.name+' (sensitive details suppressed)');process.exitCode=1});
