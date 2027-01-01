const {chromium,webkit}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'../../webapp/static');
(async()=>{
 const b=await (process.env.WEBKIT ? webkit.launch({headless:true}) : chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']}));
 try{
 for(const width of [1366,390]){
 const page=await b.newPage({viewport:{width,height:844},hasTouch:width<500});const errors=[];page.on('pageerror',e=>{errors.push(e.message);console.error('Page error:',e.message)});let authenticated=false,created=null,movedLevel=null,failMove=false;
 const levelWatch={id:91,pair:'GBPUSD',kind:'price',scope:'level',status:'ACTIVE',level:1.106,expires_at:Math.floor(Date.now()/1000)+86400};
 let holdAlertHistory=false,releaseAlertHistory;let historyPending=0;
 const alertHistoryGate=new Promise(resolve=>{releaseAlertHistory=resolve;});
 const now=Math.floor(Date.now()/3600000)*3600;let lastPair='EURUSD',latestCount=0,quoteCount=0;
 const bars=Array.from({length:100},(_,i)=>({time:now-(100-i)*3600,end:now-(99-i)*3600,open:1.1+i*.0001,high:1.102+i*.0001,low:1.098+i*.0001,close:1.101+i*.0001}));
 const schema={groups:['Markets'],settings:[{name:'pairs',type:'pairs',default:'EURUSD',group:'Markets',choices:['EURUSD','GBPUSD','DVR75'],labels:{EURUSD:'EURUSD',GBPUSD:'GBPUSD',DVR75:'Deriv 75'},groups:{EURUSD:'Forex',GBPUSD:'Forex',DVR75:'Deriv'},help:'Markets'}]};
 await page.route('**/*',async route=>{
  const u=new URL(route.request().url());const send=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
  if(u.pathname==='/charts'){
   let html=fs.readFileSync(path.join(root,'index.html'),'utf8').replace('<body>','<body data-standalone="charts">').replace('<script src="https://telegram.org/js/telegram-web-app.js"></script>','').replace('</head>','<link rel="stylesheet" href="/static/standalone_charts.css"></head>').replace('</body>','<script src="/static/standalone_charts.js"></script></body>');return route.fulfill({contentType:'text/html',body:html});
  }
  if(u.pathname.startsWith('/static/')){const f=path.join(root,u.pathname.slice(8));return route.fulfill({contentType:f.endsWith('.css')?'text/css':f.endsWith('.png')?'image/png':'text/javascript',body:fs.readFileSync(f)});}
  if(u.pathname==='/api/auth/session')return send(authenticated?{user:{id:7},csrf:'csrf-test',auth_method:'browser'}:{detail:'Connect'},authenticated?200:401);
  if(u.pathname==='/api/auth/redeem'){authenticated=true;return send({ok:true});}
  if(u.pathname==='/api/settings/schema'){await new Promise(r=>setTimeout(r,1200));return process.env.FAIL_STARTUP ? send({detail:'Settings temporarily unavailable'},503) : send(schema);}
  if(u.pathname==='/api/settings')return send({pairs:'EURUSD,GBPUSD',display_tz:'Africa/Lagos'});
  if(u.pathname==='/api/charts/latest'){latestCount++;if(process.env.LIVE_LOADING&&latestCount===1)return send({available:false,status:'loading',retry_after:3,message:'Fetching recent candles.'});if(process.env.CANDLE_RETRY&&latestCount===1)return send({available:false,message:'Broker history is temporarily unavailable.'});lastPair=u.searchParams.get('pair');return send({available:true,pair:lastPair,timeframe:u.searchParams.get('timeframe'),clock:now,anchor:now,bars,cursor:'test',provider:'ctrader',feed:'IC Markets cTrader',mode:'price',available_until:now,finished:true,server_time:Math.floor(Date.now()/1000),candle_open:now,candle_close:now+3600,market_open:true});}
  if(u.pathname==='/api/charts/quote'){quoteCount++;return send({available:true,fresh:true,pair:u.searchParams.get('pair'),price:1.112+quoteCount*.0001,timestamp:Math.floor(Date.now()/1000),refresh_after:5});}
  if(u.pathname==='/api/replay/open'){const body=route.request().postDataJSON();return send({available:true,pair:body.pair,timeframe:body.timeframe,clock:now-86400,anchor:now-86400,bars,cursor:'replay-test',provider:'ctrader',feed:'IC Markets cTrader',mode:'price',finished:false});}
  if(u.pathname==='/api/alerts/quote')return send({fresh:true,price:1.112,timestamp:now});
  if(u.pathname==='/api/replay/history')return send({available:true,bars:[],has_more:false,provider:'ctrader'});
  if(u.pathname==='/api/alerts/schema')return send({timeframes:['H1','H4'],price_conditions:[{value:'close_above',label:'Close above'}],confirmation_models:[{value:'breakout',label:'Breakout'},{value:'engulfing',label:'Engulfing'},{value:'fourth_man',label:'4th man'},{value:'cisd',label:'CISD · LSC close break'}],confirmation_timeframes:['H1','H4'],max_confirmation_models:4,conditions:[],lower_timeframes:{}});
  if(u.pathname==='/api/alerts'&&route.request().method()==='GET'){if(holdAlertHistory){historyPending++;await alertHistoryGate;historyPending--;}return send({items:u.searchParams.get('pair')===levelWatch.pair?[levelWatch]:[],next_before:null,has_more:false});}
  if(u.pathname==='/api/alerts/91'&&route.request().method()==='PATCH'){assert.equal(route.request().headers()['x-csrf-token'],'csrf-test');if(failMove)return send({detail:'Test storage failure'},503);movedLevel=route.request().postDataJSON().level;levelWatch.level=movedLevel;return send(levelWatch);}
  if(u.pathname==='/api/alerts'&&route.request().method()==='POST'){assert.equal(route.request().headers()['x-csrf-token'],'csrf-test');created=route.request().postDataJSON();return send({id:1});}
  if(u.pathname.startsWith('/api/'))return send([]);
  return route.fulfill({status:404,body:''});
 });
 await page.goto('https://slk.test/charts');
 assert.equal(await page.locator('.charts-header').isVisible(),false);assert.equal(await page.locator('.charts-mobile-toolbar').isVisible(),false);
 await page.locator('#browser-login-code').fill('test-code');await page.locator('#browser-login-form button').click();
 await page.locator('.charts-startup:not([hidden])').waitFor();
 assert(await page.getByRole('button',{name:'Retry loading',exact:true}).isVisible());
 if(process.env.FAIL_STARTUP){await page.waitForFunction(()=>document.querySelector('#login-feedback').textContent.includes('Settings temporarily unavailable'));assert(await page.locator('#login-panel').isVisible());assert(!await page.locator('.charts-startup').isVisible());assert.equal(errors.length,0);await page.close();continue;}
 await page.locator('body.charts-ready').waitFor();if(process.env.CANDLE_RETRY){await page.getByRole('heading',{name:'EURUSD candles unavailable',exact:true}).waitFor();assert((await page.locator('.charts-candle-state').innerText()).includes('Broker history is temporarily unavailable.'));await page.getByRole('button',{name:'Retry candles',exact:true}).click();}
 await page.locator('#replay-panel:not([hidden]) canvas').first().waitFor();
 await page.waitForFunction(()=>document.querySelector('#charts-status').textContent.includes('source bars through'));
 await page.waitForFunction(()=>document.querySelector('#charts-candle-clock').textContent.includes('closes'));
 await page.waitForFunction(()=>document.querySelector('#replay-bar').textContent.includes('sampled broker bid'));
 if(width<500){const firstSample=await page.locator('#replay-bar').innerText();await page.waitForFunction(previous=>document.querySelector('#replay-bar').textContent!==previous,firstSample,{timeout:10000});assert(quoteCount>=2,'Fresh quote samples should keep updating the active candle');}
 const firstClock=await page.locator('#charts-candle-clock').innerText();await page.waitForTimeout(1100);
 assert.notEqual(await page.locator('#charts-candle-clock').innerText(),firstClock,'Candle countdown should tick each second');
 let cdp=null;
 const safeInsets=async insets=>{
  if(!process.env.WEBKIT){
   cdp ||= await page.context().newCDPSession(page);
   try{await cdp.send('Emulation.setSafeAreaInsetsOverride',{insets});return;}catch(e){if(!/not found|wasn't found/.test(e.message))throw e;}
  }
  await page.evaluate(insets=>{for(const side of ['top','bottom','left','right'])document.body.style.setProperty('--charts-safe-'+side,(insets[side]||0)+'px');},insets);
 };
 if(width<500){
  await safeInsets({top:47,bottom:34,left:0,right:0});
  await page.waitForFunction(()=>document.querySelector('#replay-panel').getBoundingClientRect().top>=47);
  const bounds=await page.evaluate(()=>{const r=id=>document.querySelector(id).getBoundingClientRect().toJSON();return {tools:r('#workspace-favourites'),chart:r('#replay-chart-stage'),toolbar:r('.charts-mobile-toolbar'),status:r('.charts-statusbar')};});
  assert(bounds.tools.y>=47+7&&bounds.tools.y+bounds.tools.height<=bounds.chart.bottom,JSON.stringify(bounds));
  assert(bounds.chart.bottom<=bounds.status.y+1&&bounds.status.bottom<=bounds.toolbar.y+1,JSON.stringify(bounds));
  const controls=await page.locator('.charts-mobile-toolbar button').evaluateAll(nodes=>nodes.map(n=>n.getBoundingClientRect().bottom));
  assert(Math.max(...controls)<=844-34,JSON.stringify(controls));
 }
 assert.equal(await page.locator('#charts-market').innerText(),'EURUSD');
 assert.equal(await page.locator('#replay-chart a[href*="tradingview.com"]').count(),0);
 assert(await page.locator('.charts-brand-mark').isVisible());
 await page.waitForFunction(()=>document.querySelector('.charts-brand-mark img').naturalWidth>0);
 await page.locator('.charts-brand-mark').click();
 assert(await page.getByRole('dialog',{name:'About Solivag Charts',exact:true}).getByRole('link',{name:'TradingView',exact:true}).isVisible());
 await page.getByRole('button',{name:'Close about',exact:true}).click();
 const beforeCache=latestCount;await page.evaluate(()=>window.SLKCharts.latest('EURUSD','H1'));await page.evaluate(()=>window.SLKCharts.latest('EURUSD','H1'));assert.equal(latestCount,beforeCache,'Recent chart revisits must not fetch candles again');
 // Use actual chart pointer coordinates. The menu's displayed price, rather
 // than a synthetic event value, is the contract when moving onto its + button.
 const openPriceMenu=async()=>{
  const area=await page.locator('#replay-chart-stage').boundingBox();
  await page.mouse.move(area.x+Math.min(150,area.width/3),area.y+Math.min(300,area.height/2));
  const plus=page.getByRole('button',{name:'Actions at selected price',exact:true});
  await plus.waitFor({state:'visible'});
  assert(await page.evaluate(()=>{const b=document.querySelector('.charts-price-plus').getBoundingClientRect(),s=document.querySelector('#replay-chart-stage').getBoundingClientRect();return b.right<=s.right-window.SLKCharts.priceAxisWidth()-7;}));
  await plus.click();
  await page.getByRole('dialog',{name:'Price actions',exact:true}).waitFor({state:'visible'});
 };
 const plus=page.getByRole('button',{name:'Actions at selected price',exact:true});
 const focusPrice=async()=>{
  const area=await page.locator('#replay-chart-stage').boundingBox();
  await page.mouse.move(area.x+180,area.y+220);await page.mouse.move(area.x+140,area.y+260);
  await plus.waitFor({state:'visible'});return area;
 };
 await focusPrice();
 const outside=await page.locator(width<500?'.charts-mobile-toolbar':'.charts-header').boundingBox();
 await page.mouse.move(outside.x+20,outside.y+20);await plus.waitFor({state:'hidden'});
 await focusPrice();await page.keyboard.press('Escape');await plus.waitFor({state:'hidden'});
 await focusPrice();await page.evaluate(()=>window.dispatchEvent(new Event('blur')));await plus.waitFor({state:'hidden'});
 await focusPrice();await page.evaluate(()=>{const s=document.querySelector('#chart-tool');s.value='ray';s.dispatchEvent(new Event('change'));});await plus.waitFor({state:'hidden'});await page.evaluate(()=>{const s=document.querySelector('#chart-tool');s.value='cursor';s.dispatchEvent(new Event('change'));});
 if(width<500&&!process.env.WEBKIT){
  const area=await page.locator('#replay-chart-stage').boundingBox();
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:area.x+130,y:area.y+260}]});
  await page.waitForTimeout(400);
  await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  await plus.waitFor({state:'visible'});
  await page.touchscreen.tap(area.x+150,area.y+280);await plus.waitFor({state:'hidden'});
 }
 await openPriceMenu();
 const addAtPrice=page.getByRole('button',{name:/^Add alert on EURUSD at /});
 const alertLabel=await addAtPrice.innerText();
 const alertPrice=alertLabel.match(/ at ([0-9]+(?:\.[0-9]+)?)$/)?.[1];
 assert(alertPrice&&Number(alertPrice)>0,alertLabel);
 // Deliberately leave previous-alert history unresolved: creating a new alert
 // must expose a usable form and prefill the selected level without waiting.
 holdAlertHistory=true;
 try{
  await addAtPrice.click();
  await page.locator('#watch-level').waitFor({state:'visible',timeout:1500});
  await page.waitForFunction(expected=>document.querySelector('#watch-level').value===expected,alertPrice,{timeout:1500});
  assert.equal(await page.locator('#watch-pair').inputValue(),'EURUSD');
  await page.locator('#watch-note').fill('New chart alert while history is delayed');
  assert.equal(await page.locator('#watch-note').inputValue(),'New chart alert while history is delayed');
 }finally{holdAlertHistory=false;releaseAlertHistory();}
 await page.getByRole('button',{name:'Close workspace panel'}).click();
 await openPriceMenu();
 const addCisd=page.getByRole('button',{name:/^Add CISD at EURUSD · /});
 const cisdLabel=await addCisd.innerText(),cisdPrice=cisdLabel.match(/ · ([0-9]+(?:\.[0-9]+)?)$/)?.[1];
 assert(cisdPrice&&Number(cisdPrice)>0,cisdLabel);await addCisd.click();
 await page.locator('#watch-level').waitFor({state:'visible'});
 assert.equal(await page.locator('#watch-kind').inputValue(),'confirmation');
 assert.deepEqual(await page.locator('#watch-models input:checked').evaluateAll(nodes=>nodes.map(n=>n.value)),['cisd']);
 assert.equal(await page.locator('#watch-scope').inputValue(),'level');
 assert.equal(await page.locator('#watch-scope').isDisabled(),true);
 assert.equal(await page.locator('#watch-level').inputValue(),cisdPrice);
 assert.equal(await page.locator('#watch-timeframes input:checked').first().inputValue(),'H1');
 assert(await page.locator('#watch-cisd-timeframe-guide').isVisible());
 for(const input of await page.locator('#watch-models input').all())await input.setChecked(await input.getAttribute('value')!=='cisd');
 await page.locator('#watch-models').dispatchEvent('change');await page.locator('#watch-scope').selectOption('anywhere');await page.locator('#watch-kind').selectOption('price');
 await page.getByRole('button',{name:'Close workspace panel'}).click();
 await openPriceMenu();
 const drawAtPrice=page.getByRole('button',{name:/^Draw horizontal line at /});
 const lineLabel=await drawAtPrice.innerText();
 const linePrice=Number(lineLabel.match(/ at ([0-9]+(?:\.[0-9]+)?)$/)?.[1]);
 assert(Number.isFinite(linePrice)&&linePrice>0,lineLabel);
 await drawAtPrice.click();
 assert.equal(await page.locator('#drawing-select option').count(),2);
 const drawing=await page.evaluate(()=>window.SLKCharts.drawings().at(-1));
 assert.equal(drawing.kind,'line');assert.equal(Number(drawing.price.toFixed(5)),linePrice);
 await page.evaluate(()=>document.querySelector('#chart-undo').click());


 const stage=await page.locator('#replay-chart-stage').boundingBox();assert(stage.width>250&&stage.height>400,JSON.stringify(stage));
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 if(width<500){
 const strip=page.getByRole('navigation',{name:'Favourite timeframes',exact:true});assert(await strip.isVisible());await strip.getByRole('button',{name:'Switch to 2h',exact:true}).click();await page.waitForFunction(()=>document.querySelector('#chart-timeframe').value==='H2'&&!document.querySelector('#charts-latest').disabled);await page.getByRole('button',{name:'Choose chart timeframe',exact:true}).click();await page.getByRole('button',{name:'Favourite 5m',exact:true}).click();await page.getByRole('button',{name:'Close timeframes',exact:true}).click();await page.waitForFunction(()=>document.querySelector('.charts-favourite-timeframes [data-interval=M5]'));await strip.evaluate(el=>el.scrollLeft=el.scrollWidth);assert(await strip.evaluate(el=>el.scrollLeft>0));
 const rail=await page.locator('#workspace-favourites').boundingBox();assert(rail&&rail.width>rail.height&&rail.width<110);assert(!await page.locator('#workspace-favourites').evaluate(el=>el.classList.contains('vertical')));
 const grip=await page.getByRole('button',{name:'Drag favourite tools',exact:true}).boundingBox();await page.mouse.move(grip.x+10,grip.y+10);await page.mouse.down();await page.mouse.move(grip.x+25,grip.y+190,{steps:10});await page.mouse.up();const moved=await page.locator('#workspace-favourites').boundingBox();assert(moved.y>rail.y+100);assert(moved.width>moved.height);
 await page.getByRole('button',{name:'Line chart',exact:true}).click();assert.equal(await page.locator('#workspace-chart-style').inputValue(),'line');assert.equal(await page.getByRole('button',{name:'Line chart',exact:true}).getAttribute('aria-pressed'),'true');
 await page.getByRole('button',{name:'Candlestick chart',exact:true}).click();assert.equal(await page.locator('#workspace-chart-style').inputValue(),'candles');
 const toolbar=await page.locator('.charts-mobile-toolbar').evaluate(el=>({scroll:el.scrollWidth,width:el.clientWidth}));assert(toolbar.scroll<=toolbar.width);
 await page.setViewportSize({width:844,height:390});await safeInsets({top:0,bottom:21,left:47,right:47});
 await page.waitForFunction(()=>document.querySelector('#replay-chart-stage').getBoundingClientRect().left>=47);
 const landscape=await page.locator('#workspace-favourites').boundingBox(),landscapeChart=await page.locator('#replay-chart-stage').boundingBox();
 assert(landscape.x>=47&&landscape.x+landscape.width<=844-47,JSON.stringify(landscape));
 assert(landscape.y>=landscapeChart.y&&landscape.y+landscape.height<=landscapeChart.y+landscapeChart.height,JSON.stringify(landscape));
 assert(!await page.locator('#workspace-favourites').evaluate(el=>el.classList.contains('vertical')));
 await page.setViewportSize({width:390,height:844});await safeInsets({top:47,bottom:34,left:0,right:0});
 await page.waitForFunction(()=>document.querySelector('#replay-chart-stage').getBoundingClientRect().top>=47);
 const portrait=await page.locator('#workspace-favourites').boundingBox();assert(portrait.y>=47&&portrait.x+portrait.width<=390);
 const artifactDir=path.resolve(__dirname,'../../test-artifacts');fs.mkdirSync(artifactDir,{recursive:true});await page.screenshot({path:path.join(artifactDir,'installed-chart-safe-area.png')});
 }

 assert.equal(await page.locator('.charts-header').isVisible(),width>=500);assert.equal(await page.locator('.charts-mobile-toolbar').isVisible(),width<500);
 if(width<500){await page.getByRole('button',{name:'Choose chart timeframe',exact:true}).click();await page.locator('#workspace-tf-sheet').getByRole('button',{name:'4h',exact:true}).click();}else await page.locator('#workspace-timeframes [data-tf=H4]').click();
 await page.waitForFunction(()=>document.querySelector('#chart-timeframe').value==='H4'&&!document.querySelector('#charts-latest').disabled);
 for(const tf of ['D','W']){
  const older=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/replay/history');
  await page.locator('#chart-timeframe').evaluate((select,value)=>{select.value=value;select.dispatchEvent(new Event('change',{bubbles:true}));},tf);
  await page.waitForFunction(value=>document.querySelector('#chart-timeframe').value===value&&!document.querySelector('#charts-latest').disabled,tf);
  await older;
  assert.equal(await page.locator('.charts-candle-state').isVisible(),false,`${tf} chart should open from recent broker candles`);
 }
 await page.locator('#chart-timeframe').evaluate(select=>{select.value='H4';select.dispatchEvent(new Event('change',{bubbles:true}));});
 await page.waitForFunction(()=>document.querySelector('#chart-timeframe').value==='H4'&&!document.querySelector('#charts-latest').disabled);
 for(const expected of ['dark','light']){if(width<500){await page.getByRole('button',{name:'More chart options',exact:true}).click();await page.getByRole('button',{name:'Light / dark theme',exact:true}).click();}else await page.getByRole('button',{name:'Toggle light or dark chart theme',exact:true}).click();assert.equal(await page.locator('body').getAttribute('data-charts-theme'),expected);}
 if(width<500){await page.getByRole('button',{name:'Watchlist and alerts',exact:true}).click();assert(await page.locator('.charts-watchlist').isVisible());await page.getByRole('button',{name:'Close watchlist',exact:true}).click();assert(!await page.locator('.charts-watchlist').isVisible());}
 await page.locator(width<500?'#charts-mobile-market':'#charts-market').click();await page.getByLabel('Search all IC Markets instruments').fill('gbp');await page.locator('.charts-market-results').getByRole('button',{name:'GBPUSD',exact:true}).click();
 await page.waitForFunction(()=>document.querySelector('#charts-market').textContent==='GBPUSD'&&!document.querySelector('#charts-latest').disabled);assert.equal(lastPair,'GBPUSD');
 const levelHandle=page.locator('button[data-alert-id="91"]');await levelHandle.hover();let lb=await levelHandle.boundingBox();
 assert.equal((await levelHandle.innerText()).trim(),'♧','Alert price belongs in the accessible label, outside the candle workspace');
 assert(lb.width<=26,'Alert handle should be a compact edge icon');
 await page.mouse.move(lb.x+10,lb.y+10);await page.mouse.down();await page.mouse.move(lb.x+10,lb.y+55,{steps:10});await page.mouse.up();await page.waitForFunction(()=>document.querySelector('.chart-alert-feedback').textContent.startsWith('Alert moved to'));
 assert(movedLevel&&movedLevel!==1.106);const savedLevel=movedLevel;
 failMove=true;await levelHandle.hover();lb=await levelHandle.boundingBox();await page.mouse.move(lb.x+10,lb.y+10);await page.mouse.down();await page.mouse.move(lb.x+10,lb.y+50,{steps:10});await page.mouse.up();await page.waitForFunction(()=>document.querySelector('.chart-alert-feedback').textContent.startsWith('Alert was not moved.'));assert.equal(levelWatch.level,savedLevel);failMove=false;
 await page.evaluate(()=>document.querySelector('.chart-alert-feedback').hidden=true);

 if(width<500)await page.getByRole('button',{name:'More chart options',exact:true}).click();
 await page.getByRole('button',{name:width<500?'Indicators':'ƒx Indicators',exact:true}).click();await page.getByLabel('Chart indicators').getByText('SMA 20').click();await page.getByRole('button',{name:'Done',exact:true}).click();
 if(width<500)await page.getByRole('button',{name:'More chart options',exact:true}).click();
 await page.getByRole('button',{name:'Create price or confirmation alert',exact:true}).click();await page.locator('#watch-kind').selectOption('confirmation');await page.locator('#watch-pair').selectOption('GBPUSD');await page.locator('#watch-form button[type=submit]').click();
 await page.waitForFunction(()=>document.querySelector('#watch-feedback').textContent.includes('saved'));
 assert.equal(created.pair,'GBPUSD');assert(created.models.includes('fourth_man'));
 assert(!await page.locator('#watch-pair option[value=DVR75]').count());
 await page.getByRole('button',{name:'Close workspace panel'}).click();
 if(width<500){await page.locator('.charts-mobile-toolbar').getByRole('button',{name:'Drawing tools',exact:true}).click();await page.locator('#workspace-tool-list [data-tool=ray]').click();}else {await page.getByRole('button',{name:'Show drawing shortcuts',exact:true}).click();await page.locator('#workspace-favourites [data-tool=ray]').click();}await page.locator('#replay-chart-stage').click({position:{x:150,y:400}});assert.equal(await page.locator('#drawing-select option').count(),2);
 const firstRay=await page.evaluate(()=>window.SLKCharts.drawings()[0]);const drawingStage=await page.locator('#replay-chart-stage').boundingBox();const cursor=await page.evaluate(d=>{const t=window.SLKCharts.chartCoordinates();return {x:t.x(d.time),y:t.y(d.price)}},firstRay);
 await page.mouse.move(drawingStage.x+cursor.x+35,drawingStage.y+cursor.y);await page.mouse.down();await page.mouse.move(drawingStage.x+cursor.x+70,drawingStage.y+cursor.y+30,{steps:8});await page.mouse.up();
 const movedRay=await page.evaluate(()=>window.SLKCharts.drawings()[0]);assert(movedRay.time!==firstRay.time&&movedRay.price!==firstRay.price,'Ray must move in time and price');
 if(width<500)await page.getByRole('button',{name:'More chart options',exact:true}).click();
 await page.getByRole('button',{name:'Save layout',exact:true}).click();
 await page.reload();await page.waitForFunction(()=>document.querySelector('#drawing-select').options.length===2);
 assert.equal(await page.locator('#charts-market').innerText(),'GBPUSD');
 assert.equal(errors.length,0,errors.join('\n'));
 await page.screenshot({path:'/tmp/solivag-charts-'+width+'.png'});
 if(width<500){await page.getByRole('button',{name:'More chart options',exact:true}).click();await page.getByRole('button',{name:'Bar replay',exact:true}).click();}else await page.getByRole('button',{name:'Open bar replay',exact:true}).click();
 await page.locator('#replay-form').waitFor({state:'visible'});await page.locator('#replay-form button[type=submit]').click();await page.locator('.replay-playback').waitFor({state:'visible'});assert.equal(await page.locator('body').getAttribute('data-chart-mode'),'replay');assert.equal(await page.locator('#replay-form').isVisible(),false);
 const playback=await page.locator('.replay-playback').boundingBox();assert(playback.height>20);assert(playback.y+playback.height<=844-(width<500?53:26),JSON.stringify(playback));
 assert.equal(errors.length,0,errors.join('\n'));await page.close();
 }
 console.log('Standalone desktop/mobile login, IC market selection, chart sizing, indicators, confirmation alerts and layout passed');
 }finally{await b.close();}
})().catch(e=>{console.error(e);process.exit(1)});
