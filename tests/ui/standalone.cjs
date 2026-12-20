const {chromium,webkit}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'../../webapp/static');
(async()=>{
 const b=await (process.env.WEBKIT ? webkit.launch({headless:true}) : chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']}));
 try{
 for(const width of [1366,390]){
 const page=await b.newPage({viewport:{width,height:844},hasTouch:width<500});const errors=[];page.on('pageerror',e=>{errors.push(e.message);console.error('Page error:',e.message)});let authenticated=false,created=null;
 const now=Math.floor(Date.now()/3600000)*3600;let lastPair='EURUSD',latestCount=0;
 const bars=Array.from({length:100},(_,i)=>({time:now-(100-i)*3600,end:now-(99-i)*3600,open:1.1+i*.0001,high:1.102+i*.0001,low:1.098+i*.0001,close:1.101+i*.0001}));
 const schema={groups:['Markets'],settings:[{name:'pairs',type:'pairs',default:'EURUSD',group:'Markets',choices:['EURUSD','GBPUSD','DVR75'],labels:{EURUSD:'EURUSD',GBPUSD:'GBPUSD',DVR75:'Deriv 75'},groups:{EURUSD:'Forex',GBPUSD:'Forex',DVR75:'Deriv'},help:'Markets'}]};
 await page.route('**/*',async route=>{
  const u=new URL(route.request().url());const send=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
  if(u.pathname==='/charts'){
   let html=fs.readFileSync(path.join(root,'index.html'),'utf8').replace('<body>','<body data-standalone="charts">').replace('<script src="https://telegram.org/js/telegram-web-app.js"></script>','').replace('</head>','<link rel="stylesheet" href="/static/standalone_charts.css"></head>').replace('</body>','<script src="/static/standalone_charts.js"></script></body>');return route.fulfill({contentType:'text/html',body:html});
  }
  if(u.pathname.startsWith('/static/')){const f=path.join(root,u.pathname.slice(8));return route.fulfill({contentType:f.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(f)});}
  if(u.pathname==='/api/auth/session')return send(authenticated?{user:{id:7},csrf:'csrf-test',auth_method:'browser'}:{detail:'Connect'},authenticated?200:401);
  if(u.pathname==='/api/auth/redeem'){authenticated=true;return send({ok:true});}
  if(u.pathname==='/api/settings/schema'){await new Promise(r=>setTimeout(r,1200));return process.env.FAIL_STARTUP ? send({detail:'Settings temporarily unavailable'},503) : send(schema);}
  if(u.pathname==='/api/settings')return send({pairs:'EURUSD,GBPUSD',display_tz:'Africa/Lagos'});
  if(u.pathname==='/api/charts/latest'){latestCount++;if(process.env.LIVE_LOADING&&latestCount===1)return send({available:false,status:'loading',retry_after:3,message:'Fetching recent candles.'});if(process.env.CANDLE_RETRY&&latestCount===1)return send({available:false,message:'Broker history is temporarily unavailable.'});lastPair=u.searchParams.get('pair');return send({available:true,pair:lastPair,timeframe:u.searchParams.get('timeframe'),clock:now,anchor:now,bars,cursor:'test',provider:'ctrader',feed:'IC Markets cTrader',mode:'price',available_until:now,finished:true});}
  if(u.pathname==='/api/replay/open'){const body=route.request().postDataJSON();return send({available:true,pair:body.pair,timeframe:body.timeframe,clock:now-86400,anchor:now-86400,bars,cursor:'replay-test',provider:'ctrader',feed:'IC Markets cTrader',mode:'price',finished:false});}
  if(u.pathname==='/api/alerts/quote')return send({fresh:true,price:1.112,timestamp:now});
  if(u.pathname==='/api/replay/history')return send({available:true,bars:[],has_more:false,provider:'ctrader'});
  if(u.pathname==='/api/alerts/schema')return send({timeframes:['H1','H4'],price_conditions:[{value:'close_above',label:'Close above'}],confirmation_models:[{value:'breakout',label:'Breakout'},{value:'engulfing',label:'Engulfing'},{value:'fourth_man',label:'4th man'}],confirmation_timeframes:['H1','H4'],conditions:[],lower_timeframes:{}});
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
 assert.equal(await page.locator('#charts-market').innerText(),'EURUSD');
 const beforeCache=latestCount;await page.evaluate(()=>window.SLKCharts.latest('EURUSD','H1'));await page.evaluate(()=>window.SLKCharts.latest('EURUSD','H1'));assert.equal(latestCount,beforeCache,'Recent chart revisits must not fetch candles again');
 await page.evaluate(()=>document.dispatchEvent(new CustomEvent('chart-price-point',{detail:{price:1.10567,y:180}})));
 {const point=await page.getByRole('button',{name:'Actions at selected price',exact:true}).boundingBox();await page.mouse.move(point.x+point.width/2,point.y+point.height/2);await page.evaluate(()=>document.dispatchEvent(new CustomEvent('chart-price-point',{detail:{price:1.10567,y:180}})));}
 assert(await page.evaluate(()=>{const b=document.querySelector('.charts-price-plus').getBoundingClientRect(),s=document.querySelector('#replay-chart-stage').getBoundingClientRect();return b.right<=s.right-window.SLKCharts.priceAxisWidth()-7;}));
 await page.getByRole('button',{name:'Actions at selected price',exact:true}).click();
 await page.getByRole('button',{name:'Add alert on EURUSD at 1.10567',exact:true}).click();
 await page.waitForFunction(()=>document.querySelector('#watch-level').value==='1.10567');assert.equal(await page.locator('#watch-pair').inputValue(),'EURUSD');
 await page.getByRole('button',{name:'Close workspace panel'}).click();
 await page.evaluate(()=>document.dispatchEvent(new CustomEvent('chart-price-point',{detail:{price:1.10567,y:180}})));
 {const point=await page.getByRole('button',{name:'Actions at selected price',exact:true}).boundingBox();await page.mouse.move(point.x+point.width/2,point.y+point.height/2);await page.evaluate(()=>document.dispatchEvent(new CustomEvent('chart-price-point',{detail:{price:1.10567,y:180}})));}
 assert(await page.evaluate(()=>{const b=document.querySelector('.charts-price-plus').getBoundingClientRect(),s=document.querySelector('#replay-chart-stage').getBoundingClientRect();return b.right<=s.right-window.SLKCharts.priceAxisWidth()-7;}));
 await page.getByRole('button',{name:'Actions at selected price',exact:true}).click();
 await page.getByRole('button',{name:'Draw horizontal line at 1.10567',exact:true}).click();
 assert.equal(await page.locator('#drawing-select option').count(),2);
 await page.evaluate(()=>document.querySelector('#chart-undo').click());


 const stage=await page.locator('#replay-chart-stage').boundingBox();assert(stage.width>250&&stage.height>400,JSON.stringify(stage));
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 if(width<500){
 const strip=page.getByRole('navigation',{name:'Favourite timeframes',exact:true});assert(await strip.isVisible());await strip.getByRole('button',{name:'Switch to 2h',exact:true}).click();await page.waitForFunction(()=>document.querySelector('#chart-timeframe').value==='H2'&&!document.querySelector('#charts-latest').disabled);await page.getByRole('button',{name:'Choose chart timeframe',exact:true}).click();await page.getByRole('button',{name:'Favourite 5m',exact:true}).click();await page.getByRole('button',{name:'Close timeframes',exact:true}).click();await page.waitForFunction(()=>document.querySelector('.charts-favourite-timeframes [data-interval=M5]'));await strip.evaluate(el=>el.scrollLeft=el.scrollWidth);assert(await strip.evaluate(el=>el.scrollLeft>0));
 const rail=await page.locator('#workspace-favourites').boundingBox();assert(rail&&rail.width>rail.height);assert(!await page.locator('#workspace-favourites').evaluate(el=>el.classList.contains('vertical')));
 const grip=await page.getByRole('button',{name:'Drag favourite tools',exact:true}).boundingBox();await page.mouse.move(grip.x+10,grip.y+10);await page.mouse.down();await page.mouse.move(grip.x+25,grip.y+190,{steps:10});await page.mouse.up();const moved=await page.locator('#workspace-favourites').boundingBox();assert(moved.y>rail.y+100);assert(moved.width>moved.height);
 await page.getByRole('button',{name:'Line chart',exact:true}).click();assert.equal(await page.locator('#workspace-chart-style').inputValue(),'line');assert.equal(await page.getByRole('button',{name:'Line chart',exact:true}).getAttribute('aria-pressed'),'true');
 await page.getByRole('button',{name:'Candlestick chart',exact:true}).click();assert.equal(await page.locator('#workspace-chart-style').inputValue(),'candles');
 const toolbar=await page.locator('.charts-mobile-toolbar').evaluate(el=>({scroll:el.scrollWidth,width:el.clientWidth}));assert(toolbar.scroll<=toolbar.width);
 }

 assert.equal(await page.locator('.charts-header').isVisible(),width>=500);assert.equal(await page.locator('.charts-mobile-toolbar').isVisible(),width<500);
 if(width<500){await page.getByRole('button',{name:'Choose chart timeframe',exact:true}).click();await page.locator('#workspace-tf-sheet').getByRole('button',{name:'4h',exact:true}).click();}else await page.locator('#workspace-timeframes [data-tf=H4]').click();
 await page.waitForFunction(()=>document.querySelector('#chart-timeframe').value==='H4'&&!document.querySelector('#charts-latest').disabled);
 for(const expected of ['dark','light']){if(width<500){await page.getByRole('button',{name:'More chart options',exact:true}).click();await page.getByRole('button',{name:'Light / dark theme',exact:true}).click();}else await page.getByRole('button',{name:'Toggle light or dark chart theme',exact:true}).click();assert.equal(await page.locator('body').getAttribute('data-charts-theme'),expected);}
 if(width<500){await page.getByRole('button',{name:'Watchlist and alerts',exact:true}).click();assert(await page.locator('.charts-watchlist').isVisible());await page.getByRole('button',{name:'Close watchlist',exact:true}).click();assert(!await page.locator('.charts-watchlist').isVisible());}
 await page.locator(width<500?'#charts-mobile-market':'#charts-market').click();await page.getByLabel('Search all IC Markets instruments').fill('gbp');await page.locator('.charts-market-results').getByRole('button',{name:'GBPUSD',exact:true}).click();
 await page.waitForFunction(()=>document.querySelector('#charts-market').textContent==='GBPUSD'&&!document.querySelector('#charts-latest').disabled);assert.equal(lastPair,'GBPUSD');
 if(width<500)await page.getByRole('button',{name:'More chart options',exact:true}).click();
 await page.getByRole('button',{name:width<500?'Indicators':'ƒx Indicators',exact:true}).click();await page.getByLabel('Chart indicators').getByText('SMA 20').click();await page.getByRole('button',{name:'Done',exact:true}).click();
 if(width<500)await page.getByRole('button',{name:'More chart options',exact:true}).click();
 await page.getByRole('button',{name:'Create price or confirmation alert',exact:true}).click();await page.locator('#watch-kind').selectOption('confirmation');await page.locator('#watch-pair').selectOption('GBPUSD');await page.locator('#watch-form button[type=submit]').click();
 await page.waitForFunction(()=>document.querySelector('#watch-feedback').textContent.includes('saved'));
 assert.equal(created.pair,'GBPUSD');assert(created.models.includes('fourth_man'));
 assert(!await page.locator('#watch-pair option[value=DVR75]').count());
 await page.getByRole('button',{name:'Close workspace panel'}).click();
 if(width<500){await page.locator('.charts-mobile-toolbar').getByRole('button',{name:'Drawing tools',exact:true}).click();await page.locator('#workspace-tool-list [data-tool=ray]').click();}else await page.locator('#workspace-favourites [data-tool=ray]').click();await page.locator('#replay-chart-stage').click({position:{x:150,y:400}});assert.equal(await page.locator('#drawing-select option').count(),2);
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
