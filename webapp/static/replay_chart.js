/* SLK replay viewport. Lightweight Charts 5.0.8; see vendor LICENSE and NOTICE. */
(() => {
  const hostWidth=el=>el.clientWidth;
  class ReplayViewport {
    constructor(host, overlay, options) {
      this.overlay=overlay; this.options=options; this.bars=[]; this.key=null;
      const css=getComputedStyle(host.closest('#replay-panel')||host), color=k=>css.getPropertyValue(k).trim();
      // Standalone shows Solivag branding and the library notice in About; other views retain built-in credit.
      this.chart=LightweightCharts.createChart(host,{autoSize:true,layout:{background:{color:color('--bg')||'#fff'},textColor:color('--text')||'#222',attributionLogo:document.body.dataset.standalone!=='charts'},grid:{vertLines:{color:'#2a2e3960',style:2},horzLines:{color:'#2a2e3960',style:2}},rightPriceScale:{borderVisible:false,minimumWidth:42},timeScale:{timeVisible:true,secondsVisible:false,lockVisibleTimeRangeOnResize:true,rightOffset:5,borderVisible:false,tickMarkFormatter:(t,type)=>options.tick(t,type)},crosshair:{mode:LightweightCharts.CrosshairMode.Normal},localization:{timeFormatter:t=>options.format(t)},handleScroll:{mouseWheel:true,pressedMouseMove:true,horzTouchDrag:true,vertTouchDrag:true},handleScale:{axisPressedMouseMove:{time:true,price:true},mouseWheel:true,pinch:true}});
      this.series=this.chart.addSeries(LightweightCharts.CandlestickSeries,{upColor:'#26a69a',downColor:'#ef5350',wickUpColor:'#26a69a',wickDownColor:'#ef5350',borderVisible:false,priceFormat:{type:'price',precision:5,minMove:.00001}});
      this.candles=this.series;
      this.line=this.chart.addSeries(LightweightCharts.LineSeries,{color:'#568ee8',lineWidth:2,visible:false,priceFormat:{type:'price',precision:5,minMove:.00001}});
      this.style='candles';try{this.setStyle(localStorage.getItem('slk.replay.chartStyle'));}catch{}
      this.chart.timeScale().subscribeVisibleLogicalRangeChange(range=>{this.schedule();if(range&&range.from<12)options.older?.();});
      this.chart.subscribeCrosshairMove(param=>{
        const point=param.point,price=point?this.series.coordinateToPrice(point.y):null;
        if(this.enabled&&point&&point.x>=0&&point.y>=0&&
           point.x<host.clientWidth-this.chart.priceScale('right').width()&&
           point.y<host.clientHeight-this.chart.timeScale().height()&&Number.isFinite(price)){
          document.dispatchEvent(new CustomEvent('chart-price-point',{detail:{price,y:point.y}}));
        }else document.dispatchEvent(new Event('chart-price-clear'));
        const b=param.seriesData.get(this.series); if(b&&param.time)options.inspect(this.bars.find(bar=>bar.time===Number(param.time))||{...b,time:param.time});else if(this.bars.length)options.inspect(this.bars[this.bars.length-1]);});
      this.chart.subscribeClick(param=>{if(param.time)options.select?.(Number(param.time));});
      this.enabled=true;
      const stage=host.parentElement;
      let axisDrag=null;
      stage.addEventListener('pointerdown',event=>{
        if(!this.enabled||!event.isPrimary||event.button>0||event.target.closest('button,select,input,summary'))return;
        const b=host.getBoundingClientRect(),y=event.clientY-b.top,x=event.clientX-b.left,scale=this.chart.timeScale();
        if(y>=b.height-scale.height()&&x<b.width-this.chart.priceScale('right').width()){
          const range=scale.getVisibleLogicalRange();if(!range)return;
          axisDrag={id:event.pointerId,x:event.clientX,range};stage.setPointerCapture(event.pointerId);event.preventDefault();event.stopImmediatePropagation();
        }else if(x<b.width-this.chart.priceScale('right').width()){
          // Manual canvas movement must be able to move price as well as time.
          this.series.priceScale().applyOptions({autoScale:false});
        }
      },true);
      stage.addEventListener('pointermove',event=>{
        if(!axisDrag||axisDrag.id!==event.pointerId)return;
        event.preventDefault();event.stopImmediatePropagation();
        const r=axisDrag.range,factor=Math.exp((event.clientX-axisDrag.x)/180),span=Math.max(5,Math.min(10000,(r.to-r.from)*factor));
        this.chart.timeScale().setVisibleLogicalRange({from:r.to-span,to:r.to});this.schedule();
      },true);
      for(const name of ['pointerup','pointercancel'])stage.addEventListener(name,event=>{if(axisDrag&&axisDrag.id===event.pointerId){axisDrag=null;event.preventDefault();event.stopImmediatePropagation();}},true);
      this.resize=new ResizeObserver(()=>this.schedule());this.resize.observe(host);
    }
    schedule(){if(this.frame)return;this.frame=requestAnimationFrame(()=>{this.frame=null;this.options.draw();});}
    set(bars,key){
      const changed=key!==this.key, old=this.bars, range=this.chart.timeScale().getVisibleLogicalRange();
      const following=!range||range.to>=old.length-2, oldFirst=old[0]?.time;
      this.bars=bars;this.key=key;
      const samePrefix=!changed&&old.length<=bars.length&&old.every((b,i)=>i===old.length-1?b.time===bars[i].time:['time','open','high','low','close'].every(k=>b[k]===bars[i][k]));
      const candle=b=>({time:b.time,open:b.open,high:b.high,low:b.low,close:b.close});
      if(samePrefix){for(const b of bars.slice(Math.max(0,old.length-1))){this.candles.update(candle(b));this.line.update({time:b.time,value:b.close});}}
      else {this.candles.setData(bars.map(candle));this.line.setData(bars.map(b=>({time:b.time,value:b.close})));}
      if(changed){this.series.priceScale().applyOptions({autoScale:true});this.chart.timeScale().setVisibleLogicalRange({from:bars.length-Math.max(20,Math.min(bars.length+1,hostWidth(this.overlay)<600?55:100)),to:bars.length+4});}
      else if(range){const shift=oldFirst===undefined?0:Math.max(0,bars.findIndex(b=>b.time===oldFirst));this.chart.timeScale().setVisibleLogicalRange(following&&bars.length>old.length&&shift===0?{from:range.from+bars.length-old.length,to:range.to+bars.length-old.length}:{from:range.from+shift,to:range.to+shift});}
      this.schedule();
    }
    setPrecision(pair,tick){
      const precision=Number.isFinite(tick)&&tick>0?([0,1,2,3,4,5,6,7,8].find(n=>Math.abs(tick*10**n-Math.round(tick*10**n))<1e-8)??8):(/JPY$/.test(pair)?3:/^(XAU|XAG|US[0-9]|JP[0-9]|UK[0-9]|DE[0-9]|NAS|SPX|BTC|ETH|LTC|BCH)/.test(pair)?2:5);
      this.precision=precision;const priceFormat={type:"custom",formatter:p=>String(Number(Number(p).toFixed(precision))),precision,minMove:Number.isFinite(tick)&&tick>0?tick:10**-precision};
      this.candles.applyOptions({priceFormat});this.line.applyOptions({priceFormat});
    }
    setStyle(style){
      style=style==='line'?'line':'candles';
      const range=this.chart.timeScale().getVisibleLogicalRange();
      this.style=style;this.series=style==='line'?this.line:this.candles;
      this.candles.applyOptions({visible:style==='candles'});this.line.applyOptions({visible:style==='line'});
      if(range)this.chart.timeScale().setVisibleLogicalRange(range);
      this.schedule();
    }
    transform(){
      const scale=this.chart.timeScale(), bars=this.bars, canvas=this.overlay;
      canvas.width=Math.max(1,Math.round(canvas.clientWidth));canvas.height=Math.max(1,Math.round(canvas.clientHeight));
      const logicalTime=logical=>{if(!bars.length||logical===null)return NaN;const i=Math.floor(logical),j=Math.max(0,Math.min(bars.length-2,i));if(bars.length===1)return bars[0].time;return bars[j].time+(logical-j)*(bars[j+1].time-bars[j].time);};
      const x=time=>{const direct=scale.timeToCoordinate(time);if(direct!==null)return direct;if(!bars.length)return NaN;if(bars.length===1)return scale.logicalToCoordinate(0);let index=bars.findIndex(b=>b.time>=time);index=index<0?bars.length-1:Math.max(1,index);const first=bars[index-1],second=bars[index];return scale.logicalToCoordinate(index-1+(time-first.time)/(second.time-first.time));};
      return {x,y:p=>this.series.priceToCoordinate(p),price:y=>this.series.coordinateToPrice(y),time:x=>logicalTime(scale.coordinateToLogical(x)),w:canvas.width-this.chart.priceScale('right').width(),h:canvas.height-scale.height(),padding:0};
    }
    zoom(factor){const s=this.chart.timeScale(),r=s.getVisibleLogicalRange();if(r){const half=(r.to-r.from)*factor/2,m=(r.from+r.to)/2;s.setVisibleLogicalRange({from:m-half,to:m+half});}}
    pan(direction){const s=this.chart.timeScale(),r=s.getVisibleLogicalRange();if(r){const delta=(r.to-r.from)*direction/3;s.setVisibleLogicalRange({from:r.from+delta,to:r.to+delta});}}
    head(){this.chart.timeScale().scrollToRealTime();}
    fit(){this.series.priceScale().applyOptions({autoScale:true});this.chart.timeScale().fitContent();this.schedule();}
    interactions(enabled){this.enabled=enabled;this.chart.applyOptions({handleScroll:enabled?{mouseWheel:true,pressedMouseMove:true,horzTouchDrag:true,vertTouchDrag:true}:false,handleScale:enabled});}
    clear(){this.candles.setData([]);this.line.setData([]);this.bars=[];this.key=null;this.schedule();}
  }
  window.ReplayViewport=ReplayViewport;
})();
