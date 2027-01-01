/* Full-screen chart shell; existing replay and drawing engine owns trading state. */
(() => {
 const $=id=>document.getElementById(id),panel=$('replay-panel');if(!panel)return;
 const paths={path:'M3 18l6-8 5 4 7-10',cursor:'M5 3l14 9-7 2-3 7z',trend:'M5 19L19 5 M3 19a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M17 5a2 2 0 1 0 4 0a2 2 0 1 0-4 0',line:'M3 12h18',ray:'M6 12h15 M2 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0',vertical:'M12 2v20 M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0',rectangle:'M4 5h16v14H4z',fib:'M4 4h16M4 9h11M4 14h16M4 20h11',long:'M5 4h14v16H5z M6 13h12 M12 11V5m-3 3 3-3 3 3',short:'M5 4h14v16H5z M6 11h12 M12 13v6m-3-3 3 3 3-3',text:'M4 4h16v10H4z M12 14v7m-3 0h6',tools:'M4 20l3-7L17 3l4 4L11 17z M7 13l4 4',play:'M8 4l12 8-12 8z',next:'M5 5l11 7-11 7z M19 4v16',reset:'M4 4v16M19 5L7 12l12 7z',replay:'M4 9a8 8 0 1 1 0 7 M4 3v6h6 M10 8l6 4-6 4z',menu:'M4 6h16M4 12h16M4 18h16',chart:'M3 17l5-6 5 3 8-10',journal:'M6 3h12v18H6z M9 8h6m-6 4h6m-6 4h4',settings:'M4 6h16M4 12h16M4 18h16M8 3v6M16 9v6M10 15v6',alerts:'M5 16h14l-2-3V9a5 5 0 0 0-10 0v4z M10 20h4',close:'M6 6l12 12M6 18L18 6',list:'M8 5h13M8 12h13M8 19h13M3 5h1M3 12h1M3 19h1'};
 const icon=id=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[id]||paths.menu}"/></svg>`;
 const button=(label,fn,id)=>{const b=document.createElement('button');b.type='button';b.title=label;b.setAttribute('aria-label',label);b.onclick=fn;if(id)b.innerHTML=icon(id);else b.textContent=label;return b;};
 const tools=[['cursor','Select / move','Tools'],['trend','Trendline','Lines'],['line','Horizontal line','Lines'],['ray','Horizontal ray','Lines'],['vertical','Vertical line','Lines'],['fib','Fibonacci','Gann & Fib'],['long','Long position','Positions'],['short','Short position','Positions'],['rectangle','Rectangle','Shapes'],['path','Path','Shapes'],['text','Text','Text']];
 const key='slk.replay.favourites.v1';let favourites=['trend','ray','long','short','rectangle','path','vertical','text'],tab='Favourites',showFav=true,vertical=false;
 try{const a=JSON.parse(localStorage.getItem(key));if(Array.isArray(a))favourites=[...new Set(a.filter(x=>tools.some(t=>t[0]===x)))];showFav=localStorage.getItem(key+'.show')!=='false';vertical=localStorage.getItem(key+'.vertical')==='true';}catch{}
 if(document.body.dataset.standalone==='charts'){try{vertical=localStorage.getItem(key+'.chartsVertical.v2')==='true';}catch{vertical=false;}}
 const save=()=>{try{localStorage.setItem(key,JSON.stringify(favourites));localStorage.setItem(key+'.show',String(showFav));localStorage.setItem(key+'.vertical',String(vertical));if(document.body.dataset.standalone==='charts')localStorage.setItem(key+'.chartsVertical.v2',String(vertical));}catch{}};
 function sync(){panel.querySelectorAll('[data-tool]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tool===$('chart-tool').value)));panel.querySelectorAll('[data-tf]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tf===$('chart-timeframe').value)));}
 function pick(kind){if(kind!=='cursor')selection.hidden=true;$('chart-tool').value=kind;$('chart-tool').dispatchEvent(new Event('change',{bubbles:true}));if(kind!=='text')$('chart-tools-panel').open=false;setDockExpanded(false);sync();}
 const bottom=document.createElement('div');bottom.className='workspace-bottom';panel.append(bottom);bottom.append($('workspace-symbol'),$('chart-timeframe'));
 const details=$('chart-tools-panel');bottom.append(details);const summary=details.querySelector('summary');summary.innerHTML=icon('tools');summary.title='Drawing tools';summary.setAttribute('aria-label','Drawing tools');
 const replayToggle=button('Replay controls',()=>{const controls=panel.querySelector('.replay-playback');controls.hidden=!controls.hidden;if(!controls.hidden)$('chart-select-start').click();else if($('replay-play').textContent==='Pause')$('replay-play').click();},'replay');bottom.append(replayToggle);
 const manage=button('Drawings and chart settings',()=>{details.open=true;tab='Tools';render();$('chart-editor').open=true;$('chart-editor').scrollIntoView({block:'nearest'});},'settings');bottom.append(manage);
 const back=button('Replay setup',()=>$('replay-close').click(),'menu');bottom.append(back);
 const mainNav=document.createElement('nav');mainNav.className='workspace-app-nav';mainNav.setAttribute('aria-label','Chart navigation');
 for(const [name,target,glyph] of [['Watchlist','bias','list'],['Chart','replay','chart'],['Alerts','alerts','alerts'],['Journal','journal','journal'],['Settings','settings','settings']]){const b=button(name,()=>{if(target==='replay')return;$('replay-close').click();document.querySelector(`#tabs [data-tab="${target}"]`)?.click();},glyph);const label=document.createElement('span');label.textContent=name;b.append(label);if(target==='replay')b.setAttribute('aria-current','page');mainNav.append(b);}panel.append(mainNav);
 const overlay=document.createElement('div');overlay.className='workspace-market-overlay';overlay.innerHTML='<div id="workspace-market-name"></div><div id="workspace-market-change"></div>'; $('replay-chart-stage').append(overlay);
 $('replay-chart-stage').append($('workspace-favourites'));
 const floating=document.body.dataset.standalone==='charts';
 let dockExpanded=false;
 const grip=button('Drag favourite tools',()=>{});grip.className='favourites-drag-handle';grip.textContent='⠿';
 const dockToggle=button('Show drawing shortcuts',()=>setDockExpanded(!dockExpanded),'tools');dockToggle.className='favourites-toggle';
 function setDockExpanded(value){dockExpanded=!!value;const bar=$('workspace-favourites');bar.classList.toggle('compact',!dockExpanded);dockToggle.setAttribute('aria-expanded',String(dockExpanded));dockToggle.setAttribute('aria-label',dockExpanded?'Hide drawing shortcuts':'Show drawing shortcuts');dockToggle.title=dockExpanded?'Hide drawing shortcuts':'Show drawing shortcuts';requestAnimationFrame(positionDock);}
 let dockPosition={x:0,y:null},dockDrag=null;
 try{dockPosition=JSON.parse(localStorage.getItem(key+'.position'))||dockPosition;}catch{}
 function dockRoom(){const stage=$('replay-chart-stage'),bar=$('workspace-favourites');return {maxX:Math.max(0,stage.clientWidth-(window.SLKCharts?.priceAxisWidth?.()||0)-bar.offsetWidth-16),maxY:Math.max(0,stage.clientHeight-bar.offsetHeight-16)};}
 function positionDock(){if(!floating)return;const stage=$('replay-chart-stage'),bar=$('workspace-favourites');bar.style.maxWidth=Math.max(44,stage.clientWidth-(window.SLKCharts?.priceAxisWidth?.()||0)-16)+'px';const {maxX,maxY}=dockRoom();bar.style.setProperty('left',(8+Math.max(0,Math.min(1,Number(dockPosition.x)||0))*maxX)+'px','important');bar.style.setProperty('top',(dockPosition.y===null?Math.min(48,8+maxY):8+Math.max(0,Math.min(1,Number(dockPosition.y)||0))*maxY)+'px','important');}
 grip.addEventListener('pointerdown',e=>{if(e.button>0)return;e.preventDefault();e.stopPropagation();const r=$('workspace-favourites').getBoundingClientRect();dockDrag={id:e.pointerId,dx:e.clientX-r.left,dy:e.clientY-r.top};grip.setPointerCapture(e.pointerId);});
 grip.addEventListener('pointermove',e=>{if(!dockDrag||dockDrag.id!==e.pointerId)return;e.preventDefault();e.stopPropagation();const r=$('replay-chart-stage').getBoundingClientRect(),{maxX,maxY}=dockRoom();dockPosition={x:Math.max(0,Math.min(1,(e.clientX-r.left-dockDrag.dx-8)/Math.max(1,maxX))),y:Math.max(0,Math.min(1,(e.clientY-r.top-dockDrag.dy-8)/Math.max(1,maxY)))};positionDock();});
 for(const event of ['pointerup','pointercancel'])grip.addEventListener(event,e=>{if(!dockDrag)return;e.stopPropagation();dockDrag=null;try{localStorage.setItem(key+'.position',JSON.stringify(dockPosition));}catch{}});
 if(floating)new ResizeObserver(positionDock).observe($('replay-chart-stage'));

 const info=document.createElement('details');info.className='workspace-info';info.innerHTML='<summary aria-label="Chart information" title="Chart information">ⓘ</summary>';info.append($('replay-caption'),$('replay-bar'),$('replay-markers'));bottom.append(info);
 const donePath=button('Finish path',()=>document.dispatchEvent(new Event('replay-finish-path')));donePath.id='workspace-path-done';donePath.hidden=true;$('replay-chart-stage').append(donePath);
 const selection=document.createElement('div');selection.id='workspace-selection';selection.hidden=true;selection.setAttribute('role','toolbar');selection.setAttribute('aria-label','Selected drawing');
 const selectedLabel=document.createElement('span');selection.append(selectedLabel);
 const style=detail=>document.dispatchEvent(new CustomEvent('replay-drawing-style',{detail}));
 const colour=document.createElement('input');colour.type='color';colour.setAttribute('aria-label','Drawing colour');colour.title='Drawing colour';colour.onchange=()=>style({color:colour.value});
 const choice=(label,options,change)=>{const el=document.createElement('select');el.setAttribute('aria-label',label);el.title=label;options.forEach(([v,t])=>el.add(new Option(t,v)));el.onchange=()=>change(el.value);return el;};
 const width=choice('Line thickness',[1,2,3,4,5,6].map(n=>[n,n+'px']),v=>style({width:Number(v)}));
 const dash=choice('Line style',[['solid','━'],['dashed','┄'],['dotted','┈']],v=>style({style:v}));
 const angle=choice('Trendline angle',[['','Angle'],[-45,'−45°'],[0,'0°'],[45,'45°']],v=>{if(v!=='')style({angle:Number(v)});angle.value='';});angle.title='Set trendline angle at the current chart scale';
 let locked=false;
 const lock=button('Lock drawing',()=>style({locked:!locked}));
 const edit=button('Edit',()=>{details.open=true;$('chart-editor').open=true;requestAnimationFrame(()=>$('chart-editor').scrollIntoView({block:'nearest'}));});
 selection.append(colour,width,dash,angle,lock,edit,button('Delete',()=>{$('drawing-delete').click();}),button('Undo',()=>{$('chart-undo').click();}));$('replay-chart-stage').append(selection);
 document.addEventListener('replay-drawing-selection',e=>{
   selection.hidden=!e.detail.selected;selectedLabel.textContent=e.detail.name;
   const d=e.detail.drawing||{};locked=!!d.locked;colour.value=d.color||'#568ee8';width.value=d.width||1;dash.value=d.style||'solid';
   lock.textContent=locked?'Unlock':'Lock';lock.setAttribute('aria-label',locked?'Unlock drawing':'Lock drawing');lock.setAttribute('aria-pressed',String(locked));
   for(const el of [colour,width,dash,angle,edit])el.disabled=locked;
   angle.hidden=d.kind!=='trend';
 });

 const navigation=document.createElement('div');navigation.id='workspace-chart-navigation';navigation.setAttribute('role','toolbar');navigation.setAttribute('aria-label','Chart zoom');
 navigation.append(button('−',()=>$('chart-out').click()),button('+',()=>$('chart-in').click()),button('Fit',()=>$('chart-fit').click()),button('Undo',()=>$('chart-undo').click()));
 navigation.children[0].title='Zoom out horizontally';navigation.children[0].setAttribute('aria-label','Zoom out horizontally');navigation.children[1].title='Zoom in horizontally';navigation.children[1].setAttribute('aria-label','Zoom in horizontally');navigation.children[2].title='Reset time and price scale';$('replay-chart-stage').append(navigation);
 const help=$('chart-help');$('replay-chart-stage').append(help);help.classList.add('workspace-instruction');
 const updateHelp=()=>{help.hidden=$('chart-tool').value==='cursor';sync();};new MutationObserver(updateHelp).observe(help,{childList:true,subtree:true});
 const sheet=details.querySelector('.chart-tool-content');sheet.querySelector('.workspace-tool-heading strong').textContent='Drawings';$('workspace-tools-close').innerHTML=icon('close');
 const tabs=document.createElement('nav');tabs.className='workspace-tool-tabs';tabs.setAttribute('aria-label','Drawing categories');$('workspace-tool-list').before(tabs);
 const scroll=document.createElement('div');scroll.className='workspace-sheet-scroll';sheet.append(scroll);scroll.append($('workspace-tool-list'),sheet.querySelector('.chart-tools'),$('chart-editor'));
 const footer=document.createElement('div');footer.className='workspace-sheet-footer';const show=button('Show favourites on chart',()=>{showFav=!showFav;save();render();});const direction=button('Horizontal',()=>{vertical=!vertical;save();render();});footer.append(show,direction);sheet.append(footer);
 function render(){
  tabs.replaceChildren();for(const name of ['Favourites','Tools','Lines','Gann & Fib','Positions','Shapes','Text']){const b=button(name,()=>{tab=name;render();});b.setAttribute('aria-pressed',String(tab===name));tabs.append(b);}
  const list=$('workspace-tool-list'),bar=$('workspace-favourites'),query=$('workspace-tool-search').value.toLowerCase().trim();list.replaceChildren();bar.replaceChildren();if(floating)bar.append(grip);bar.append(dockToggle);
  const selected=tools.filter(t=>(query||tab==='Tools'||tab===t[2]||tab==='Favourites'&&favourites.includes(t[0]))&&(!query||t[1].toLowerCase().includes(query)));
  for(const group of [...new Set(selected.map(t=>t[2]))]){const h=document.createElement('h3');h.textContent={Lines:'Trend line tools',Positions:'Forecasting and measurement tools',Shapes:'Geometric shapes',Text:'Text and notes'}[group]||group;list.append(h);const grid=document.createElement('div');grid.className='workspace-tool-grid';list.append(grid);
   for(const [id,name] of selected.filter(t=>t[2]===group)){const tile=document.createElement('div');tile.className='workspace-tool-tile';const choose=button(name,()=>pick(id),id);choose.dataset.tool=id;const label=document.createElement('span');label.textContent=name;choose.append(label);const star=button(`${favourites.includes(id)?'Remove':'Add'} ${name} ${favourites.includes(id)?'from':'to'} favourites`,()=>{favourites=favourites.includes(id)?favourites.filter(x=>x!==id):[...favourites,id];save();render();});star.className='workspace-star';star.textContent=favourites.includes(id)?'★':'☆';star.setAttribute('aria-pressed',String(favourites.includes(id)));tile.append(choose,star);grid.append(tile);}
  }
  if(!selected.length){const p=document.createElement('p');p.className='workspace-empty';p.textContent=query?'No matching drawing tools.':'Star tools in the Tools tab to pin them here.';list.append(p);}
  for(const id of favourites){const name=tools.find(t=>t[0]===id)[1],b=button(name,()=>pick(id),id);b.dataset.tool=id;bar.append(b);}bar.hidden=!showFav||!favourites.length;bar.classList.toggle('vertical',vertical);bar.classList.toggle('compact',!dockExpanded);show.setAttribute('aria-pressed',String(showFav));direction.textContent=vertical?'Vertical ›':'Horizontal ›';sync();if(floating)requestAnimationFrame(positionDock);
 }
 $('workspace-tools-close').onclick=()=>{details.open=false;summary.focus();};$('workspace-tool-search').oninput=render;
 details.addEventListener('toggle',()=>{panel.classList.toggle('workspace-sheet-open',details.open);if(details.open){render();$('workspace-tools-close').focus({preventScroll:true});}});
 const times=$('workspace-timeframes'),tfOptions=[...$('chart-timeframe').options].map(opt=>{const label={H1:'1h',H2:'2h',H3:'3h',H4:'4h',D:'1D',W:'1W'}[opt.value]||opt.text;const value=opt.value;opt.value=value;opt.text=label;return {value,label};});
 const defaultTfs=['H1','H2','H3','H4','D','W'];
 let tfUser=null,tfFavourites=[...defaultTfs];
 const tfKey=()=>tfUser===null?null:'slk.replay.timeframes.v1.'+tfUser;
 const tfSheet=document.createElement('dialog');tfSheet.id='workspace-tf-sheet';tfSheet.setAttribute('aria-label','Timeframes');
 const tfHeading=document.createElement('h3');tfHeading.textContent='Timeframes';
 const tfHelp=document.createElement('p');tfHelp.textContent='Star your favourites to show them in the top row.';
 const tfList=document.createElement('div');tfList.className='workspace-tf-list';
 tfSheet.append(tfHeading,button('Close timeframes',()=>tfSheet.close(),'close'),tfHelp,tfList);panel.append(tfSheet);
 tfSheet.addEventListener('click',e=>{if(e.target===tfSheet){const r=tfSheet.getBoundingClientRect();if(e.clientY<r.top||e.clientY>r.bottom||e.clientX<r.left||e.clientX>r.right)tfSheet.close();}});
 const chooseTf=value=>{$('chart-timeframe').value=value;$('chart-timeframe').dispatchEvent(new Event('change',{bubbles:true}));tfSheet.close();sync();};
 function renderTfList(){
   tfList.replaceChildren();
   let previousGroup='';
   for(const opt of tfOptions){
     const group=opt.value==='MN'?'Months':opt.value.startsWith('M')?'Minutes':opt.value.startsWith('H')?'Hours':opt.value==='D'?'Days':'Weeks';
     if(group!==previousGroup){const heading=document.createElement('h4');heading.textContent=group;tfList.append(heading);previousGroup=group;}
     const row=document.createElement('div');row.className='workspace-tf-row';
     const choose=button(opt.label,()=>chooseTf(opt.value));choose.setAttribute('aria-pressed',String($('chart-timeframe').value===opt.value));
     const star=button('Favourite '+opt.label,()=>{tfFavourites=tfFavourites.includes(opt.value)?tfFavourites.filter(v=>v!==opt.value):[...tfFavourites,opt.value];try{if(tfKey())localStorage.setItem(tfKey(),JSON.stringify(tfFavourites));}catch{}renderTimeframes();renderTfList();});
     star.textContent=tfFavourites.includes(opt.value)?'★':'☆';star.setAttribute('aria-pressed',String(tfFavourites.includes(opt.value)));star.disabled=tfUser===null;
     row.append(choose,star);tfList.append(row);
   }
 }
 const openTf=()=>{renderTfList();tfSheet.showModal();};
 const tfBottom=button('Timeframes',openTf);tfBottom.id='workspace-tf-open';$('chart-timeframe').hidden=true;$('chart-timeframe').after(tfBottom);
 function renderTimeframes(){
   times.querySelectorAll('[data-tf],.workspace-all-tf').forEach(el=>el.remove());
   const fragment=document.createDocumentFragment();
   for(const opt of tfOptions.filter(o=>tfFavourites.includes(o.value))){const b=button(opt.label,()=>chooseTf(opt.value));b.dataset.tf=opt.value;fragment.append(b);}
   const more=button('All timeframes',openTf);more.textContent='＋';more.className='workspace-all-tf';fragment.append(more);
   times.prepend(fragment);sync();
 }
 document.addEventListener('replay-user',e=>{tfUser=e.detail??null;tfFavourites=[...defaultTfs];try{const saved=JSON.parse(localStorage.getItem(tfKey()));if(Array.isArray(saved))tfFavourites=[...new Set(saved.filter(v=>tfOptions.some(o=>o.value===v)))];}catch{}renderTimeframes();});
 const syncTfLabel=()=>{tfBottom.textContent=(tfOptions.find(o=>o.value===$('chart-timeframe').value)?.label||'TF')+' ▾';};
 $('chart-timeframe').addEventListener('change',syncTfLabel);new MutationObserver(syncTfLabel).observe($('replay-caption'),{childList:true,subtree:true});document.addEventListener('replay-timeframe-restored',syncTfLabel);
 renderTimeframes();syncTfLabel();
 const chartStyle=document.createElement('select');chartStyle.id='workspace-chart-style';chartStyle.setAttribute('aria-label','Chart type');chartStyle.title='Chart type';
 chartStyle.add(new Option('Candles','candles'));chartStyle.add(new Option('Line','line'));
 try{chartStyle.value=localStorage.getItem('slk.replay.chartStyle')==='line'?'line':'candles';}catch{}
 chartStyle.onchange=()=>{try{localStorage.setItem('slk.replay.chartStyle',chartStyle.value);}catch{}document.dispatchEvent(new CustomEvent('replay-chart-style',{detail:chartStyle.value}));};times.append(chartStyle);
 const controls=panel.querySelector('.replay-playback');for(const [id,name,glyph] of [['chart-select-start','Choose replay start','reset'],['replay-reset','Restart replay','replay'],['replay-next','Next candle','next']]){const b=$(id);b.innerHTML=icon(glyph);b.title=name;b.setAttribute('aria-label',name);}
 const play=$('replay-play');function playIcon(){const paused=play.textContent==='Pause';play.setAttribute('aria-label',paused?'Pause replay':'Play replay');play.dataset.paused=String(paused);}new MutationObserver(playIcon).observe(play,{childList:true});playIcon();
 const closePlayback=button('Hide replay controls',()=>{if(play.textContent==='Pause')play.click();controls.hidden=true;},'close');controls.append(closePlayback);
 document.addEventListener('replay-timeframe-restored',sync);
 $('chart-tool').addEventListener('change',updateHelp);new MutationObserver(sync).observe($('replay-caption'),{childList:true,subtree:true});
 panel.addEventListener('keydown',e=>{if(e.key==='Escape'&&details.open){e.preventDefault();e.stopPropagation();$('workspace-tools-close').click();}},true);
 render();updateHelp();
})();
