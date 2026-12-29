// MIT · Copyright (c) 2026 夏夏的AI灵感 · island-MIT.txt
// Required Notice: Copyright 2026 清晨方白晓 (Fang Baixiao in the morning)
// PolyForm Noncommercial 1.0.0 · DawnUI-LICENSE.txt
const Island = (() => {
const SPRING="cubic-bezier(.25,.85,.35,1.08)";
const quiet=matchMedia("(prefers-reduced-motion: reduce)");
function springEval(dt, stiffness = 280, damping = 22, mass = 1.0) {
    if (dt <= 0) return 0;
    const w0 = Math.sqrt(stiffness / mass);
    const zeta = damping / (2 * Math.sqrt(stiffness * mass));
    if (zeta < 1) {
      const wd = w0 * Math.sqrt(1 - zeta * zeta);
      const env = Math.exp(-zeta * w0 * dt);
      return 1 - env * (Math.cos(wd * dt) + (zeta * w0 / wd) * Math.sin(wd * dt));
    }
    const env = Math.exp(-w0 * dt);
    return 1 - env * (1 + w0 * dt);
  }


function stretch(el, L, R, dir, fast = .28, slow = .5, extra = '') {
  const e = 'cubic-bezier(.5,0,.2,1)';
  const lead = dir > 0 ? 'right' : 'left', trail = dir > 0 ? 'left' : 'right';
  el.style.transition = `${lead} ${fast}s ${e}, ${trail} ${slow}s ${SPRING} .08s${extra ? ', ' + extra : ''}`;
  el.style.left = L + 'px';
  el.style.right = R + 'px';
}
let d = 'M0 140 L0 8';
  for (let x = 0; x <= 232; x += 4) d += ` L${x} ${8 + 5 * Math.sin((x / 116) * Math.PI * 2)}`;
  d += ' L232 140 Z';
  const wave = cls => `<svg class="${cls}" viewBox="0 0 232 140" width="232" height="140"><path d="${d}" fill="currentColor"/></svg>`;

// ui-0322 双岛开合. Native buttons stay in place while the two banks resize.
// Keep old data-tab values for existing shortcuts and saved links.
const tabs = [
  [0,"私教","chat","home()"], [1,"广场","compass","discover()"],
  [4,"地图","map","mapLibrary()"], [2,"成长","bars","growth()"], [3,"我的","user","me()"]
];
function nav(current) {
  const buttons = tabs.map(([id,label,key,action]) =>
    `<button data-tab="${id}" aria-label="${label}" ${current===id?'class="on" aria-current="page"':''} onclick="${action}">
      ${icon(key,25)}<span>${label}</span></button>`).join("");
  return `<nav class="atlasNav" aria-label="主导航">${buttons}<i class="navBank left" aria-hidden="true"></i><i class="navBank right" aria-hidden="true"></i><i class="navOrb" aria-hidden="true"></i></nav>`;
}
function mount(previous, position) {
  const bar=app.querySelector(".atlasNav");
  if(!bar)return 0;
  const buttons=[...bar.querySelectorAll("button")];
  const end=buttons.findIndex(b=>b.classList.contains("on"));
  const start=buttons.findIndex(b=>b.dataset.tab===previous);
  const orb=bar.querySelector(".navOrb"),banks=bar.querySelectorAll(".navBank");
  const {min,max,abs,cos,PI}=Math;
  const sm=(a,b,t)=>{const u=min(1,max(0,(t-a)/(b-a)));return u*u*(3-2*u)};
  let last=-1,v=Number.isFinite(position)?position:start<0?end:start,frame,drag;
  // ui-0322 manual travel, seconds converted to ms. Preserve the visible pose on a retap.
  const duration=distance=>194+32*Math.abs(distance);
  function paint(position,flow=0,turn=1) {
    v=position;
    bar.dataset.position=String(v);
    const xx=j=>(j-2)*246;
    const left=-600,right=600,cx=xx(v),width=126+12*flow;
    const id=Math.round(v);
    function bank(l,r,el){
      const k=max(0,r-l);
      el.style.width=(k/12)+"%";
      el.style.opacity=sm(117,218,k);
    }
    bank(left,cx-width,banks[0]);bank(cx+width,right,banks[1]);
    buttons.forEach((button,j)=>{
      const x=xx(j),u=sm(width+30,width+96,abs(x-cx));
      button.firstElementChild.style.opacity=j===id?0:u;
    });
    if(id!==last){orb.innerHTML=icon(tabs[id][2],26);last=id;}
    orb.style.left=(50+cx/12)+"%";
    orb.style.transform=`translate(0,${-3-12*flow}px) scale(${1+.119*flow},${1-.073*flow})`;
    orb.firstElementChild.style.transform=`scaleX(${.032+.968*turn})`;
  }
  function settle(target) {
    cancelAnimationFrame(frame);
    if(quiet.matches || v===target){paint(target);return 0;}
    const from=v,t0=performance.now(),ms=duration(target-from);
    const move=now=>{
      if(!bar.isConnected)return;
      const t=min(1,max(0,(now-t0)/ms)),u=sm(0,1,t);
      const turn=abs(cos(PI*sm(.249,.745,u)));
      paint(from+(target-from)*u,Math.sin(t*PI),turn);
      if(t<1)frame=requestAnimationFrame(move);
    };
    move(t0);
    return ms;
  }
  const travel=settle(end);
  function release(e,cancel=false){
    if(!drag || drag.id!==e.pointerId)return;
    const moved=drag.moved;
    drag=null;
    if(!moved)return;
    const chosen=cancel?end:Math.round(v);
    settle(chosen);
    if(chosen!==end)buttons[chosen].click();
    // Ignore the compatibility click after a drag, never keyboard activation.
    const stop=event=>{
      if(event.detail){event.stopImmediatePropagation();event.preventDefault();}
    };
    bar.addEventListener("click",stop,true);
    setTimeout(()=>bar.removeEventListener("click",stop,true),260);
  }
  bar.addEventListener("pointerdown",e=>{
    if(e.isPrimary && e.button===0)drag={id:e.pointerId,x:e.clientX,moved:false};
  });
  bar.addEventListener("pointermove",e=>{
    if(drag?.id!==e.pointerId)return;
    if(!drag.moved && abs(e.clientX-drag.x)<8)return;
    drag.moved=true;
    bar.setPointerCapture(e.pointerId);
    cancelAnimationFrame(frame);
    const rect=bar.getBoundingClientRect();
    paint(min(4,max(0,2+((e.clientX-rect.left)/rect.width-.5)*1200/246)),quiet.matches?0:.68);
  });
  bar.addEventListener("pointerup",e=>release(e));
  bar.addEventListener("pointercancel",e=>release(e,true));
  bar.addEventListener("lostpointercapture",e=>{if(e.target===bar)release(e,true);});
  bar.addEventListener("pointerleave",e=>{if(!drag?.moved && e.pointerType==="mouse")drag=null;});
  bar.addEventListener("keydown",e=>{
    const dir=e.key==="ArrowRight"?1:e.key==="ArrowLeft"?-1:0;
    if(dir){e.preventDefault();buttons[(end+dir+5)%5].click();}
  });
  return travel;
}
function underline(container) {
  let line=container.querySelector(".ut-line");
  const chosen=container.querySelector('[aria-pressed=true]');
  if(!chosen || !container.clientWidth)return;
  const init=!line;
  if(init){
    line=document.createElement("i");
    line.className="ut-line";
    container.append(line);
    new ResizeObserver(()=>underline(container)).observe(container);
  }
  const L=chosen.offsetLeft+10;
  stretch(line,L,container.clientWidth-chosen.offsetLeft-chosen.offsetWidth+10,
    L>=line.offsetLeft?1:-1,.34,.58);
  if(init || quiet.matches)line.style.transition="none";
}
function tide(percent) {
  const level=Math.round(116*(1-percent/100))-8;
  return `<div class="tide" aria-hidden="true"><div class="tide-w" style="top:${level}px;opacity:${percent?1:0}">${wave('back')}${wave('')}</div><span>${percent}%</span></div>`;
}
function calendar(today) {
  const n=today.getDate(), yesterday=new Date(today);
  yesterday.setDate(n-1);
  return `<span class="fd-card" aria-hidden="true">${['top','bot','ft','fb'].map(cls=>
    `<div class="fd-${cls}"><span>${cls==='ft'&&!quiet.matches?yesterday.getDate():n}</span></div>`).join('')}</span>`;
}
function streak() {
  const dates=new Set(events.filter(e=>e.at).map(e=>dayKey(new Date(e.at*1000))));
  const cursor=new Date();
  if(!dates.has(dayKey(cursor)))cursor.setDate(cursor.getDate()-1);
  let n=0;
  while(dates.has(dayKey(cursor))){n++;cursor.setDate(cursor.getDate()-1);}
  return n?`<span class="sf-n"><svg width="22" height="26" viewBox="0 0 24 28" aria-hidden="true"><path fill="#fc743c" d="M12 1C15 9 3 10 3 18a9 9 0 0 0 18 0c0-4-2-7-4-9 0 3-2 4-2 4s3-6-3-12Z"/><path fill="#ffda85" d="M11 15c1 4-4 4-3 8a4 4 0 0 0 8-1c0-2-2-5-5-7Z"/></svg>连续 <b>${n}</b> 天</span>`:"";
}
function faces(coaches) {
  return `<span class="facePile" aria-hidden="true">${coaches.slice(0,4).map(c=>`<span>${portraitOf(c,36)}</span>`).join("")}</span>`;
}
function setup() {
  if(quiet.matches)return;
  const ftEl=$('.fd-ft'),fbEl=$('.fd-fb');
  if(ftEl && fbEl){
    ftEl.animate([{transform:'rotateX(0)'},{transform:'rotateX(-90deg)'}],{duration:330,easing:'ease-in',fill:'forwards'});
    fbEl.animate([{transform:'rotateX(90deg)'},{transform:'rotateX(-14deg)',offset:.7},{transform:'rotateX(0)'}],
      {duration:500,delay:330,easing:'ease-out',fill:'forwards'});
  }
  app.querySelectorAll('.facePile>span').forEach((e,i)=>e.animate(
    [{transform:'none'},{transform:'translateY(-7px)'},{transform:'none'}],
    {duration:510,delay:160+i*90,easing:'ease-out'}));
  const num=$('.sf-n b');
  if(num)num.animate([{transform:'translateY(6px)',opacity:0},{transform:'none',opacity:1}],{duration:460});
}
function bindSheet(panel){
  panel.querySelectorAll('.chatToggle').forEach(button=>{
    button.addEventListener('click',()=>{
      if(quiet.matches)return;
      const knob=button.querySelector('span');
      const on=button.getAttribute('aria-pressed')==="true";
      knob.getAnimations().forEach(a=>a.cancel());
      knob.animate(Array.from({length:31},(_,i)=>{
        const p=springEval(i/50);
        return {transform:`translateX(${20*(on?p:1-p)}px) scaleX(${1+.14*Math.sin(i*Math.PI/30)})`};
      }),{duration:600});
    });
  });
}

function copied(btn) {
  if(!btn?.isConnected)return;
  btn.innerHTML=icon("ok",19);
  if(!quiet.matches)btn.animate([{transform:'scale(1)'},{transform:'scale(.93)'},{transform:'scale(1)'}],{duration:360});
  setTimeout(()=>{if(btn.isConnected)btn.innerHTML=icon("copy",17);},1350);
}
function fly(button) {
  if(quiet.matches || !button)return;
  const plane=document.createElement("i");
  plane.className="pp-plane";
  plane.ariaHidden="true";
  plane.innerHTML=icon("plane",22);
  button.append(plane);
  plane.addEventListener('animationend',()=>plane.remove(),{once:true});
  setTimeout(()=>plane.remove(),1100);
}
function heart(btn) {
  if(quiet.matches || !btn)return;
  const ring=document.createElement("i");
  ring.className="heartRing";
  const parts=Array.from({length:8},()=>document.createElement("i"));
  ring.ariaHidden="true";
  btn.append(ring,...parts);
  ring.animate([{transform:'scale(.5)',opacity:1},{transform:'scale(1.6)',opacity:0}],{duration:680,easing:'ease-out'});
  parts.forEach((p,i)=>{
    const a=i/8*Math.PI*2-Math.PI/2,d=i%2?21:26;
    p.className="heartDot";
    p.animate([{transform:'scale(0)',opacity:0},{opacity:1,offset:.3},
      {transform:`translate(${Math.cos(a)*d}px,${Math.sin(a)*d}px) scale(.4)`,opacity:0}],{duration:680,easing:"ease-out"});
  });
  setTimeout(()=>[ring,...parts].forEach(e=>e.remove()),750);
}
return {nav,mount,setup,underline,tide,faces,calendar,streak,bindSheet,heart,fly,copied};
})();
