// Requires Playwright and a static server: python -m http.server 3000 --directory webapp
// Uses synthetic replay bars; does not call production APIs.
const {chromium}=require('playwright'),fs=require('fs'),assert=require('assert'),path=require('path');
const root=path.resolve(__dirname,'..');
(async()=>{const b=await chromium.launch({executablePath:'/usr/bin/chromium',headless:true,args:['--no-sandbox']});const p=await b.newPage({viewport:{width:390,height:844},hasTouch:true,isMobile:true});const errors=[];p.on('pageerror',e=>errors.push(e.message));
await p.route('**/static/app.js?*',r=>r.fulfill({contentType:'application/javascript',body:fs.readFileSync(root+'/webapp/static/app.js','utf8').replace('  bootstrap();','  window.replayTest = {renderReplay,chartFull};')}));
await p.route('**/static/bishop_review.js*',r=>r.fulfill({body:''}));await p.route('**/static/demo_review.js*',r=>r.fulfill({body:''}));
await p.goto('http://127.0.0.1:3000/static/index.html');
await p.evaluate(()=>{document.querySelectorAll('main section').forEach(e=>e.hidden=e.id!=='replay');let bars=Array.from({length:100},(_,i)=>{const v=1.1+i*.00015+Math.sin(i*.5)*.001;return {time:1793404800+i*3600,open:v,close:v+.0002,high:v+.0006,low:v-.0004};});window.replayTest.renderReplay({available:true,mode:'price',pair:'EURUSD',timeframe:'H1',clock:1793404800+100*3600,anchor:1793404800+100*3600,bars,markers:[],cursor:'fixture'});window.replayTest.chartFull(true);});
await p.waitForTimeout(500);await p.screenshot({path:'/tmp/slk-replay-mobile.png'});
await p.locator('#chart-tools-panel summary').first().click();await p.getByRole('button',{name:'Add Vertical line to favourites',exact:true}).click();assert(await p.locator('#workspace-favourites').getByRole('button',{name:'Vertical line',exact:true}).count());await p.screenshot({path:'/tmp/slk-replay-tools-mobile.png'});
await p.locator('#workspace-tool-list').getByRole('button',{name:'Vertical line',exact:true}).click();assert.equal(await p.locator('#chart-tool').inputValue(),'vertical');assert.equal(await p.locator('#chart-tools-panel').getAttribute('open'),null);
const stage=await p.locator('#replay-chart-stage').boundingBox();await p.touchscreen.tap(stage.x+100,stage.y+70);await p.waitForTimeout(100);assert.equal(await p.locator('#drawing-select option').count(),2);assert.equal(await p.locator('#chart-tool').inputValue(),'cursor');
await p.locator('#workspace-favourites').getByRole('button',{name:'Trend line',exact:true}).click();await p.touchscreen.tap(stage.x+70,stage.y+80);await p.touchscreen.tap(stage.x+150,stage.y+120);assert.equal(await p.locator('#drawing-select option').count(),3);
await p.locator('#chart-tools-panel summary').first().click();await p.locator('#workspace-tool-search').fill('Fibonacci');assert.equal(await p.locator('.workspace-tool-row:visible').count(),1);await p.locator('#workspace-tools-close').click();
assert(await p.evaluate(()=>JSON.parse(localStorage.getItem('slk.replay.favourites.v1')).includes('vertical')));
await p.setViewportSize({width:1440,height:950});await p.waitForTimeout(300);await p.screenshot({path:'/tmp/slk-replay-desktop.png'});
for(const size of [{width:320,height:740},{width:844,height:390}]){await p.setViewportSize(size);await p.waitForTimeout(150);const box=await p.locator('#replay-chart-stage').boundingBox();assert(box.height>=120,'chart remains usable');const play=await p.locator('#replay-play').boundingBox();assert(play.y+play.height<=size.height,'playback stays on screen');}
await p.reload();assert.equal(await p.locator('#workspace-favourites [data-tool=vertical]').count(),1,'favourites survive reload');
assert.deepEqual(errors,[]);console.log('PASS mobile touch drawing, two-point tool, favourites, search, select reset, desktop layout; no JS errors');await b.close();})();
