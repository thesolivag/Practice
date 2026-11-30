/* Broker demo evidence only; reviews never amend orders. */
window.DemoReview=(()=>{
 let api,root,chart,series,generation=0;
 const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
 const button=(text,fn)=>{const b=el('button',text);b.type='button';b.onclick=()=>Promise.resolve().then(fn).catch(e=>{root.querySelector('[data-status]').textContent=e.message;});return b;};
 async function open(fn){api=fn;root=document.getElementById('demo-review-root');await catalog();}
 async function catalog(){const gen=++generation;if(chart){chart.remove();chart=null;}root.replaceChildren(el('p','Demo execution review. Original levels are preserved. Suggested changes are notes, not broker amendments.'));
  const status=el('p','Loading…');status.dataset.status='';root.append(status);
  const data=await api('/api/demo-review/trades');if(gen!==generation)return;status.textContent=data.notice+' Demo engine: '+(data.execution?.demo_execution_enabled||'off')+'; risk '+(data.execution?.risk_pct||'not configured')+'%; max open/pending '+(data.execution?.demo_max_open||'1')+'; kill switch '+(data.execution?.kill_switch||'off')+'.';
  root.append(button('Refresh trades',catalog));
  if(!data.trades.length){root.append(el('p','No imported demo trades yet. This does not mean a demo order has been placed.'));return;}
  const select=el('select');data.trades.forEach(t=>select.add(new Option(`${t.pair} ${t.side} · ${t.timeframe} · ${t.opened_at}`,t.id)));
  select.onchange=()=>show(select.value).catch(e=>status.textContent=e.message);root.append(select,el('div'));root.lastChild.id='demo-trade-detail';await show(select.value);
 }
 async function show(id){const gen=++generation;const data=await api('/api/demo-review/trades/'+id);if(gen!==generation)return;
  const t=data.trade,d=document.getElementById('demo-trade-detail');if(chart){chart.remove();chart=null;}d.replaceChildren();
  d.append(el('h3',`${t.pair} ${t.side} — ${t.model}`),el('p',`Original entry ${t.entry} · SL ${t.stop} · TP ${t.target}`),el('p',`Model revision: ${t.model_version}. Broker position: ${t.broker_position_id}. Original execution snapshot.`),el('p',`Stop reason: ${t.stop_reason||'Not recorded'}; candle: ${t.stop_candle_time||'Not recorded'}`));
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
