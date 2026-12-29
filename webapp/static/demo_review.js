/* Broker demo evidence only; reviews never amend orders. */
window.DemoReview=(()=>{
 let api,root,chart,series,generation=0;
 const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
 const button=(text,fn)=>{const b=el('button',text);b.type='button';b.onclick=()=>Promise.resolve().then(fn).catch(e=>{root.querySelector('[data-status]').textContent=e.message;});return b;};
 async function open(fn){api=fn;root=document.getElementById('demo-review-root');await catalog();}
 async function catalog(){const gen=++generation;if(chart){chart.remove();chart=null;}root.replaceChildren(el('p','Three strategy demo accounts, grouped by strategy and entry type. Original levels are preserved; reviews never amend broker orders.'));
  const status=el('p','Loading…');status.dataset.status='';root.append(status);
  const data=await api('/api/demo-review/trades');if(gen!==generation)return;
  const accounts=Object.values(data.execution?.strategy_accounts||{});
  const caps=[...new Set(accounts.map(a=>a.max_open==null?'no account order cap':String(a.max_open)+' open/pending'))];
  status.textContent=data.notice+' Demo engine: '+(data.execution?.demo_execution_enabled||'off')+'; risk '+(accounts.length?'1% per trade':(data.execution?.risk_pct||'not configured')+'%')+'; '+(accounts.length?caps.join(' / '):(data.execution?.demo_max_open||'1')+' open/pending')+'; kill switch '+(data.execution?.kill_switch||'off')+'.';
  root.append(button('Refresh trades',catalog));
  if(!data.trades.length){root.append(el('p','No imported demo trades yet. This does not mean a demo order has been placed.'));return;}
  const summary=el('div');for(const [model,c] of Object.entries(data.by_entry_type||{})){summary.append(el('p',`${model}: ${c.tp} TP · ${c.sl} SL · ${c.other} other · ${c.open} open · ${c.unknown} unknown`));}root.append(summary);
  const entryType=t=>`${t.strategy_account||'legacy'} / ${t.model||'unknown'}`;
  const filter=el('select');filter.add(new Option('All entry types',''));[...new Set(data.trades.map(entryType))].sort().forEach(m=>filter.add(new Option(m,m)));
  const select=el('select');const detail=el('div');detail.id='demo-trade-detail';root.append(filter,select,detail);
  function populate(preferred){const prior=preferred??select.value;select.replaceChildren();const rows=data.trades.filter(t=>!filter.value||entryType(t)===filter.value);for(const t of rows)select.add(new Option(`${t.pair} ${t.side} · ${t.timeframe} · ${t.outcome} · ${t.opened_at}`,t.id));if(!rows.length){detail.replaceChildren(el('p','No demo trades for this entry type yet.'));return;}if([...select.options].some(o=>o.value===prior))select.value=prior;return show(select.value).catch(e=>status.textContent=e.message);}
  filter.onchange=()=>populate();select.onchange=()=>show(select.value).catch(e=>status.textContent=e.message);await populate();
 }
 async function show(id){const gen=++generation;const data=await api('/api/demo-review/trades/'+id);if(gen!==generation)return;
  const t=data.trade,d=document.getElementById('demo-trade-detail');if(chart){chart.remove();chart=null;}d.replaceChildren();
  d.append(el('h3',`${t.pair} ${t.side} — ${t.strategy_account||'legacy'} / ${t.model}`),el('p',`Outcome: ${t.outcome||'UNKNOWN'}${t.outcome==='TP'?' · target reached':t.outcome==='SL'?' · stop reached':t.outcome==='OTHER'?' · closed away from frozen TP/SL':''}`),el('p',`Original entry ${t.entry} · SL ${t.stop} · TP ${t.target}`),el('p',`Model revision: ${t.model_version}. Broker position: ${t.broker_position_id}. Original execution snapshot.`),el('p',`Stop reason: ${t.stop_reason||'Not recorded'}; candle: ${t.stop_candle_time||'Not recorded'}`));
  d.append(el('p',t.latest?`Broker status: ${t.latest.status}; checked ${new Date(t.latest.checked_at*1000).toISOString()}${t.latest.gross_pnl!==undefined?' · Broker gross P&L '+t.latest.gross_pnl:''}`:'Awaiting broker reconciliation'));
  const tf=el('select');['H1','H2','H4','D'].forEach(x=>tf.add(new Option(x,x)));tf.value=['H1','H2','H4','D'].includes(t.timeframe)?t.timeframe:'H1';const frame=el('div');d.append(frame);frame.append(tf);
  const area=el('div');area.style.height='420px';frame.append(area);const note=el('p');frame.append(note);
  function draw(){if(chart)chart.remove();chart=null;const rows=(t.latest?.candles||t.candles)?.[tf.value];if(!Array.isArray(rows)||!rows.length){note.textContent='No captured candles for this timeframe. Original prices remain shown above.';return;}
   note.textContent='Captured chart context. Drag to inspect earlier candles; pinch or scroll to zoom.';
   chart=LightweightCharts.createChart(area,{height:420,autoSize:true,...SLKChartTheme.options});series=chart.addSeries(LightweightCharts.CandlestickSeries,SLKChartTheme.candles);SLKChartTheme.mount(frame,area,chart);series.setData(rows);
   for(const [k,title,color] of [['entry','Original entry','#2962ff'],['stop','Original SL','#ef5350'],['target','Original TP','#26a69a']])series.createPriceLine({price:t[k],title,color,lineWidth:2});
   const latest=data.reviews[data.reviews.length-1];if(latest)for(const [k,title] of [['proposed_entry','Suggested entry'],['proposed_stop','Suggested SL'],['proposed_target','Suggested TP']])if(latest[k])series.createPriceLine({price:latest[k],title,color:'#ff9800',lineStyle:2,lineWidth:2});chart.timeScale().fitContent();
  }tf.onchange=draw;draw();
  const form=el('form'),verdict=el('select');['uncertain','correct','incorrect'].forEach(x=>verdict.add(new Option(x,x)));form.append(el('label','Setup assessment '),verdict);
  const fields={};for(const [key,label] of [['proposed_entry','Suggested entry'],['proposed_stop','Suggested stop'],['proposed_target','Suggested target']]){const w=el('label',label+' '),i=el('input');i.type='number';i.step='any';i.min='0';fields[key]=i;w.append(i);form.append(w);}
  const notes=el('textarea');notes.maxLength=4000;notes.placeholder='What is correct or wrong? Identify the candle, level and reason for the adjustment.';form.append(notes);
  const submit=el('button','Save review');submit.type='submit';form.append(submit);form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;try{const body={verdict:verdict.value,notes:notes.value};for(const [key,i]of Object.entries(fields))body[key]=i.value===''?null:Number(i.value);await api(`/api/demo-review/trades/${id}/reviews`,{method:'POST',body:JSON.stringify(body)});await show(id);}catch(e){root.querySelector('[data-status]').textContent=e.message;}finally{submit.disabled=false;}};d.append(form,el('h4','Review history'));
  for(const r of data.reviews){d.append(el('p',`${new Date(r.created_at*1000).toISOString()} · ${r.verdict}: ${r.notes}\nSuggested entry ${r.proposed_entry??'—'}, SL ${r.proposed_stop??'—'}, TP ${r.proposed_target??'—'}`));}
 }
 return{open};
})();
