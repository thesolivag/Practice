const assert=require('assert'),fs=require('fs'),path=require('path');
module.exports=async function(browser,live=false){
 const page=await browser.newPage();
 if(!live) await page.route('**/*',r=>r.fulfill({contentType:'text/html',body:'<button class="charts-symbol"><span class="charts-symbol-ticker">EURUSD</span></button><aside>GBPJPY</aside>'}));
 await page.goto('https://www.slkradar.com/charts',{waitUntil:'domcontentloaded',timeout:60000});
 await page.locator('.charts-symbol-ticker').waitFor();
 await page.evaluate(()=>{
  const attach=Element.prototype.attachShadow;Element.prototype.attachShadow=function(init){return attach.call(this,{...init,mode:'open'})};
  window.chrome={runtime:{sendMessage:async m=>{
   const data={status:{connected:true},schema:{settings:[{name:'pairs',choices:['EURUSD','GBPJPY','DVR75'],labels:{DVR75:'Deriv · Volatility 75 Index'}}]},alertsSchema:{timeframes:['H1'],price_conditions:[{value:'close_above',label:'Close above'}],confirmation_models:[{value:'fourth_man',label:'4th man'}],confirmation_timeframes:['H1'],conditions:[],lower_timeframes:{}},listAlerts:[],quote:{fresh:false}};
   if(m.action==='createAlert'){window.saved=m.body;return {ok:true,data:{id:1}};}
   return {ok:true,data:data[m.action]};
  }}};
 });
 await page.addScriptTag({path:path.resolve(__dirname,'../../extension/content.js')});
 const host=page.locator('#slk-chart-alerts-host');const pill=await host.locator('#pill').boundingBox();await page.mouse.move(pill.x+pill.width/2,pill.y+pill.height/2);await host.locator('#form').waitFor({state:'visible'});
 assert.equal(await host.locator('#pair').inputValue(),'EURUSD');
 await host.locator('#pair-search').fill('volatility 75');
 assert.deepEqual(await host.locator('#pair option').evaluateAll(xs=>xs.map(x=>x.value)),['','EURUSD','DVR75']);
 assert.equal(await host.locator('#pair').inputValue(),'EURUSD');
 await host.locator('#pair').selectOption('DVR75');
 await host.locator('#pair-search').fill('not-a-market');
 assert.equal(await host.locator('#pair').inputValue(),'DVR75');
 assert((await host.locator('#search-status').innerText()).startsWith('0 matching'));
 await host.locator('#pair-search').fill('');await host.locator('#follow').click();
 assert.equal(await host.locator('#pair').inputValue(),'EURUSD');
 if(!live){
  await page.locator('.charts-symbol-ticker').evaluate(el=>el.textContent='GBPJPY');
  await page.waitForFunction(()=>document.querySelector('#slk-chart-alerts-host').shadowRoot.querySelector('#pair').value==='GBPJPY');
  await host.locator('#kind').selectOption('confirmation');
  await host.locator('#save').click();await page.waitForFunction(()=>window.saved);
  assert.equal((await page.evaluate(()=>window.saved)).pair,'GBPJPY');
 }
 await page.close();
 // Exercise the actual Mini App fillMarkets function with a minimal browser fixture.
 const mini=await browser.newPage();await mini.setContent('<form><label class="col">Market<select id="watch-pair" required></select></label></form>');
 const app=fs.readFileSync(path.resolve(__dirname,'../../webapp/static/app.js'),'utf8');
 const start=app.indexOf('  function fillMarkets(select) {'),end=app.indexOf('  const selectedValues',start);
 await mini.addScriptTag({content:`const standalone=false;const schema={settings:[{name:'pairs',choices:['EURUSD','GBPJPY','DVR75'],labels:{DVR75:'Deriv · Volatility 75 Index'}}]},settings={pairs:'EURUSD'};${app.slice(start,end)};fillMarkets(document.querySelector('select'));`});
 await mini.locator('#watch-pair-search').fill('GBP');
 assert.deepEqual(await mini.locator('#watch-pair-results button').allTextContents(),['GBPJPY']);
 await mini.getByRole('option',{name:'GBPJPY',exact:true}).click();
 assert.equal(await mini.locator('select').inputValue(),'GBPJPY');
 assert.equal(await mini.locator('#watch-pair-search').inputValue(),'GBPJPY');
 assert(!await mini.locator('#watch-pair-results').isVisible());
 await mini.locator('#watch-pair-search').fill('nothing');
 assert.equal(await mini.locator('#watch-pair-results').innerText(),'No matching markets');
 assert.equal(await mini.locator('#watch-pair-search').evaluate(el=>el.checkValidity()),false);
 await mini.locator('#watch-pair-search').press('Escape');
 assert.equal(await mini.locator('#watch-pair-search').inputValue(),'GBPJPY');
 await mini.locator('#watch-pair-search').fill('EUR');await mini.locator('#watch-pair-search').press('ArrowDown');await mini.locator('#watch-pair-search').press('Enter');
 assert.equal(await mini.locator('select').inputValue(),'EURUSD');
 await mini.evaluate(()=>fillMarkets(document.querySelector('select')));assert.equal(await mini.locator('#watch-pair-search').count(),1);
 await mini.close();console.log('SLK Radar symbol following and alert/extension market search passed'+(live?' on public live chart (mock alert backend)':''));
};
