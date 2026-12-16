/* Standalone IC Markets workspace. Shared drawing/replay/alert engine, independent page shell. */
(()=>{
 const $=id=>document.getElementById(id), bridge=window.SLKCharts;
 const node=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text)n.textContent=text;return n;};
 const button=(text,fn,label=text)=>{const b=node('button','',text);b.type='button';b.setAttribute('aria-label',label);b.onclick=fn;return b;};
 let uid=null,markets=[],labels={},pair='',serial=0,ready=false,drawPair='',saved=[],favourites=[],timer=null;
 const key=name=>`slk.charts.${uid}.${name}`;
 const read=(name,fallback)=>{try{return JSON.parse(localStorage.getItem(key(name)))??fallback;}catch{return fallback;}};
 const write=(name,value)=>{try{localStorage.setItem(key(name),JSON.stringify(value));}catch{status.textContent='Browser storage is full; this layout could not be saved.';}};
 const header=node('header','charts-header');
 const brand=node('a','charts-brand','S / SOLIVAG');brand.href='/charts';header.append(brand);
 const marketButton=button('Choose market',()=>picker.showModal(),'Search chart markets');marketButton.id='charts-market';
 const live=button('Latest',()=>openLatest(),'Return to latest IC Markets candles');live.id='charts-latest';
 const replay=button('◷ Replay',()=>{document.body.classList.toggle('charts-setup');$('replay-mode').value='price';$('replay-mode').dispatchEvent(new Event('change'));$('replay-pair').value=pair;},'Open bar replay');
 const alerts=button('＋ Alert',()=>openPanel('alerts'),'Create price or confirmation alert');
 const indicators=button('ƒx Indicators',()=>indicatorDialog.showModal());
 const save=button('Save layout',()=>{saveDrawings();write('layout',{pair,timeframe:$('chart-timeframe').value});status.textContent='Layout and drawings saved on this browser.';});
 const menu=button('☰',()=>document.body.classList.toggle('charts-watchlist-open'),'Toggle watchlist');
 header.append(marketButton,live,replay,indicators,alerts,save,menu);document.body.prepend(header);
 const aside=node('aside','charts-watchlist');aside.setAttribute('aria-label','Market watchlist');
 const heading=node('div','charts-watchlist-heading');heading.append(node('strong','','Watchlist'),button('＋',()=>picker.showModal(),'Add a watchlist market'));
 const search=node('input');search.type='search';search.placeholder='Search IC Markets';search.setAttribute('aria-label','Search watchlist');
 const list=node('div','charts-market-list');aside.append(heading,search,list);
 const sideNav=node('nav','charts-side-nav');for(const [label,id] of [['Alerts','alerts'],['Journal','journal'],['Settings','settings'],['Browsers','devices']])sideNav.append(button(label,()=>openPanel(id)));aside.append(sideNav);document.body.append(aside);
 const footer=node('footer','charts-statusbar');const status=node('span','','Connect your account to load IC Markets candles.');status.id='charts-status';status.setAttribute('role','status');const quote=node('span');quote.id='charts-quote';footer.append(status,quote);document.body.append(footer);
 const picker=node('dialog','charts-picker');picker.setAttribute('aria-label','Choose IC Markets instrument');
 const pickerHeader=node('div','charts-dialog-heading');pickerHeader.append(node('h2','','Markets'),button('×',()=>picker.close(),'Close market search'));
 const find=node('input');find.type='search';find.placeholder='Search symbol or name';find.setAttribute('aria-label','Search all IC Markets instruments');
 const results=node('div','charts-market-results');picker.append(pickerHeader,find,node('p','charts-muted','IC Markets · your configured broker feed'),results);document.body.append(picker);
 const indicatorDialog=node('dialog','charts-picker');indicatorDialog.setAttribute('aria-label','Chart indicators');
 indicatorDialog.append(node('h2','','Indicators'),node('p','','Indicators use the candles currently visible to the replay clock.'));
 for(const [id,label] of [['sma','SMA 20'],['ema','EMA 50']]){const row=node('label');const input=node('input');input.type='checkbox';input.onchange=()=>document.dispatchEvent(new CustomEvent('charts-indicator',{detail:{kind:id,enabled:input.checked}}));row.append(input,document.createTextNode(label));indicatorDialog.append(row);}
 indicatorDialog.append(button('Done',()=>indicatorDialog.close()));document.body.append(indicatorDialog);
 function saveDrawings(){if(uid!==null&&drawPair)write('drawings.'+drawPair,bridge.drawings());}
 function renderMarkets(){
  const q=search.value.trim().toLowerCase();list.replaceChildren();
  for(const p of favourites.filter(p=>markets.includes(p)&&`${p} ${labels[p]||''}`.toLowerCase().includes(q))){
   const row=node('div','charts-market-row');const select=button(p,()=>{selectPair(p);document.body.classList.remove('charts-watchlist-open');});select.title=labels[p]||p;select.setAttribute('aria-pressed',String(pair===p));
   const unpin=button('★',()=>{favourites=favourites.filter(x=>x!==p);write('favourites',favourites);renderMarkets();},'Remove '+p+' from watchlist');row.append(select,unpin);list.append(row);
  }
  if(!list.children.length)list.append(node('p','charts-muted','No matching favourites. Use + to add a market.'));
 }
 function renderPicker(){
  const q=find.value.trim().toLowerCase().replace(/[^a-z0-9]/g,'');results.replaceChildren();
  const matches=markets.filter(p=>`${p} ${labels[p]||''}`.toLowerCase().replace(/[^a-z0-9]/g,'').includes(q));
  for(const p of matches.slice(0,100)){
   const row=node('div','charts-market-row');const choose=button(labels[p]||p,()=>{if(!favourites.includes(p)){favourites.push(p);write('favourites',favourites);}picker.close();selectPair(p);});
   const star=button(favourites.includes(p)?'★':'☆',()=>{favourites=favourites.includes(p)?favourites.filter(x=>x!==p):[...favourites,p];write('favourites',favourites);renderPicker();renderMarkets();},'Favourite '+p);row.append(choose,star);results.append(row);
  }
  if(!matches.length)results.append(node('p','','No matching instruments.'));
  if(matches.length>100)results.append(node('p','','Type more letters to narrow the results.'));
 }
 search.oninput=renderMarkets;find.oninput=renderPicker;
 function restrictMarkets(){for(const id of ['watch-pair','replay-pair','journal-pair']){const select=$(id);for(const opt of [...select.options])if(!markets.includes(opt.value))opt.remove();}}
 async function openPanel(tab){
  saveDrawings();document.body.dataset.chartPanel=tab;document.body.classList.remove('charts-setup');
  await bridge.show(tab);$('replay').hidden=false;restrictMarkets();
  if(tab==='alerts'&&markets.includes(pair)){$('watch-pair').value=pair;$('watch-pair').dispatchEvent(new Event('change'));}
 }
 const close=button('× Close',async()=>{delete document.body.dataset.chartPanel;await bridge.show('replay');restrictMarkets();},'Close workspace panel');close.className='charts-panel-close';document.body.append(close);
 async function selectPair(value){if(!markets.includes(value))return;saveDrawings();pair=value;marketButton.textContent=pair;quote.textContent='';renderMarkets();$('replay-pair').value=pair;await openLatest();}
 async function openLatest(){
  if(!ready||!pair)return;
  const request=++serial,selected=pair,tf=$('chart-timeframe').value||'H1';
  saveDrawings();const drawings=read('drawings.'+selected,[]);bridge.latestMode=true;document.body.dataset.chartMode='latest';
  document.body.classList.remove('charts-setup');live.setAttribute('aria-pressed','true');status.textContent='Loading IC Markets · '+selected+'…';
  $('replay').hidden=false;$('replay-timeframe').value=tf;live.disabled=true;
  try{
   const data=await bridge.latest(selected,tf);
   if(request!==serial)return;
   if(data?.available){drawPair=selected;bridge.restoreDrawings(drawings);status.textContent=`IC Markets · ${tf} · source bars through ${new Date((data.available_until||data.clock)*1000).toLocaleString([], {timeZone:window.chartsZone})} · refresh 60s`;write('layout',{pair:selected,timeframe:tf});}
   else status.textContent=data?.message||'No candles available. Retry Latest.';
   bridge.api('/api/alerts/quote?pair='+encodeURIComponent(selected)).then(data=>{if(request!==serial||!bridge.latestMode)return;quote.textContent=data.fresh?`${selected} ${data.price} · quote ${new Date(data.timestamp*1000).toLocaleTimeString([], {timeZone:window.chartsZone})}`:(data.reason||'Fresh quote unavailable');}).catch(()=>{if(request===serial)quote.textContent='Quote unavailable';});
  }catch(e){if(request===serial)status.textContent=e.message;}
  finally{if(request===serial)live.disabled=false;}
 }
 document.addEventListener('charts-latest-timeframe',()=>openLatest());
 document.addEventListener('charts-replay-start',e=>{saveDrawings();if(markets.includes(e.detail?.pair)){pair=e.detail.pair;drawPair=pair;marketButton.textContent=pair;renderMarkets();}++serial;bridge.latestMode=false;document.body.dataset.chartMode='replay';document.body.classList.remove('charts-setup');live.disabled=false;live.setAttribute('aria-pressed','false');quote.textContent='';status.textContent='Historical replay · future candles remain hidden';});
 $('chart-select-start').addEventListener('click',()=>{bridge.latestMode=false;document.body.dataset.chartMode='replay';quote.textContent='';status.textContent='Tap a candle to start replay at its close.';});
 // Standalone full-page layout stays in place when the shared engine exits fullscreen.
 $('replay-close').addEventListener('click',()=>document.body.classList.add('charts-setup'));
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&ready&&bridge.latestMode)openLatest();});
 window.addEventListener('pagehide',saveDrawings);
 async function init(detail){
  if(ready)return;uid=detail.user?.id;if(uid==null)return;
  const market=detail.schema.settings.find(x=>x.name==='pairs');markets=(market?.choices||[]).filter(p=>!p.startsWith('DV'));labels=market?.labels||{};
  window.chartsZone=detail.settings.display_tz||'Africa/Lagos';
  favourites=read('favourites',String(detail.settings.pairs||'EURUSD,GBPUSD,USDJPY').split(',').filter(p=>markets.includes(p)));
  if(!Array.isArray(favourites))favourites=[];favourites=favourites.filter(p=>markets.includes(p));if(!favourites.length)favourites=markets.slice(0,5);
  const layout=read('layout',{});pair=markets.includes(layout.pair)?layout.pair:favourites[0];
  if([...$('chart-timeframe').options].some(o=>o.value===layout.timeframe))$('chart-timeframe').value=layout.timeframe;
  restrictMarkets();renderMarkets();renderPicker();ready=true;document.body.classList.add('charts-ready');
  marketButton.textContent=pair||'Choose market';$('replay-mode').value='price';$('replay-mode').dispatchEvent(new Event('change'));$('replay-pair').value=pair;
  await openLatest();timer=setInterval(()=>{if(!document.hidden&&bridge.latestMode&&!live.disabled)openLatest();},60000);
 }
 document.addEventListener('charts-ready',e=>init(e.detail));if(bridge.readyDetail)init(bridge.readyDetail);
 $('login-panel').querySelector('h1').textContent='Welcome to Solivag Charts';
 $('login-panel').querySelector('p').textContent='Connect once with a Website browser code from Telegram → Browsers. Then use this chart link directly on your phone or computer.';
})();
