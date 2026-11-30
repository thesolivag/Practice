const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert');
(async()=>{
const b=await chromium.launch({headless:true,executablePath:'/usr/bin/chromium',args:['--no-sandbox']});const p=await b.newPage({viewport:{width:390,height:844},hasTouch:true});
await p.route('http://review.test/**',r=>{const name=new URL(r.request().url()).pathname.slice(1);return r.fulfill({contentType:'application/javascript',body:fs.readFileSync(path.resolve(__dirname,'../../webapp/static',name),'utf8')});});
await p.setContent('<div id="replay-panel"><div id="stage" style="position:relative;width:380px;height:650px"><div id="host" style="height:650px"></div><canvas id="overlay" style="position:absolute;inset:0;pointer-events:none;width:380px;height:650px"></canvas></div></div><button id="daily">Daily</button><button id="weekly">Weekly</button>');
await p.addScriptTag({url:'http://review.test/vendor/lightweight-charts.standalone.production.js'});await p.addScriptTag({url:'http://review.test/replay_chart.js'});
await p.evaluate(()=>{const v=window.v=new ReplayViewport(document.querySelector('#host'),document.querySelector('#overlay'),{draw(){},inspect(){},format:t=>String(t),tick:t=>String(t)});const clock=1793016000;window.rows=(n,d)=>Array.from({length:n},(_,i)=>({time:clock-(n-i)*d,open:100+Math.sin(i/4)*.1,high:100.2+Math.sin(i/4)*.1,low:99.8+Math.sin(i/4)*.1,close:100+Math.cos(i/4)*.1}));v.set(rows(100,3600),'H1');document.querySelector('#daily').onclick=()=>v.set(rows(10,86400),'D');document.querySelector('#weekly').onclick=()=>v.set(rows(2,604800),'W');});
await p.waitForTimeout(200);const stage=await p.locator('#stage').boundingBox();
const read=()=>p.evaluate(()=>({autoScale:v.series.priceScale().options().autoScale,closeY:v.series.priceToCoordinate(v.bars.at(-1).close),height:v.transform().h,bars:v.bars.length,range:v.chart.timeScale().getVisibleLogicalRange()}));

for(let i=0;i<4;i++){await p.mouse.move(160,240);await p.mouse.down();await p.mouse.move(160,500,{steps:12});await p.mouse.up();}
const panned=await read();assert(panned.closeY>panned.height||panned.closeY<0,'Precondition: candles moved off-screen');await p.getByRole('button',{name:'Daily',exact:true}).click();await p.waitForTimeout(150);const daily=await read();assert(daily.autoScale&&daily.closeY>=0&&daily.closeY<=daily.height,'Daily candles must be visible after switching');
await p.getByRole('button',{name:'Weekly',exact:true}).click();await p.waitForTimeout(150);const weekly=await read();assert(weekly.autoScale&&weekly.closeY>=0&&weekly.closeY<=weekly.height,'Weekly candles must be visible after switching');
await p.evaluate(()=>v.fit());await p.waitForTimeout(150);console.log('Real browser drags: daily/weekly switches recover off-screen candles with sparse data.');
await b.close();
})().catch(e=>{console.error(e);process.exit(1)});
