/* Shared appearance and fullscreen shell for review charts. */
window.SLKChartTheme={
 options:{layout:{background:{color:'#10141f'},textColor:'#c5c9d3'},grid:{vertLines:{color:'#2a2e3960',style:2},horzLines:{color:'#2a2e3960',style:2}},rightPriceScale:{borderColor:'#242938'},timeScale:{borderColor:'#242938',timeVisible:true,secondsVisible:false}},
 candles:{upColor:'#26a69a',downColor:'#ef5350',wickUpColor:'#26a69a',wickDownColor:'#ef5350',borderVisible:false},
 mount(box,area,chart){
  box.querySelector('.shared-chart-controls')?.remove();
  box.classList.add('shared-chart-shell');area.classList.add('shared-chart-area');const controls=document.createElement('div');controls.className='shared-chart-controls';
  const full=document.createElement('button');full.type='button';full.textContent=box.classList.contains('shared-chart-full')?'Exit full screen':'Full screen';full.onclick=()=>{const on=box.classList.toggle('shared-chart-full');full.textContent=on?'Exit full screen':'Full screen';full.setAttribute('aria-pressed',String(on));requestAnimationFrame(()=>chart.resize(area.clientWidth,area.clientHeight));};controls.append(full);
  for(const [name,fn] of [['Fit chart',()=>chart.timeScale().fitContent()],['Zoom +',()=>zoom(.7)],['Zoom −',()=>zoom(1.4)]]){const b=document.createElement('button');b.type='button';b.textContent=name;b.onclick=fn;controls.append(b);}box.append(controls);
  function zoom(f){const scale=chart.timeScale(),r=scale.getVisibleLogicalRange();if(r){const mid=(r.from+r.to)/2,half=(r.to-r.from)*f/2;scale.setVisibleLogicalRange({from:mid-half,to:mid+half});}}
  box.onkeydown=e=>{if(e.key==='Escape'&&box.classList.contains('shared-chart-full')){e.preventDefault();e.stopPropagation();full.click();}};
 }
};
