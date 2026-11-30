/* Replay workspace controls. Drawing/replay behaviour stays in app.js. */
(() => {
  const $=id=>document.getElementById(id), panel=$('replay-panel');
  if(!panel)return;
  const tools=[['cursor','Select / move','Navigation'],['line','Horizontal line','Lines'],['vertical','Vertical line','Lines'],['trend','Trend line','Lines'],['rectangle','Rectangle / zone','Shapes'],['fib','Fibonacci · premium / discount','Fibonacci'],['long','Long position · risk / reward','Positions'],['short','Short position · risk / reward','Positions'],['text','Text note','Notes']];
  const key='slk.replay.favourites.v1';let favourites=['line','trend','long','fib'];
  try{const saved=JSON.parse(localStorage.getItem(key));if(Array.isArray(saved))favourites=[...new Set(saved.filter(x=>tools.some(t=>t[0]===x)))];}catch{}
  const button=(text,fn)=>{const b=document.createElement('button');b.type='button';b.textContent=text;b.onclick=fn;return b;};
  function pick(kind){$('chart-tool').value=kind;$('chart-tool').dispatchEvent(new Event('change',{bubbles:true}));if(kind!=='text')$('chart-tools-panel').open=false;sync();}
  function sync(){panel.querySelectorAll('[data-tool]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tool===$('chart-tool').value)));panel.querySelectorAll('[data-tf]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tf===$('chart-timeframe').value)));}
  function render(){
    const list=$('workspace-tool-list'),bar=$('workspace-favourites');list.replaceChildren();bar.replaceChildren();
    for(const group of [...new Set(tools.map(t=>t[2]))]){
      const heading=document.createElement('h3');heading.textContent=group;list.append(heading);
      for(const [id,name,g] of tools.filter(t=>t[2]===group)){
        const row=document.createElement('div');row.className='workspace-tool-row';
        const choose=button(name,()=>pick(id));choose.dataset.tool=id;
        const star=button(favourites.includes(id)?'★':'☆',()=>{favourites=favourites.includes(id)?favourites.filter(x=>x!==id):[...favourites,id];try{localStorage.setItem(key,JSON.stringify(favourites));}catch{}render();});
        star.setAttribute('aria-label',`${favourites.includes(id)?'Remove':'Add'} ${name} ${favourites.includes(id)?'from':'to'} favourites`);star.setAttribute('aria-pressed',String(favourites.includes(id)));row.append(choose,star);list.append(row);
      }
    }
    for(const id of favourites){const name=tools.find(t=>t[0]===id)[1],b=button(name.split(' · ')[0],()=>pick(id));b.dataset.tool=id;b.title=name;bar.append(b);}
    if(!favourites.length){const tip=document.createElement('span');tip.textContent='Star tools in Drawing tools to pin them here.';bar.append(tip);}
    sync();
    $('workspace-tool-search').dispatchEvent(new Event('input'));
  }
  $('workspace-tools-close').onclick=()=>{$('chart-tools-panel').open=false;$('chart-tools-panel').querySelector('summary').focus();};
  const times=$('workspace-timeframes');
  for(const opt of $('chart-timeframe').options){const b=button(opt.text,()=>{$('chart-timeframe').value=opt.value;$('chart-timeframe').dispatchEvent(new Event('change',{bubbles:true}));sync();});b.dataset.tf=opt.value;times.append(b);}
  $('chart-tool').addEventListener('change',sync);
  new MutationObserver(sync).observe($('chart-help'),{childList:true,subtree:true});
  new MutationObserver(sync).observe($('replay-caption'),{childList:true,subtree:true});
  $('chart-tools-panel').addEventListener('toggle',()=>{if($('chart-tools-panel').open)$('workspace-tools-close').focus({preventScroll:true});});
  $('workspace-tool-search').oninput=e=>{const query=e.target.value.trim().toLowerCase();$('workspace-tool-list').querySelectorAll('.workspace-tool-row').forEach(row=>row.hidden=!row.textContent.toLowerCase().includes(query));};
  panel.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('chart-tools-panel').open){e.preventDefault();e.stopPropagation();$('workspace-tools-close').click();}},true);
  render();
})();
