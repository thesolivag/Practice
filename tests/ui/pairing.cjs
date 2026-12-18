const {chromium}=require('playwright'),assert=require('assert'),fs=require('fs'),path=require('path');
const root=path.resolve(__dirname,'../../webapp/static');
(async()=>{const b=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});try{
 const p=await b.newPage({viewport:{width:390,height:844},hasTouch:true});const errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.addInitScript(()=>{
  window.Telegram={WebApp:{initData:'test',ready(){},expand(){},openLink(url){window.openedLink=url;}}};
  Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{if(window.failClipboard)throw Error('Denied');window.copiedText=text;}}});
 });
 const code='ABCD-EFGH-IJKL-MNOP-QRST-UVWX-Y2';
 await p.route('**/*',route=>{const u=new URL(route.request().url());const json=data=>route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
  if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:fs.readFileSync(path.join(root,'index.html'))});
  if(u.hostname==='telegram.org')return route.fulfill({contentType:'text/javascript',body:''});
  if(u.pathname.startsWith('/static/')){const f=path.join(root,u.pathname.slice(8));return route.fulfill({contentType:f.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(f)});}
  if(u.pathname==='/api/auth/session')return json({user:{id:17},auth_method:'telegram'});
  if(u.pathname==='/api/settings/schema')return json({groups:[],settings:[{name:'pairs',type:'pairs',choices:['EURUSD'],group:'Markets'}]});
  if(u.pathname==='/api/settings')return json({pairs:'EURUSD',display_tz:'Africa/Lagos'});
  if(u.pathname==='/api/auth/pair-code')return json({code,expires_at:Math.floor(Date.now()/1000)+300});
  return json([]);
 });
 await p.goto('https://slk.test/');await p.locator('#tabs [data-tab=devices]').click();await p.locator('#create-pairing').click();
 await p.locator('#copy-pairing').waitFor();assert.equal(await p.locator('#pairing-code').inputValue(),code);
 await p.locator('#copy-pairing').click();await p.waitForFunction(()=>window.copiedText);assert.equal(await p.evaluate(()=>window.copiedText),code);
 await p.locator('#open-paired-charts').click();assert.equal(await p.evaluate(()=>window.openedLink),'https://slk.test/charts');
 await p.evaluate(()=>{window.failClipboard=true;document.execCommand=()=>false;});await p.locator('#copy-pairing').click();
 await p.waitForFunction(()=>document.querySelector('#pairing-copy-feedback').textContent.includes('Code selected'));
 assert.equal(await p.locator('#pairing-code').evaluate(el=>el.selectionEnd-el.selectionStart),code.length);
 await p.locator('#pairing-kind').selectOption('extension');assert.equal(await p.locator('#pairing-code').isVisible(),false);
 await p.locator('#create-pairing').click();await p.locator('#copy-pairing').waitFor();assert.equal(await p.locator('#open-paired-charts').isVisible(),false);
 assert.deepEqual(errors,[]);console.log('Mobile pairing copy, denied-clipboard fallback, safe browser link and client changes passed');
 }finally{await b.close();}})().catch(e=>{console.error(e);process.exit(1)});
