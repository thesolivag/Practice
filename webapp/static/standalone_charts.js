/* Standalone IC Markets workspace. Shared drawing/replay/alert engine, independent page shell. */
(()=>{
 const $=id=>document.getElementById(id), bridge=window.SLKCharts;
 const node=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text)n.textContent=text;return n;};
 const button=(text,fn,label=text)=>{const b=node('button','',text);b.type='button';b.setAttribute('aria-label',label);b.onclick=fn;return b;};
 const startup=node('div','charts-startup'); startup.setAttribute('role','status'); startup.hidden=true;
 const startupMessage=node('p','','Loading your chart workspace…');
 startup.append(startupMessage,button('Retry loading',()=>location.reload()));document.body.append(startup);
 document.addEventListener('charts-loading',()=>{startup.hidden=false;});
 document.addEventListener('charts-loading-end',()=>{startup.hidden=true;});
 let uid=null,markets=[],labels={},pair='',serial=0,ready=false,drawPair='',saved=[],favourites=[],timer=null,quoteTimer=null,clockTimer=null,quoteBusy=false,closeRefresh=false;
 const key=name=>`slk.charts.${uid}.${name}`;
 const read=(name,fallback)=>{try{return JSON.parse(localStorage.getItem(key(name)))??fallback;}catch{return fallback;}};
 const write=(name,value)=>{try{localStorage.setItem(key(name),JSON.stringify(value));}catch{status.textContent='Browser storage is full; this layout could not be saved.';}};
 let theme='light';try{theme=localStorage.getItem('slk.charts.theme')||'light';}catch{}
 document.body.dataset.chartsTheme=theme;
 const glyph=(name)=>({more:'•••',draw:'✎',undo:'↶',redo:'↷',watch:'☷',alert:'♧',settings:'⚙',full:'⤢',save:'⇧',moon:'☾',sun:'☀',latest:'↗',indicator:'ƒ',replay:'◷',style:'▥',objects:'▱',journal:'▤'}[name]||name);
 const toggleWatchlist=()=>document.body.classList.toggle(innerWidth>850?'charts-watchlist-collapsed':'charts-watchlist-open');
 const header=node('header','charts-header');
 const brand=node('a','charts-brand','SOLIVAG');brand.href='/charts';header.append(brand);
 const marketButton=button('Choose market',()=>picker.showModal(),'Search chart markets');marketButton.id='charts-market';
 const live=button('Latest',()=>openLatest(),'Return to latest IC Markets candles');live.id='charts-latest';
 const replay=button('◷ Replay',()=>{document.body.classList.toggle('charts-setup');$('replay-mode').value='price';$('replay-mode').dispatchEvent(new Event('change'));$('replay-pair').value=pair;},'Open bar replay');
 const alerts=button('＋ Alert',()=>openPanel('alerts',true),'Create price or confirmation alert');
 const indicators=button('ƒx Indicators',()=>indicatorDialog.showModal());
 const save=button('Save layout',()=>{saveDrawings();write('layout',{pair,timeframe:$('chart-timeframe').value});status.textContent='Layout and drawings saved on this browser.';});
 const menu=button('☷',toggleWatchlist,'Toggle watchlist');
 header.append(marketButton,replay,indicators,save);document.body.prepend(header);
 const tabbar=node('nav','charts-tabbar');tabbar.setAttribute('aria-label','Chart workspace');
 const activeTab=button('Chart',()=>picker.showModal(),'Choose chart workspace market');activeTab.className='charts-active-tab';
 tabbar.append(activeTab,button('+',()=>picker.showModal(),'Choose another market'));document.body.prepend(tabbar);
 const applyTheme=()=>{document.body.dataset.chartsTheme=theme;try{localStorage.setItem('slk.charts.theme',theme);}catch{}bridge.theme?.(theme);document.dispatchEvent(new CustomEvent('charts-theme',{detail:theme}));};
 const themeButton=button(glyph('moon'),()=>{theme=theme==='light'?'dark':'light';applyTheme();themeButton.textContent=glyph(theme==='light'?'moon':'sun');},'Toggle light or dark chart theme');header.append(themeButton);
 const desktopActions=node('div','charts-desktop-actions');desktopActions.append(alerts,live,menu);header.append(desktopActions);
 const tools=$('chart-tools-panel');$('replay-panel').append(tools);
 const bottom=node('nav','charts-mobile-toolbar');bottom.setAttribute('aria-label','Chart controls');
 const mobileMarket=button('Market',()=>picker.showModal(),'Search chart markets');mobileMarket.id='charts-mobile-market';
 const mobileTf=button('1H',()=>$('workspace-tf-open').click(),'Choose chart timeframe');mobileTf.id='charts-mobile-timeframe';
 const draw=button(glyph('draw'),()=>{tools.open=!tools.open;},'Drawing tools');
 const styleButtons=['candles','line'].map(style=>{
  const b=button('',()=>{const select=$('workspace-chart-style');select.value=style;select.dispatchEvent(new Event('change'));},style==='candles'?'Candlestick chart':'Line chart');
  b.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+(style==='candles'?'M6 2v5m0 9v6M3 7h6v9H3zM17 2v10m0 7v3M14 12h6v7h-6z':'M2 18l6-7 5 3 9-11')+'"/></svg>';return b;
 });
 const syncStyle=()=>styleButtons.forEach((b,i)=>b.setAttribute('aria-pressed',String($('workspace-chart-style').value===(i?'line':'candles'))));
 document.addEventListener('replay-chart-style',syncStyle);syncStyle();
 const tfStrip=node("nav","charts-favourite-timeframes");tfStrip.setAttribute("aria-label","Favourite timeframes");
 const syncFavourites=()=>{tfStrip.replaceChildren();for(const source of $("workspace-timeframes").querySelectorAll("[data-tf]")){const b=button(source.textContent,()=>source.click(),"Switch to "+source.textContent);b.dataset.interval=source.dataset.tf;b.setAttribute("aria-pressed",String(source.dataset.tf===$("chart-timeframe").value));tfStrip.append(b);}if(!tfStrip.children.length)tfStrip.append(button("Star timeframes",()=>$("workspace-tf-open").click()));};
 new MutationObserver(syncFavourites).observe($("workspace-timeframes"),{childList:true,subtree:true,attributes:true,attributeFilter:["aria-pressed"]});syncFavourites();
 bottom.append(mobileMarket,tfStrip,mobileTf,...styleButtons,draw,button(glyph('undo'),()=>$('chart-undo').click(),'Undo drawing'),button(glyph('redo'),()=>$('chart-redo').click(),'Redo drawing'),button(glyph('watch'),toggleWatchlist,'Watchlist and alerts'),button(glyph('more'),()=>moreMenu.showModal(),'More chart options'));document.body.append(bottom);
 const moreMenu=node('dialog','charts-more-menu');moreMenu.setAttribute('aria-label','More chart options');
 const menuAction=(label,fn,icon)=>moreMenu.append(button(`${glyph(icon)}  ${label}`,()=>{moreMenu.close();fn();},label));
 menuAction('Save layout',()=>save.click(),'save');
 menuAction('Candles / line',()=>{const el=$('workspace-chart-style')||$('workspace-timeframes').querySelector('select');if(el){el.value=el.value==='line'?'candles':'line';el.dispatchEvent(new Event('change'));}},'style');
 menuAction('Create price or confirmation alert',()=>openPanel('alerts',true),'alert');
 menuAction('Indicators',()=>indicatorDialog.showModal(),'indicator');
 menuAction('Chart settings',()=>openPanel('settings'),'settings');
 menuAction('Reset chart view',()=>bridge.fit(),'full');
 menuAction('Bar replay',()=>replay.click(),'replay');
 menuAction('Latest candles',()=>openLatest(),'latest');
 menuAction('Light / dark theme',()=>themeButton.click(),'moon');
 const about=node('dialog','charts-picker charts-about');about.setAttribute('aria-label','About Solivag Charts');
 about.append(node('h2','','Solivag Charts'),node('p','','By The Solivag'));
 const credit=node('p');credit.append(document.createTextNode('TradingView Lightweight Charts™ · Copyright (с) 2025 TradingView, Inc. '));
 const creditLink=node('a','','TradingView');creditLink.href='https://www.tradingview.com/';creditLink.target='_blank';creditLink.rel='noopener noreferrer';credit.append(creditLink);about.append(credit);
 for(const [label,file] of [['Library license','LICENSE'],['Attribution notice','NOTICE']]){const link=node('a','',label);link.href='/static/vendor/lightweight-charts.'+file;link.target='_blank';link.rel='noopener';about.append(link,document.createTextNode(' · '));}
 about.append(button('Close',()=>about.close(),'Close about'));document.body.append(about);
 menuAction('About Solivag Charts',()=>about.showModal(),'ⓘ');
 const brandMark=button('',()=>about.showModal(),'About Solivag Charts');brandMark.className='charts-brand-mark';
 const brandImage=node('img');brandImage.src='/static/pwa/icon-192.png';brandImage.alt='Solivag';brandImage.width=36;brandImage.height=36;brandMark.append(brandImage);$('replay-chart-stage').append(brandMark);
 const installApp=button('Install app',()=>window.SolivagInstall?.open(),'Install Solivag Charts');installApp.dataset.installApp='';moreMenu.append(installApp);
 menuAction('Close menu',()=>{},'×');document.body.append(moreMenu);
 for(const el of [moreMenu])el.addEventListener('click',event=>{if(event.target===el){const r=el.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)el.close();}});
 const sideRail=node('nav','charts-side-rail');sideRail.setAttribute('aria-label','Workspace panels');
 sideRail.append(button(glyph('watch'),toggleWatchlist,'Toggle watchlist'),button(glyph('alert'),()=>openPanel('alerts'),'Alerts'),button(glyph('journal'),()=>openPanel('journal'),'Journal'),button(glyph('settings'),()=>openPanel('settings'),'Settings'),button(glyph('objects'),()=>{tools.open=true;$('chart-editor').open=true;},'Drawings and objects'));document.body.append(sideRail);
 const positionIntervals=()=>{const times=$('workspace-timeframes');if(innerWidth>850)header.insertBefore(times,desktopActions);else $('replay-panel').prepend(times);};positionIntervals();window.addEventListener('resize',positionIntervals);
 const syncCaption=()=>{mobileMarket.textContent=pair||'Market';const tf=$('chart-timeframe').value;mobileTf.textContent=[...$('chart-timeframe').options].find(o=>o.value===tf)?.text||tf;activeTab.textContent=(pair||'Chart')+'  '+mobileTf.textContent;};
 $('chart-timeframe').addEventListener('change',syncCaption);document.addEventListener('replay-timeframe-restored',syncCaption);
 const aside=node('aside','charts-watchlist');aside.setAttribute('aria-label','Market watchlist');
 const heading=node('div','charts-watchlist-heading');heading.append(node('strong','','Watchlist'),button('＋',()=>picker.showModal(),'Add a watchlist market'),button('×',()=>document.body.classList.remove('charts-watchlist-open'),'Close watchlist'));
 const search=node('input');search.type='search';search.placeholder='Search IC Markets';search.setAttribute('aria-label','Search watchlist');
 const list=node('div','charts-market-list');aside.append(heading,search,list);
 const sideNav=node('nav','charts-side-nav');for(const [label,id] of [['Alerts','alerts'],['Journal','journal'],['Settings','settings'],['Browsers','devices']])sideNav.append(button(label,()=>openPanel(id)));aside.append(sideNav);document.body.append(aside);
 const footer=node('footer','charts-statusbar');const status=node('span','','Connect your account to load IC Markets candles.');status.id='charts-status';status.setAttribute('role','status');const quote=node('span');quote.id='charts-quote';const clock=node('time','charts-candle-clock');clock.id='charts-candle-clock';clock.hidden=true;clock.setAttribute('aria-label','Time until current candle closes');footer.append(status,quote,clock);document.body.append(footer);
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
  syncCaption();
  const q=search.value.trim().toLowerCase();list.replaceChildren();
  for(const p of favourites.filter(p=>markets.includes(p)&&`${p} ${labels[p]||''}`.toLowerCase().includes(q))){
   const row=node('div','charts-market-row');const select=button(p,()=>{selectPair(p);document.body.classList.remove('charts-watchlist-open');});select.title=labels[p]||p;const feed=node('small','charts-market-feed','IC Markets');select.append(feed);select.setAttribute('aria-pressed',String(pair===p));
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
 async function openPanel(tab,create=false){
  dismissPricePoint();saveDrawings();candleState.hidden=true;document.body.dataset.chartPanel=tab;document.body.classList.remove('charts-setup');
  await (create?bridge.createWatch():bridge.show(tab));$('replay').hidden=false;restrictMarkets();
  if(tab==='alerts'&&markets.includes(pair)){$('watch-pair').value=pair;$('watch-pair').dispatchEvent(new Event('change'));}
 }
 const close=button('× Close',async()=>{delete document.body.dataset.chartPanel;await bridge.show('replay');restrictMarkets();drawAlertLevels();},'Close workspace panel');close.className='charts-panel-close';document.body.append(close);
 let selectedPrice=null;
 const priceMenu=node('dialog','charts-picker');priceMenu.setAttribute('aria-label','Price actions');
 const addPriceAlert=button('Add alert',async()=>{
  const price=selectedPrice,market=pair;priceMenu.close();
  try {await openPanel('alerts',true);$('watch-kind').value='price';$('watch-kind').dispatchEvent(new Event('change'));$('watch-pair').value=market;$('watch-pair').dispatchEvent(new Event('change'));$('watch-level').value=bridge.priceText(price);$('watch-level').focus();}
  catch(e){status.textContent=e.message;}
 });
 const addCisdAlert=button('Add CISD confirmation',async()=>{
  const price=selectedPrice,market=pair;priceMenu.close();
  try {
   await openPanel('alerts',true);
   $('watch-kind').value='confirmation';$('watch-kind').dispatchEvent(new Event('change'));
   $('watch-pair').value=market;$('watch-pair').dispatchEvent(new Event('change'));
   for(const input of $('watch-models').querySelectorAll('input'))input.checked=input.value==='cisd';
   $('watch-models').dispatchEvent(new Event('change',{bubbles:true}));
   $('watch-scope').value='level';$('watch-scope').dispatchEvent(new Event('change'));
   const timeframes=[...$('watch-timeframes').querySelectorAll('input')],chartTf=$('chart-timeframe').value;
   const selectedTf=timeframes.some(input=>input.value===chartTf)?chartTf:(timeframes.some(input=>input.value==='H1')?'H1':timeframes[0]?.value);
   for(const input of timeframes)input.checked=input.value===selectedTf;
   $('watch-timeframes').dispatchEvent(new Event('change',{bubbles:true}));
   $('watch-level').value=bridge.priceText(price);$('watch-level').focus();
  } catch(e){status.textContent=e.message;}
 });
 const addPriceLine=button('Draw horizontal line',()=>{const price=selectedPrice;priceMenu.close();bridge.horizontalLine(price);saveDrawings();});
 priceMenu.append(addPriceAlert,addCisdAlert,addPriceLine,button('Cancel',()=>priceMenu.close()));document.body.append(priceMenu);
 const pricePlus=button('+',()=>{if(!Number.isFinite(selectedPrice))return;addPriceAlert.textContent=`Add alert on ${pair} at ${bridge.priceText(selectedPrice)}`;addCisdAlert.textContent=`Add CISD at ${pair} · ${bridge.priceText(selectedPrice)}`;addPriceLine.textContent=`Draw horizontal line at ${bridge.priceText(selectedPrice)}`;addPriceAlert.setAttribute("aria-label",addPriceAlert.textContent);addCisdAlert.setAttribute("aria-label",addCisdAlert.textContent);addPriceLine.setAttribute("aria-label",addPriceLine.textContent);priceMenu.showModal();},'Actions at selected price');
 pricePlus.className='charts-price-plus';pricePlus.hidden=true;$('replay-chart-stage').append(pricePlus);
 const priceStage=$('replay-chart-stage');let priceFocusVersion=0;
 function dismissPricePoint(){priceFocusVersion++;pricePlus.hidden=true;if(!priceMenu.open)selectedPrice=null;}
 new ResizeObserver(()=>{pricePlus.style.right=(bridge.priceAxisWidth()+8)+'px';$('replay-chart-stage').style.setProperty('--chart-axis-width',bridge.priceAxisWidth()+'px');}).observe($('replay-chart-stage'));
 document.addEventListener('chart-price-point',e=>{if(!ready||priceMenu.open||$('chart-tool').value!=='cursor'||document.body.dataset.chartPanel)return;priceFocusVersion++;selectedPrice=e.detail.price;pricePlus.style.right=(bridge.priceAxisWidth()+8)+'px';pricePlus.style.top=Math.max(10,Math.min(priceStage.clientHeight-40,e.detail.y-14))+'px';pricePlus.hidden=false;});
 document.addEventListener('chart-price-clear',()=>{
  const version=priceFocusVersion;
  requestAnimationFrame(()=>{if(version===priceFocusVersion&&!priceMenu.open&&!pricePlus.matches(':hover')&&document.activeElement!==pricePlus)dismissPricePoint();});
 });
 priceStage.addEventListener('pointerleave',e=>{if(e.pointerType!=='touch')dismissPricePoint();});
 priceStage.addEventListener('pointercancel',dismissPricePoint);
 document.addEventListener('pointerdown',e=>{if(!priceMenu.open&&!pricePlus.contains(e.target))dismissPricePoint();},true);
 document.addEventListener('keydown',e=>{if(e.key==='Escape')dismissPricePoint();});
 document.addEventListener('visibilitychange',()=>{if(document.hidden)dismissPricePoint();});
 window.addEventListener('blur',dismissPricePoint);
 $('chart-tool').addEventListener('change',dismissPricePoint);
 priceMenu.addEventListener('close',dismissPricePoint);
 $('replay-chart-stage').addEventListener('contextmenu',e=>{if(!pricePlus.hidden){e.preventDefault();pricePlus.click();}});
 let candleClose=0,clockSkew=0,marketOpen=false,clockKey='';
 function tickClock(){
  if(!ready||!bridge.latestMode){clock.hidden=true;return;}
  clock.hidden=false;
  if(!marketOpen||!candleClose){clock.textContent='Market closed';return;}
  const remaining=Math.max(0,Math.ceil((candleClose*1000-Date.now()-clockSkew)/1000));
  const days=Math.floor(remaining/86400),hours=Math.floor(remaining%86400/3600),minutes=Math.floor(remaining%3600/60),seconds=remaining%60;
  clock.textContent=remaining?`${$('chart-timeframe').value} closes ${days?days+'d ':''}${String(hours).padStart(2,'0')}:${String(minutes).padStart(2,'0')}:${String(seconds).padStart(2,'0')}`:'Candle closing…';
  if(!remaining&&!closeRefresh){closeRefresh=true;void openLatest();}
 }
 function setClock(data){
  const nextKey=`${data.candle_open}:${data.candle_close}`;
  if(nextKey!==clockKey){clockKey=nextKey;closeRefresh=false;}
  candleClose=Number(data.candle_close)||0;
  clockSkew=Number.isFinite(Number(data.server_time))?Number(data.server_time)*1000-Date.now():0;
  marketOpen=data.market_open===true;
  tickClock();
 }
 async function refreshQuote(){
  if(!ready||!pair||document.hidden||!bridge.latestMode||quoteBusy)return;
  const selected=pair,tf=$('chart-timeframe').value;
  quoteBusy=true;
  try{
   const data=await bridge.api('/api/charts/quote?pair='+encodeURIComponent(selected));
   if(pair!==selected||$('chart-timeframe').value!==tf||!bridge.latestMode)return;
   if(data.fresh&&Number.isFinite(Number(data.price))&&Number.isFinite(Number(data.timestamp))){
    const price=Number(data.price),stamp=Number(data.timestamp);
    quote.textContent=`${selected} ${data.formatted||bridge.priceText(price)} · sampled bid ${new Date(stamp*1000).toLocaleTimeString([], {timeZone:window.chartsZone})}`;
    bridge.sampleQuote(price,stamp);
   }else quote.textContent=data.reason||'Fresh broker quote unavailable';
  }catch(error){if(pair===selected)quote.textContent='Fresh broker quote unavailable';}
  finally{quoteBusy=false;}
 }
 async function selectPair(value){if(!markets.includes(value))return;dismissPricePoint();saveDrawings();pair=value;marketButton.textContent=pair;quote.textContent='';clock.hidden=true;renderMarkets();$('replay-pair').value=pair;await openLatest();}
 const candleState=node('section','charts-candle-state');candleState.hidden=true;candleState.setAttribute('role','status');
 const candleTitle=node('h2'),candleMessage=node('p');
 const retryCandles=button('Retry candles',()=>openLatest());
 candleState.append(candleTitle,candleMessage,retryCandles,button('Choose another market',()=>picker.showModal()));document.body.append(candleState);
 function candleNotice(title,message,loading=false){candleTitle.textContent=title;candleMessage.textContent=message;retryCandles.disabled=loading;retryCandles.textContent=loading?'Loading…':'Retry candles';candleState.hidden=false;}
 let historyRetry=null,historyRetryKey="",historyRetries=0;
 async function openLatest(){
  dismissPricePoint();
  clearTimeout(historyRetry);
  if(!ready||!pair)return;
  const request=++serial,selected=pair,tf=$('chart-timeframe').value||'H1';
  const retryKey=selected+':'+tf;if(historyRetryKey!==retryKey){historyRetryKey=retryKey;historyRetries=0;}
  saveDrawings();const drawings=read('drawings.'+selected,[]);bridge.latestMode=true;document.body.dataset.chartMode='latest';
  document.body.classList.remove('charts-setup');live.setAttribute('aria-pressed','true');status.textContent='Loading IC Markets · '+selected+'…';
  $('replay').hidden=false;$('replay-timeframe').value=tf;live.disabled=true;
  const previous=bridge.state();
  if(!previous?.available||previous.pair!==selected||previous.timeframe!==tf)candleNotice('Loading '+selected+' · '+tf,'Fetching IC Markets candles…',true);
  try{
   const data=await bridge.latest(selected,tf);
   if(request!==serial)return;
   if((data?.status==='loading'||data?.refresh_pending)&&historyRetries<10){historyRetries++;historyRetry=setTimeout(()=>{if(request===serial&&bridge.latestMode)openLatest();},3000);}else if(data?.available&&!data.refresh_pending)historyRetries=0;
   if(data?.available){candleState.hidden=true;if(alertPair!==selected){levelAlerts=[];alertOverlay.replaceChildren();}loadAlertLevels();applyTheme();syncCaption();drawPair=selected;bridge.restoreDrawings(drawings);setClock(data);status.textContent=`IC Markets · bid checks 5s · ${tf} source bars through ${new Date((data.available_until||data.clock)*1000).toLocaleString([], {timeZone:window.chartsZone})}${data.refresh_pending?' · refreshing latest history':' · candle refresh 60s'}`;write('layout',{pair:selected,timeframe:tf});void refreshQuote();}
   else {status.textContent=data?.message||'No candles available.';candleNotice(data?.status==='loading'?'Loading '+selected:selected+' candles unavailable',status.textContent);}
  }catch(e){if(request===serial){status.textContent=e.message;candleNotice('Could not load '+selected,e.message);}}
  finally{if(request===serial)live.disabled=false;}
 }

 const alertOverlay=node('div','chart-alert-levels');$('replay-chart-stage').append(alertOverlay);
 const alertFeedback=node('div','chart-alert-feedback');alertFeedback.setAttribute('role','status');alertFeedback.hidden=true;document.body.append(alertFeedback);
 let levelAlerts=[],alertPair='',alertLoad=0,alertDrag=null,alertSaving=false,alertDrawKey='';
 const notifyAlert=text=>{alertFeedback.replaceChildren(node('span','',text),button('×',()=>{alertFeedback.hidden=true;},'Dismiss alert status'));alertFeedback.hidden=false;};
 function drawAlertLevels(){
  if(alertDrag)return;
  if(!bridge.latestMode||alertPair!==pair||document.body.dataset.chartPanel){alertOverlay.replaceChildren();alertDrawKey='';return;}
  const transform=bridge.chartCoordinates();if(!transform)return;
  const key=JSON.stringify([pair,transform.w,transform.h,alertSaving,levelAlerts.map(a=>[a.id,a.level,transform.y(Number(a.level))])]);
  if(key===alertDrawKey)return;
  alertDrawKey=key;
  const visible=new Set();
  for(const alert of levelAlerts){
   const y=transform.y(Number(alert.level));if(y===null||!Number.isFinite(y)||y<0||y>transform.h)continue;
   visible.add(String(alert.id));
   let line=[...alertOverlay.children].find(el=>el.dataset.alertId===String(alert.id));
   if(line){line._alert=alert;line.style.top=y+'px';line.style.width=transform.w+'px';const existing=line.querySelector('button');existing.textContent='♧';existing.setAttribute('aria-label','Move alert '+alert.id+' at '+bridge.priceText(alert.level));existing.title='Drag alert '+bridge.priceText(alert.level);existing.disabled=alertSaving;continue;}
   line=node('div','chart-alert-level');line.dataset.alertId=alert.id;line._alert=alert;line.style.top=y+'px';line.style.width=transform.w+'px';
   const handle=button('♧',()=>{},'Move alert '+alert.id+' at '+bridge.priceText(alert.level));handle.dataset.alertId=alert.id;handle.title='Drag alert '+bridge.priceText(alert.level);handle.disabled=alertSaving;
   line.append(handle);alertOverlay.append(line);
   handle.addEventListener('pointerdown',event=>{
    if(event.button>0||alertSaving)return;event.preventDefault();event.stopPropagation();
    const current=line._alert;
    alertDrag={id:event.pointerId,alert:current,line,handle,market:pair,original:Number(current.level),price:Number(current.level),moved:false,start:event.clientY};bridge.chartInteractions(false);handle.setPointerCapture(event.pointerId);
   });
   handle.addEventListener('pointermove',event=>{
    if(!alertDrag||alertDrag.id!==event.pointerId)return;event.preventDefault();event.stopPropagation();
    const rect=$('replay-chart-stage').getBoundingClientRect(),coords=bridge.chartCoordinates();if(!coords)return;
    const y=Math.max(0,Math.min(coords.h,event.clientY-rect.top)),price=Number(bridge.priceText(coords.price(y)));
    if(!Number.isFinite(price)||price<=0)return;
    alertDrag.price=price;alertDrag.moved=Math.abs(event.clientY-alertDrag.start)>3;line.style.top=y+'px';handle.title='Release at '+bridge.priceText(price);
   });
   const finish=async event=>{
    if(!alertDrag||alertDrag.id!==event.pointerId)return;event.preventDefault();event.stopPropagation();
    const drag=alertDrag;alertDrag=null;alertDrawKey='';bridge.chartInteractions(true);
    if(event.type==='pointercancel'||!drag.moved||drag.price===drag.original||drag.market!==pair){drawAlertLevels();return;}
    alertSaving=true;handle.disabled=true;notifyAlert('Saving alert level…');
    try{const saved=await bridge.api('/api/alerts/'+drag.alert.id,{method:'PATCH',body:JSON.stringify({level:drag.price})});drag.alert.level=Number(saved.level??drag.price);notifyAlert('Alert moved to '+bridge.priceText(drag.alert.level));document.dispatchEvent(new Event('alerts-changed'));}
    catch(error){notifyAlert('Alert was not moved. '+error.message);}
    finally{alertSaving=false;drawAlertLevels();}
   };
   handle.addEventListener('pointerup',finish);handle.addEventListener('pointercancel',finish);
  }
  for(const line of [...alertOverlay.children])if(!visible.has(line.dataset.alertId))line.remove();
 }
 async function loadAlertLevels(){
  if(!ready||!pair||!bridge.latestMode)return;const market=pair,request=++alertLoad;
  try{const data=await bridge.api('/api/alerts?'+new URLSearchParams({limit:'50',pair:market,status:'ACTIVE'}));if(request!==alertLoad||pair!==market)return;
   levelAlerts=(Array.isArray(data)?data:data.items||[]).filter(a=>a.pair===market&&a.status==='ACTIVE'&&Number(a.level)>0&&Number(a.expires_at)*1000>Date.now()&&(a.kind==='price'||a.scope==='level'||!a.kind));alertPair=market;drawAlertLevels();
  }catch(error){if(request===alertLoad){levelAlerts=[];drawAlertLevels();notifyAlert('Alert levels could not load. '+error.message);}}
 }
 document.addEventListener('chart-viewport-change',drawAlertLevels);
 document.addEventListener('alerts-changed',()=>loadAlertLevels());
 document.addEventListener('charts-replay-start',()=>{alertLoad++;alertDrawKey='';alertOverlay.replaceChildren();});
 document.addEventListener('charts-latest-timeframe',()=>openLatest());
 document.addEventListener('charts-replay-start',e=>{candleState.hidden=true;saveDrawings();if(markets.includes(e.detail?.pair)){pair=e.detail.pair;drawPair=pair;marketButton.textContent=pair;renderMarkets();}++serial;bridge.latestMode=false;document.body.dataset.chartMode='replay';document.body.classList.remove('charts-setup');live.disabled=false;live.setAttribute('aria-pressed','false');quote.textContent='';clock.hidden=true;status.textContent='Historical replay · future candles remain hidden';});
 $('chart-select-start').addEventListener('click',()=>{bridge.latestMode=false;document.body.dataset.chartMode='replay';quote.textContent='';status.textContent='Tap a candle to start replay at its close.';});
 // Standalone full-page layout stays in place when the shared engine exits fullscreen.
 $('replay-close').addEventListener('click',()=>document.body.classList.add('charts-setup'));
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&ready&&bridge.latestMode)openLatest();});
 window.addEventListener('pagehide',saveDrawings);
 async function init(detail){
  if(ready)return;uid=detail.user?.id;if(uid==null)throw new Error("Account details are missing. Please reload.");
  const market=detail.schema.settings.find(x=>x.name==='pairs');markets=(market?.choices||[]).filter(p=>!p.startsWith('DV'));labels=market?.labels||{};
  window.chartsZone=detail.settings.display_tz||'Africa/Lagos';
  favourites=read('favourites',String(detail.settings.pairs||'EURUSD,GBPUSD,USDJPY').split(',').filter(p=>markets.includes(p)));
  if(!Array.isArray(favourites))favourites=[];favourites=favourites.filter(p=>markets.includes(p));if(!favourites.length)favourites=markets.slice(0,5);
  const layout=read('layout',{});pair=markets.includes(layout.pair)?layout.pair:favourites[0];
  if([...$('chart-timeframe').options].some(o=>o.value===layout.timeframe))$('chart-timeframe').value=layout.timeframe;
  restrictMarkets();renderMarkets();renderPicker();ready=true;document.body.classList.add('charts-ready');startup.hidden=true;applyTheme();
  marketButton.textContent=pair||'Choose market';$('replay-mode').value='price';$('replay-mode').dispatchEvent(new Event('change'));$('replay-pair').value=pair;
  await openLatest();timer=setInterval(()=>{if(!document.hidden&&bridge.latestMode&&!live.disabled)openLatest();},60000);
  quoteTimer=setInterval(refreshQuote,5000);clockTimer=setInterval(tickClock,1000);
 }
 const start=detail=>init(detail).catch(e=>{startup.hidden=false;startupMessage.textContent='Unable to open the chart: '+e.message;});
 document.addEventListener('charts-ready',e=>start(e.detail));if(bridge.readyDetail)start(bridge.readyDetail);
 $('login-panel').querySelector('h1').textContent='Sign in to Solivag Charts';
 $('login-panel').querySelector('p').textContent='Connect once with a Website browser code from Telegram → Browsers. Then use this chart link directly on your phone or computer.';
})();
