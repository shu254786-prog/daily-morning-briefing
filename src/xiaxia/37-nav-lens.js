// 夏夏的AI灵感 · 第 37 期 · 04 磨砂透镜 · MIT
(()=>{
'use strict';
const spec={
  "id": 4,
  "key": "lens",
  "name": "磨砂透镜",
  "hint": "横拖磨砂透镜，放大镜下的图标。",
  "lead": 0.798,
  "start": 394,
  "end": 506,
  "fps": 60,
  "initial": 1,
  "draggable": true,
  "step": 224
};
const cfg={
  "colors": {
    "3": [
      "#2c436d",
      "#0b1331"
    ]
  },
  "halo": {
    "3": "#648efe"
  },
  "names": {
    "3": "磨砂透镜"
  },
  "values": {
    "3": [
      1,
      3,
      0,
      4
    ]
  },
  "dark": {
    "4": true
  },
  "sync": [
    [
      393.75,
      394
    ],
    [
      421.875,
      422
    ],
    [
      450.0,
      450
    ],
    [
      478.125,
      478
    ],
    [
      506.25,
      506
    ]
  ],
  "opener": "10 种底部导航 UI"
};
// 画布以 1440×1080 为单位。所有随机外观都来自整数下标，时间只来自帧号。
const W=1440,H=1080,X=720,Y=507,PI=Math.PI,TAU=2*PI,{sin,cos,min,max,abs,sqrt,exp,pow,round,floor,ceil}=Math;
const cn='"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif',num='"Helvetica Neue","Arial",sans-serif';
const ink='#191b2a',cream='#fffaf3',white='#ffffff',red='#ff315d',gold='#ffbe22',dark=cfg.dark;
const sat=t=>min(1,max(0,t)),mix=(a,b,t)=>a+(b-a)*t,intv=(a,b,t)=>sat((t-a)/(b-a)),sm=(a,b,t)=>{let u=intv(a,b,t);return u*u*(3-2*u)},ease=t=>sm(0,1,t);
const out=t=>1-(1-sat(t))**3,inside=t=>sat(t)**3,back=(t,j=1.5)=>{const u=sat(t)-1;return 1+u*u*((j+1)*u+j)};
const wave=(t,w=22,d=6)=>t<0?0:sin(w*t)*exp(-d*t),arrive=(t,w=21,d=8)=>t<0?0:1-exp(-d*t)*(cos(w*t)+d/w*sin(w*t));
const bump=(t,mid,lo,hi=lo)=>exp(-(((t-mid)/(t<mid?lo:hi))**2)),mod=(n,v)=>(n%v+v)%v;
function alpha(hex,a){return hex.slice(0,7)+round(255*sat(a)).toString(16).padStart(2,'0')}
function blend(h,k,u){let a=parseInt(h.slice(1,7),16),b=parseInt(k.slice(1,7),16);return '#'+[16,8,0].map(z=>round(mix((a>>z)&255,(b>>z)&255,sat(u))).toString(16).padStart(2,'0')).join('')}
function stops(g,cols){cols.forEach((v,i)=>Array.isArray(v)?g.addColorStop(v[0],v[1]):g.addColorStop(i/(cols.length-1),v));return g}
const lin=(c,x,y,a,b,...v)=>stops(c.createLinearGradient(x,y,a,b),v),vy=(c,y,Y,...v)=>lin(c,0,y,0,Y,...v),vx=(c,x,X,...v)=>lin(c,x,0,X,0,...v),rad=(c,x,y,r,...v)=>stops(c.createRadialGradient(x,y,0,x,y,max(.001,r)),v);
function place(c,x,y,s=1,r=0,sy=s){c.save();c.translate(x,y);if(r)c.rotate(r);c.scale(s,sy)}
function group(c,x,y,s,r,fn,sy=s){if(abs(s)<.0001||abs(sy)<.0001)return;place(c,x,y,s,r,sy);fn();c.restore()}
function op(c,a,fn){if(a<=.001)return;c.save();c.globalAlpha*=sat(a);fn();c.restore()}
// 以分层笔触近似环境光的软边。轮廓和柔化半径固定，不受浏览器模糊缓存的读回次序影响。
let softLayer=null;
function shade(c,x,y,blur,col,fn){
 const a=col.length===9?parseInt(col.slice(-2),16)/255:1;
 c.save();c.translate(x,y);softLayer={b:blur,a:a,col:col.slice(0,7)};fn();softLayer=null;c.restore();fn()
}
function paint(c,f,k,w=1){
 if(softLayer){
   const {b,a,col}=softLayer;
   c.save();let orig=c.globalAlpha;
   c.fillStyle=col;c.strokeStyle=col;c.lineJoin='round';c.lineCap='round';
   if(f){c.globalAlpha=orig*a*.68;c.fill()}
   const steps=f?20:18;
   for(let j=0;j<steps;j++){
     const u=(j+.5)/steps,edge=2.6*u,weight=exp(-edge*edge*.5);
     c.lineWidth=max(.3,(k?w:0)+b*edge);
     c.globalAlpha=orig*min(1,a*(f?1.27:1.5)*weight/steps);
     c.stroke()
   }
   c.restore();return
 }
 if(f){c.fillStyle=f;c.fill()}if(k&&w>0){c.lineWidth=w;c.strokeStyle=k;c.stroke()}
}
function rect(c,x,y,w,h,r,f,k,l=1){if(w<=0||h<=0)return;c.beginPath();c.roundRect(x,y,w,h,r);paint(c,f,k,l)}
function ellipse(c,x,y,rx,ry,f,k,w=1,a=0){if(rx<=0||ry<=0)return;c.beginPath();c.ellipse(x,y,rx,ry,a,0,TAU);paint(c,f,k,w)}
function dot(c,x,y,r,f,k,w=1){ellipse(c,x,y,r,r,f,k,w)}
function stroke(c,x,y,x1,y1,col,w){c.beginPath();c.moveTo(x,y);c.lineTo(x1,y1);paint(c,null,col,w)}
function poly(c,ps,f,k,w=1){c.beginPath();c.moveTo(...ps[0]);for(let j=1;j<ps.length;j++)c.lineTo(...ps[j]);c.closePath();paint(c,f,k,w)}
function glow(c,x,y,w,h,col,a=1,r=0){if(w<1||h<1||a<.002)return;place(c,x,y,w,r,h);c.fillStyle=rad(c,0,0,1,alpha(col,a),alpha(col,a*.53),alpha(col,a*.135),alpha(col,0));c.fillRect(-1,-1,2,2);c.restore()}
function clip(c,x,y,w,h,r,fn){c.save();c.beginPath();c.roundRect(x,y,w,h,r);c.clip();fn();c.restore()}
function txt(c,text,x,y,sz,color,weight=640,font=cn,align='center',kern=0){c.save();c.font=weight+' '+sz+'px '+font;c.textAlign=align;c.textBaseline='middle';c.fillStyle=color;if(kern)c.letterSpacing=kern+'px';c.fillText(String(text),x,y);c.restore()}

// 四比三控件舞台。状态只依赖播放帧，供成片和独立展示共用。
const shots=[],pulseT=60/128,beat=pulseT;
const hue=(a,b,t)=>blend(a,b,sat(t)),sqr=n=>n*n;
function arc(c,x,y,r,a,b,k,w){if(r<=0||b<=a||w<=0)return;c.beginPath();c.arc(x,y,r,a,b);paint(c,null,k,w)}
function path(c,d,f,k,w=1){const p=new Path2D(d);if(f){c.fillStyle=f;c.fill(p)}if(k){c.strokeStyle=k;c.lineWidth=w;c.stroke(p)}}
function dropShadow(c,x,y,rx,ry,a=.3,col='#160d32'){glow(c,x,y,rx,ry,col,a);glow(c,x,y-3,rx*.64,ry*.36,col,a*.61)}

// 聚光、折射、层级统一用 1440 的设计坐标，缩小成总览时仍按实际大小走样。
const black='#151619',graphite='#25262a',ice='#f6f6f7',serif='"Baskerville","Georgia","Times New Roman",serif';
function base(c,i,t){
 const [a,b]=cfg.colors[i-1],o=cfg.halo[i-1],k=sin(.91*t+1.82*i);
 rect(c,-2,-2,W+4,H+4,0,lin(c,140+50*k,54,1270,1170,a,b));
 glow(c,X+247*sin(t*1.8+i),414+74*cos(t+2*i),891,557,o,dark[i]?.12:.135,.24*k);
 glow(c,216+36*k,-184,804,707,white,dark[i]?.037:.17);
}
function titleType(c,t,fg){
 const b=t/pulseT,fade=sm(3.24,3.96,b),n=sm(.47,1,b)+sm(1.5,2,b)+sm(2.48,3,b);
 const hit=wave(b-1,17,7)*.027+wave(b-2,17,7)*.04+wave(b-3,17,7)*.047;
 op(c,1-fade,()=>group(c,X,130-48*fade,.95+.031*n+hit,0,()=>{
   txt(c,cfg.opener,0,0,93,fg,680,cn,'center',.3)
 }))
}
function label(c,i,t){
 const fg=dark[i]?white:'#191a1e',k=cfg.names[i-1],d=cfg.dark[i]?'#ffffff72':'#17191f5a';
 const b=t/pulseT,settle=sm(.03,.45,b);
 const w=70*k.length+133;
 group(c,X,936+10*(1-settle),1,0,()=>{
  txt(c,String(i).padStart(2,'0'),-w/2+37,0,65,fg,520,num,'center',-.6);
  stroke(c,-w/2+100,-27,-w/2+100,27,d,3.6);
  txt(c,k,-w/2+132,-1,69,fg,605,cn,'left',1.35)
 });
 if(i===1)titleType(c,t,fg)
}
function show(i,fn){
 shots[i]=(c,t,p={})=>{
  const b=t/pulseT,tiny=p.mini||p.live;
  const warm=i===1&&!tiny?(.81+.046*sm(.48,1,b)+.046*sm(1.5,2,b)+.049*sm(2.45,3,b)+.049*sm(3.57,4,b)+.059*wave(b-4,12,4.3)):1;
  const dolly=tiny?1:1+.014*sin(1.16*b-.33)*sin(sm(0,.96,b)*PI/2)+.008*sin(.77*b);
  group(c,X,Y+(tiny?0:2.6*sin(1.36*b)),warm*dolly,0,()=>fn(c,b,t,p))
 }
}
// 手势曲线以触底时刻作锚点。实时操作与分镜共用数值、速度、位移、触压和余振。
function state(i,b,p,lead=.48,delay=0){
 if(p.live)return p.live;
 if(i>1&&b<1)lead=min(lead,.57);
 const vals=cfg.values[i-1],n=vals.length-1;
 let k=min(n,max(1,floor(b+lead-delay))),f=k-1;
 const h=b-k-delay,t=intv(-lead,0,h),u=ease(t);
 const v=mix(vals[f],vals[k],u),step=vals[k]-vals[f],dir=Math.sign(step);
 const past=k>1&&h<-.37?h+1:h,hit=bump(past,0,.126,.096),ring=wave(past,13,5.6);
 return {v,delta:step,dir:past===h?dir:Math.sign(vals[f]-vals[f-1]),from:vals[f],to:vals[k],hit,ring,h:past,k,u,flow:sin(t*PI),speed:dir*sin(t*PI),tap:vals[past===h?k:k-1]}
}
function hot(z,n,eps=.84){return 1-sm(0,eps,abs(z-n))}
function focus(c,x,y,t,r,col,amp=1){
 if(t<-.19||t>.517)return;
 const fade=sm(-.19,-.02,t)*(1-sm(.02,.49,t))*amp,u=out(intv(-.032,.57,t));
 op(c,fade,()=>{dot(c,x,y,(.63+u*.81)*r,alpha(col,.078*(1-u)),alpha(col,.44*(1-u)),4.5-2*u)})
}
function lens(c,x,y,r,t,fill='#ffffff1a',amount=.9){
 const twist=.55*sin(t*2)+.38,cs=cos(twist)*r,sn=sin(twist)*r;
 dot(c,x,y,r,fill,lin(c,x-cs,y-sn,x+cs,y+sn,'#ffffffec','#ffffff33','#10131f4d','#ffffffcf','#ffffff4a','#ffffffeb'),5.6);
 dot(c,x,y,r-5,rad(c,x,y,r,alpha(white,0),alpha(white,0),[.78,alpha(white,.009)],[.91,alpha(white,.06*amount)],alpha(white,.51*amount)));
 arc(c,x,y,r-8,3.58+twist,4.66+twist,alpha(white,.76*amount),4);arc(c,x,y,r-10,.4+twist,1.19+twist,alpha(white,.46*amount),3.5)
}
function rrpath(c,points,r){
 const n=points.length;
 const mids=points.map(([x,y],i)=>{let [a,b]=points[(i+n-1)%n],[e,f]=points[(i+1)%n],d=max(.01,Math.hypot(a-x,b-y)),u=max(.01,Math.hypot(e-x,f-y)),l=min(typeof r==='function'?r(i):r,d*.47,u*.47);return [x+(a-x)/d*l,y+(b-y)/d*l,x,y,x+(e-x)/u*l,y+(f-y)/u*l]});
 c.beginPath();mids.forEach(([a,b,x,y,l,q],i)=>{if(!i)c.moveTo(a,b);else c.lineTo(a,b);c.quadraticCurveTo(x,y,l,q)});c.closePath()
}
// 五个入口用同一套几何线条。点中时屋檐抬起、指南针偏转、气泡接力、折角提起、头像轻点。
const sections=['首页','发现','消息','收藏','我的'];
function glyph(c,n,x,y,size,col,k=0,hit=0,time=0){
 group(c,x,y,size/100,0,()=>{
  const thick=7.7+1.5*k;
  if(n===0){
   const rise=6*k+6*hit;
   rrpath(c,[[-37,-8],[0,-39-rise],[37,-8],[37,35],[10,35],[10,8],[-10,8],[-10,35],[-37,35]],a=>a===1?9:a===3||a===8?13:5);paint(c,null,col,thick);
   if(k>.04)stroke(c,-3,34,3,34,alpha(col,k),thick*.78)
  }
  if(n===1){
   dot(c,0,0,39,null,col,thick);
   group(c,0,0,1,-.89+.37*k+.42*hit,()=>{
    rrpath(c,[[0,-28],[13,0],[0,28],[-13,0]],3.7);paint(c,col);
    dot(c,0,0,4.7,col)
   })
  }
  if(n===2){
   path(c,'M-18 -35H18Q40 -35 40 -13V7Q40 29 18 29H0L-21 42Q-26 44 -25 37L-24 28Q-40 25 -40 7V-14Q-40 -35 -18 -35Z',null,col,thick);
   for(let j=0;j<3;j++)dot(c,(j-1)*18,-2-6.1*hit*cos(j*1.31)-1.3*k*sin(time*8+j*2.31),4.6+.71*k,col)
  }
  if(n===3){
   const h=16-6*k+6*hit;
   rrpath(c,[[-31,-38],[31,-38],[31,40],[0,h],[-31,40]],j=>j===3?4:11);paint(c,null,col,thick);
   if(k>.01)stroke(c,-13*k,-17,13*k,-17,alpha(col,k),thick*.75)
  }
  if(n===4){
   dot(c,0,-18+5*hit,19,null,col,thick);
   path(c,'M-35 36C-35 19 -21 10 0 10C22 10 35 19 35 36Q35 39 31 39H-31Q-35 39 -35 36Z',null,col,thick)
  }
 })
}
function navState(n,b,p,w=.61){
 const s=state(n,b,p,w),first=s.firstIndex??round(s.from),last=round(s.to);
 function weight(j){if(s.weights)return s.weights[j];return (first===j?1-s.u:0)+(last===j?s.u:0)}
 function bounce(j){return s.tap===j?s.ring:0}
 return {...s,first,last,weight,bounce}
}
function navBase(c,x,y,w,h,r,dark=false){
 const a=dark?'#131519':'#ffffff',b=dark?'#212328':'#f6f7f8';
 dropShadow(c,x,y+h*.49+16,w*.62,h*.51,dark?.48:.16,dark?'#020406':'#1f2f4d');
 shade(c,0,10,19,dark?'#00000048':'#1f30541a',()=>rect(c,x-w/2,y-h/2,w,h,r,a));
 rect(c,x-w/2,y-h/2,w,h,r,vy(c,y-h/2,y+h/2,a,b),vy(c,y-h/2,y+h/2,alpha(white,dark?.26:.93),alpha(dark?white:black,.063)),2.7)
}


// 04 每次换页，磨砂后的光带跟手滑动。透镜内外分别取色，图标在光学中心停稳。
show(4,(c,b,t,p)=>{
 const s=navState(4,b,p,.798),x=(s.v-2)*224+11*s.dir*s.ring;
 if(!p.mini){
  const angle=-.27+.035*sin(t*2),drift=41*sin(t*1.73)+x*.09;
  group(c,drift,0,1,angle,()=>{
   glow(c,-230,-52,1242,368,'#579eff',.413);
   glow(c,207,117,846,245,'#8977fb',.397);
   for(let j of [0,1]){
    const k=j===0?1:-1;
    c.beginPath();c.moveTo(-1190,160*k);c.bezierCurveTo(-356,-119*k,132,275*k,1140,-158*k);c.lineTo(1160,k*890);c.lineTo(-1190,k*890);c.closePath();
    paint(c,vy(c,k*-132,k*328,alpha(j?'#8eb3ff':'#dcd3ff',.205),alpha('#9bc8fe',0)),alpha(white,.118),2)
   }
  })
 }
 const l=-601,top=-128;
 dropShadow(c,0,142,785,115,.282,'#010724');
 rect(c,l,top,1202,263,134,lin(c,-509,-107,489,143,'#c9eaff4f','#fafbff22','#6598fe3b','#dfddff50'),lin(c,-620,-84,603,99,'#effaffc8','#95a6e356','#ffffffd1','#cceeff6c','#ffffffb0'),3.4);
 rect(c,l+5,top+6,1192,250,126,null,vy(c,-130,132,'#ffffff47','#ffffff00','#ffffff44'),2);
 for(let j=0;j<5;j++){
  let xx=(j-2)*224,k=sm(129,194,abs(xx-x));
  op(c,j===round(s.v)?0:k,()=>glyph(c,j,xx,2,96,'#eff5ff',0,0,t))
 }
 const id=round(s.v);
 const w=116+22*s.flow;
 group(c,x,0,1-.052*s.hit+.044*s.ring,0,()=>{
  dot(c,3,11,118,'#01092a3a');
  group(c,0,0,w/116,0,()=>{
   dot(c,0,1,115,rad(c,-46,-39,174,'#f7ffff','#cfe6ff','#a6c9ff','#f2fbff'));
   lens(c,0,1,116,t,'#fffffc0a')
  },1-.065*s.flow);
  group(c,0,-2,1-.102*s.flow,-.094*s.speed,()=>{
    glyph(c,id,0,0,129,'#142d58',1,s.ring,t)
  });
  glow(c,-32,-91,56,9,white,.8,-.24)
 });
 focus(c,x,0,s.h,124,white,.72)
})

function actionTime(t){
 const f=t*60;
 for(let j=1;j<cfg.sync.length;j++){
  const [a,b]=cfg.sync[j-1],[d,e]=cfg.sync[j];
  if(f<=e)return (a+(f-b)*(d-a)/(e-b))/60
 }
 return t
}


// 独立控件用设计坐标做命中测试。同一画布切换款式时先卸载旧的监听器。
const registry=window.XiaxiaNav||(window.XiaxiaNav=Object.create(null));
const mark=Symbol.for('xiaxia.motion.nav.mount');
const id=spec.id, duration=(spec.end-spec.start)/60;
const clampIndex=value=>max(0,min(4,round(Number.isFinite(value)?value:spec.initial)));
const one=index=>sections.map((_,j)=>Number(index===j));
const timeOrigin=cfg.sync[0][0]/60;
const lastDemo=new WeakMap();
function viewport(canvas,options){
 const height=options.compact?600:H;
 const scale=min(canvas.width/W,canvas.height/height);
 return {scale,left:(canvas.width-scale*W)/2,top:(canvas.height-scale*height)/2-(options.compact?Y-300:0)*scale};
}
function drawFrame(canvas,t,options,live){
 const c=canvas.getContext('2d'),{scale,left,top}=viewport(canvas,options);
 if(!scale)return;
 c.save();
 try{
  c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,canvas.width,canvas.height);
  c.setTransform(scale,0,0,scale,left,top);
  c.lineJoin='round';c.lineCap='round';c.imageSmoothingQuality='high';
  if(!options.transparent)base(c,id,t);
  shots[id](c,t,live?{live}:{});
  if(options.labels&&!options.compact)label(c,id,t);
 }finally{c.restore()}
}
function demo(canvas,progress=0,options={}){
 const f=spec.start+sat(Number(progress)||0)*(spec.end-spec.start);
 const t=actionTime(f/60)-timeOrigin;
 // 保留当前演示位置，用户在运动中接手时从可见图标继续。
 const s=navState(id,t/pulseT,{},spec.lead);
 lastDemo.set(canvas,{v:s.v,to:s.u<.5?s.first:s.last,weights:sections.map((_,j)=>s.weight(j)),t});
 drawFrame(canvas,t,options,null);
}
function hitIndex(x,s){
 if(id===1){
  let left=-561;
  for(let j=0;j<5;j++){
   left+=186+192*s.weights[j];
   if(x<left)return j;
  }
  return 4;
 }
 if(id===6){
  let choice=0,nearest=Infinity;
  for(let j=0;j<5;j++){
   const d=cyclic(j-s.v-.073*s.dir*s.ring);
   const pos=railX(d)*(1-.37*s.flow*(1-sm(.5,1.37,abs(d))));
   if(abs(x-pos)<nearest){choice=j;nearest=abs(x-pos)}
  }
  return choice;
 }
 return clampIndex(x/spec.step+2);
}
function mount(canvas,options={}){
 if(!canvas||!canvas.getContext?.('2d'))throw new TypeError('需要一个可绘制的 canvas');
 if(canvas[mark])canvas[mark].destroy();
 const initial=clampIndex(options.initial??spec.initial);
 const reduce=options.reducedMotion??matchMedia('(prefers-reduced-motion: reduce)').matches;
 const saved=['role','aria-label','aria-valuemin','aria-valuemax','aria-valuenow','aria-valuetext','tabindex','data-index','data-target','data-value','data-status','data-effect','data-mode'];
 const prior=saved.map(k=>[k,canvas.getAttribute(k)]),oldTouch=canvas.style.touchAction;
 const listeners=[];
 function listen(target,name,fn){
  target.addEventListener(name,fn);
  listeners.push(()=>target.removeEventListener(name,fn));
 }
 const valueLabel=i=>sections[i];
 let current=initial,preview=initial,clock=0,active=false,destroyed=false,frame=0,last=null;
 let stateNow,motion=null,gesture=null;
 const fire=(name,...args)=>{if(!destroyed&&typeof options[name]==='function')options[name](...args)};
 function sync(){
  canvas.dataset.mode=active?'live':'demo';
  canvas.dataset.index=String(current);
  canvas.dataset.target=String(preview);
  canvas.dataset.status=gesture?'drag':motion?'moving':'ready';
  canvas.setAttribute('aria-valuenow',String(preview+1));
  canvas.setAttribute('aria-valuetext',valueLabel(preview));
  fire('onState',{index:current,value:preview,name:valueLabel(preview),active,dragging:!!gesture});
 }
 function rest(i,pose=null){
  motion=null;preview=i;
  stateNow={from:i,to:i,v:pose?.v??i,firstIndex:i,weights:pose?.weights||one(i),
    u:1,h:3,dir:0,delta:0,hit:0,ring:0,speed:0,flow:0,tap:i};
 }
 function paint(){
  if(!active||destroyed)return;
  canvas.dataset.value=String(round(stateNow.v*1000)/1000);
  drawFrame(canvas,clock,options,stateNow);
 }
 function stop(){
  if(frame)cancelAnimationFrame(frame);
  frame=0;last=null;
 }
 function queue(){
  if(active&&!destroyed&&!document.hidden&&!frame&&motion)frame=requestAnimationFrame(step);
 }
 function step(ms){
  frame=0;
  if(!active||!motion||destroyed)return;
  const dt=last===null?0:min(.064,max(0,(ms-last)/1000));
  last=ms;clock+=dt;
  const m=motion;
  m.elapsed+=dt;
  const a=sat(m.elapsed/m.length),u=ease(a),h=(m.elapsed-m.length)/pulseT;
  const moving=m.repeat?0:sin(PI*a);
  const weights=m.weights.map((v,j)=>mix(v,Number(m.index===j),u));
  const firstIndex=m.first;
  stateNow={v:mix(m.start,m.goal,u),from:m.start,to:m.goal,firstIndex,weights,
   dir:m.dir,delta:m.goal-m.start,tap:m.index,u,h,
   ring:wave(h,13,5.6),hit:bump(h,0,.119,.111),flow:moving,speed:m.dir*moving};
  if(!m.landed&&a>=1){
   m.landed=true;
   if(!gesture&&!m.silent)fire('onSound','land',m.index);
  }
  if(h>1.45){rest(m.index);last=null;sync()}
  paint();queue();
 }
 function travel(v,repeat=false,silent=false,fast=false){
  const from=stateNow,goal=id===6?from.v+cyclic(v-from.v):v;
  preview=v;
  if(reduce){
   rest(v);
   if(!silent&&!gesture)fire('onSound','land',v);
  }else{
   const same=repeat&&abs(goal-from.v)<.001;
   // 连点时保留当前每枚图标的实际权重，避免书签跳回或翻片重置。
   motion={index:v,start:from.v,goal,first:from.weights.indexOf(max(...from.weights)),
     weights:from.weights.slice(),elapsed:0,repeat:same,dir:Math.sign(goal-from.v),
     length:same?.059:fast?.108:.194+.032*abs(goal-from.v),silent,landed:false};
  }
  sync();paint();queue();
 }
 function reclaim(){
  if(!gesture)return;
  const pid=gesture.pid;gesture=null;
  if(canvas.hasPointerCapture?.(pid))canvas.releasePointerCapture(pid);
 }
 function cancel(){
  if(!gesture)return;
  reclaim();travel(current,true,true);
 }
 function activate(fromDemo=false){
  if(destroyed||active)return;
  active=true;
  const pose=fromDemo?lastDemo.get(canvas):null;
  if(pose){clock=pose.t;current=pose.to}
  rest(current,pose);
  if(pose&&!reduce&&abs(pose.v-current)>.0001)travel(current,false,true);
  else{if(reduce)rest(current);sync();paint()}
  fire('onActivate');
 }
 function deactivate(){
  if(destroyed)return;
  reclaim();active=false;stop();rest(current);sync();
 }
 function commit(v,source,force=false){
  if(destroyed)return;
  const before=current;
  current=v;
  if(force||preview!==v)travel(v,true);
  else{
   if(!motion||motion.landed)fire('onSound','land',v);
   sync();
  }
  const state={index:v,previous:before,name:sections[v],source};
  fire(v===before?'onReselect':'onChange',v,state);
 }
 function select(v,source='api'){
  if(destroyed||!Number.isInteger(v)||v<0||v>4)return false;
  reclaim();activate();fire('onSound','press',v);commit(v,source,true);return true;
 }
 function coords(e){
  const r=canvas.getBoundingClientRect(),box=viewport(canvas,options);
  return {x:((e.clientX-r.left)*canvas.width/r.width-box.left)/box.scale-X,
          y:((e.clientY-r.top)*canvas.height/r.height-box.top)/box.scale-Y};
 }
 function down(e){
  if(destroyed||e.isPrimary===false||e.button!==0||gesture)return;
  const p=coords(e);
  if(abs(p.x)>642||abs(p.y)>291)return;
  canvas.focus({preventScroll:true});
  activate(true);
  const v=hitIndex(p.x,stateNow);
  gesture={pid:e.pointerId,x:p.x,y:p.y,start:v,moved:false};
  canvas.setPointerCapture(e.pointerId);
  fire('onSound','press',v);travel(v,true);
 }
 function move(e){
  if(!gesture||e.pointerId!==gesture.pid||!spec.draggable)return;
  const p=coords(e);
  if(abs(p.x-gesture.x)<16&&!gesture.moved)return;
  gesture.moved=true;
  const v=hitIndex(p.x,stateNow);
  if(v!==preview){fire('onSound','slide',v);travel(v,false,false,true)}
 }
 function up(e){
  if(!gesture||e.pointerId!==gesture.pid)return;
  const p=coords(e);
  if(abs(p.y)>320||abs(p.x)>715||(!spec.draggable&&Math.hypot(p.x-gesture.x,p.y-gesture.y)>148)){cancel();return}
  const v=spec.draggable?hitIndex(p.x,stateNow):gesture.start;
  reclaim();commit(v,'pointer');
 }
 function key(e){
  if(e.altKey||e.ctrlKey||e.metaKey||destroyed)return;
  if(e.key==='Escape'){cancel();return}
  if(e.key==='r'||e.key==='R'){e.preventDefault();reset();return}
  if(!['ArrowLeft','ArrowDown','ArrowRight','ArrowUp','Home','End','Enter',' ','1','2','3','4','5'].includes(e.key))return;
  e.preventDefault();activate(true);
  const v=({'ArrowLeft':mod(current-1,5),'ArrowDown':mod(current-1,5),
   'ArrowUp':mod(current+1,5),'ArrowRight':mod(current+1,5),
   Home:0,End:4,Enter:current,' ':current})[e.key]??(Number(e.key)-1);
  select(v,'keyboard');
 }
 function reset(){
  if(destroyed)return;
  reclaim();stop();activate();clock=0;
  const old=current;
  current=initial;rest(current);sync();paint();
  if(old!==current)fire('onChange',current,{index:current,previous:old,name:valueLabel(current),source:'reset'});
 }
 function destroy(){
  if(destroyed)return;
  destroyed=true;active=false;reclaim();stop();
  listeners.forEach(remove=>remove());
  for(const [k,v]of prior){if(v==null)canvas.removeAttribute(k);else canvas.setAttribute(k,v)}
  canvas.style.touchAction=oldTouch;lastDemo.delete(canvas);delete canvas[mark];
 }
 canvas.tabIndex=0;canvas.style.touchAction='pan-y';
 canvas.dataset.effect=spec.key;
 canvas.setAttribute('role','slider');canvas.setAttribute('aria-label',spec.name+'，底部导航');
 canvas.setAttribute('aria-valuemin','1');canvas.setAttribute('aria-valuemax','5');
 listen(canvas,'pointerdown',down);listen(canvas,'pointermove',move);listen(canvas,'pointerup',up);
 for(const evt of ['pointercancel','lostpointercapture'])listen(canvas,evt,e=>{
  if(gesture?.pid===e.pointerId)cancel();
 });
 listen(canvas,'keydown',key);listen(window,'blur',cancel);
 listen(document,'visibilitychange',()=>{if(document.hidden){cancel();stop()}else queue()});
 rest(initial);
 const api={select,reset,activate,deactivate,destroy,redraw:paint,
   get active(){return active},get index(){return current},get name(){return valueLabel(current)}};
 canvas[mark]=api;
 if(options.active!==false)activate();
 return api;
}
registry[spec.key]=Object.freeze({mount,demo,draw:demo,duration,sections:Object.freeze(sections.slice()),spec:Object.freeze(spec)});

})();
