const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync(require('path').join(__dirname,'../webapp/static/app.js'),'utf8');
const code=source.slice(source.indexOf('  let replayBufferState='),source.indexOf('  function lockScreen()'));
(async()=>{
 let requests=0,steps=0,renders=[];
 const ctx={replayState:{cursor:'c0',clock:0,pair:'EURUSD',timeframe:'H1'},replayProvider:'ctrader',replayGeneration:1,
  chartStatus(){},stopReplay(){},renderReplay(data){ctx.replayState=data;renders.push(data);},
  async api(url){if(url.endsWith('/step')){steps++;throw Error('Unexpected per-candle request');}
   requests++;await new Promise(r=>setTimeout(r,20));
   return {available:true,pair:'EURUSD',timeframe:'H1',provider:'ctrader',clock:24,cursor:'c24',finished:false,
    bars:Array.from({length:24},(_,i)=>({time:i,end:i+1})),
    frames:Array.from({length:24},(_,i)=>({clock:i+1,cursor:'c'+(i+1),finished:false}))};}};
 vm.createContext(ctx);vm.runInContext(code,ctx);
 await vm.runInContext('prefetchReplay()',ctx);
 for(let i=0;i<10;i++)await vm.runInContext('stepReplay()',ctx);
 assert.equal(requests,1);assert.equal(steps,0);assert.equal(renders.length,10);
 renders.forEach((d,i)=>{assert.equal(d.clock,i+1);assert.equal(d.bars.length,i+1);assert(d.bars.every(b=>b.end<=d.clock));});
 assert.equal(ctx.replayState.cursor,'c10');
 ctx.replayGeneration++;ctx.replayState={cursor:'new',clock:100,pair:'EURUSD',timeframe:'H1'};
 const pending=vm.runInContext('prefetchReplay()',ctx);
 ctx.replayGeneration++;await pending;
 assert.equal(ctx.replayState.clock,100);
 console.log('Buffered local steps: one request for ten candles, no future bars, stale generation ignored.');
})().catch(e=>{console.error(e);process.exit(1)});
