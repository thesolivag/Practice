const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
const {chromium}=require('playwright');
(async()=>{
 const dir=path.resolve(process.argv[2]||'/tmp/slk-safari');
 const manifest=JSON.parse(fs.readFileSync(path.join(dir,'manifest.json')));
 assert.deepEqual(manifest.background.scripts,['credentials.js','background.js']);
 assert(!manifest.permissions.includes('storage'));
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
 try {
 const page=await browser.newPage();
 await page.route('**/*',r=>r.fulfill({body:'<html></html>',contentType:'text/html'}));
 await page.goto('https://extension-test.invalid');
 const setup=async()=>{
  await page.evaluate(()=>{
   window.requests=[];
   window.chrome={runtime:{id:'safari-test',onMessage:{addListener:f=>window.handler=f}}};
   window.fetch=async(url,options)=>{
    window.requests.push({url,options});
    return {ok:true,status:200,json:async()=>url.endsWith('/redeem')?{token:'private-test-token',expires_at:Date.now()/1000+3600}:{}};
   };
   window.send=(message,sender={id:'safari-test'})=>new Promise(resolve=>window.handler(message,sender,resolve));
  });
  await page.addScriptTag({path:path.join(dir,'credentials.js')});
  await page.addScriptTag({path:path.join(dir,'background.js')});
 };
 await setup();
 assert.equal((await page.evaluate(()=>send({action:'status'}))).data.connected,false);
 assert.equal((await page.evaluate(()=>send({action:'pair',code:'test'},{id:'safari-test',tab:{id:1}}))).ok,false);
 assert.equal((await page.evaluate(()=>send({action:'pair',code:'test'}))).ok,true);
 assert.equal((await page.evaluate(()=>send({action:'status'}))).data.connected,true);
 assert(!JSON.stringify(await page.evaluate(()=>send({action:'status'}))).includes('private-test-token'));
 await page.reload();await setup(); // Simulate a discarded/restarted background page.
 assert.equal((await page.evaluate(()=>send({action:'status'}))).data.connected,true);
 await page.evaluate(()=>send({action:'schema'}));
 assert.equal(await page.evaluate(()=>requests.at(-1).options.headers.Authorization),'Bearer private-test-token');
 assert.equal((await page.evaluate(()=>send({action:'schema'},{id:'foreign'}))).ok,false);
 assert.equal((await page.evaluate(()=>send({action:'arbitrary',url:'https://attacker.test'}))).ok,false);
 assert.equal((await page.evaluate(()=>send({action:'logout'}))).ok,true);
 assert.equal((await page.evaluate(()=>send({action:'status'}))).data.connected,false);
 console.log('Safari adapter: private credential persistence, restart, sender validation, allowlist and logout passed');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
