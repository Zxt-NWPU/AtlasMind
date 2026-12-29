// UI2AI references and replacement options live in UI2AI_REUSED.md.
// Native buttons remain the tap and keyboard alternative to every gesture.
const atlasMotion = (() => {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const ease = "cubic-bezier(.2,.78,.2,1)";
  let featured = 0;
  function animate(element, frames, duration=250) {
    if (!reduce.matches && element?.animate)
      element.animate(frames, {duration, easing:ease});
  }
  function enter(previous, position) {
    const duration=Island.mount(previous, position);
    Island.setup();
    const active=app.querySelector(".atlasNav .on");
    if(active && previous && previous!==active.dataset.tab && duration && !reduce.matches) {
      for(const el of app.querySelectorAll(":scope > header, :scope > main")) {
        el.animate([{opacity:.78,translate:"0 4px"},{opacity:1,translate:"0 0"}],
          {duration, easing:"cubic-bezier(.33333,0,.66667,1)"});
      }
    }
    const chat=app.querySelector(".conversation");
    if (chat && !$(".conversationNewReply")) {
      const jump=document.createElement("button");
      jump.className="jumpLatest";
      jump.ariaLabel="回到最新消息";
      jump.innerHTML=icon("send",18)+"<span>最新消息</span>";
      jump.hidden=true;
      const sync=()=>{jump.hidden=chat.scrollHeight-chat.clientHeight-chat.scrollTop<145;};
      jump.onclick=()=>chat.scrollTo({top:chat.scrollHeight,behavior:reduce.matches?"instant":"smooth"});
      const anchor=document.createElement("div");
      anchor.className="jumpAnchor";
      anchor.append(jump);
      chat.after(anchor);
      chat.addEventListener("scroll",sync,{passive:true});
      new ResizeObserver(sync).observe(chat);
      requestAnimationFrame(sync);
    }
  }
  function password(button) {
    const input=button.previousElementSibling;
    const show=input.type==="password";
    animate(button.querySelector('svg'),[{transform:'scaleY(1)'},{transform:'scaleY(.1)'},{transform:'scaleY(1)'}],210);
    input.type=show?"text":"password";
    button.setAttribute("aria-pressed",String(show));
    button.ariaLabel=show?"隐藏密码":"显示密码";
  }

  function pan(area,axis,paint,release) {
    let start=null;
    area.addEventListener("pointerdown",e=>{
      if (!e.isPrimary || e.button!==0 || start) return;
      // A quick pull can travel past the short handle before the first move.
      // Preserve normal button taps on the carousel until a drag is recognized.
      if(area.matches(".dockFold") || !e.target.closest("button")) area.setPointerCapture(e.pointerId);
      start={x:e.clientX,y:e.clientY,id:e.pointerId,time:e.timeStamp,drag:false};
    });
    function finish(e,cancel) {
      if (!start || start.id!==e.pointerId) return;
      const began=start;
      start=null;
      if (!began.drag) return;
      if (area.hasPointerCapture(e.pointerId)) area.releasePointerCapture(e.pointerId);
      const dist=axis==="x"?e.clientX-began.x:e.clientY-began.y;
      release(cancel?0:dist,Math.max(1,e.timeStamp-began.time));
      if (!cancel) {
        const stop=event=>{event.preventDefault();event.stopImmediatePropagation();};
        area.addEventListener("click",stop,{once:true,capture:true});
        setTimeout(()=>area.removeEventListener("click",stop,true),180);
      }
    }
    area.addEventListener("pointermove",e=>{
      if(!start || start.id!==e.pointerId) return;
      const dx=e.clientX-start.x,dy=e.clientY-start.y;
      const [along,across]=axis==="x"?[dx,dy]:[dy,dx];
      if (!start.drag) {
        if(Math.max(Math.abs(along),Math.abs(across))<8) return;
        if(Math.abs(across)>Math.abs(along)){ start=null; return; }
        area.setPointerCapture(e.pointerId);
        start.drag=true;
      }
      paint(along);
    });
    area.addEventListener("pointerup",e=>finish(e,false));
    area.addEventListener("pointercancel",e=>finish(e,true));
    area.addEventListener("lostpointercapture",e=>{if(e.target===area)finish(e,true);});
    area.addEventListener("pointerleave",e=>{if (start && !start.drag && e.pointerType==="mouse") start=null;});
  }
  // DawnUI ui-0387. Required Notice: Copyright 2026 清晨方白晓
  // (Fang Baixiao in the morning) · PolyForm Noncommercial 1.0.0 · DawnUI-LICENSE.txt
  function radioRail(group){
    const options=[...group.querySelectorAll('input[type="radio"]')];
    if(!options.length) return;
    const mark=document.createElement("i");
    mark.ariaHidden="true";
    mark.className="railMark";
    let prev=-1;
    function place(){
      const next=options.findIndex(r=>r.checked);
      mark.hidden=next<0;
      if(next<0)return;
      const right=next>prev;
      const lead=right?"right":"left",trail=right?"left":"right";
      mark.style.transition=prev<0 || reduce.matches ? "none" :
        `${lead} .24s cubic-bezier(.5,0,.2,1), ${trail} .39s var(--spring) .055s`;
      mark.style.left=`calc(${next*100/options.length}% + 3px)`;
      mark.style.right=`calc(${(options.length-next-1)*100/options.length}% + 3px)`;
      prev=next;
    }
    group.classList.add("radioRail");
    group.prepend(mark);
    group.addEventListener("change",place);
    place();
  }
  function drawer(layer) {
    Island.bindSheet(layer);
    layer.querySelectorAll(".prefForm .daysInput,#setRoutine .pickDays").forEach(radioRail);
    const panel=layer.querySelector(".panel"),back=panel.querySelector(".ic");
    const grip=document.createElement("div");
    grip.className="sheetGrip";
    grip.ariaHidden="true";
    panel.prepend(grip);
    layer.classList.add("atlasSheet");
    panel.setAttribute("aria-modal","true");
    if(!document.documentElement.classList.contains("stillMap")) {
      animate(layer,[{opacity:0},{opacity:1}],280);
      animate(panel,[{transform:"translateY(32px)"},{transform:"none"}],280);
    }
    pan(grip,"y",dy=>{
      panel.style.transform="translateY("+Math.max(0,dy)+"px)";
      layer.style.backgroundColor="rgba(17,23,42,"+Math.max(.1,.32-dy/1000)+")";
    },(dy,ms)=>{
      if(dy>Math.min(135,panel.clientHeight*.34) || (dy>42 && dy/ms>.65)){
        if(!reduce.matches && panel.animate){
          const exit=panel.animate([{transform:panel.style.transform},{transform:"translateY(102%)"}],
            {duration:220,easing:ease,fill:"forwards"});
          layer.inert=true;
          layer.animate([{opacity:1},{opacity:0}],{duration:220,easing:ease,fill:"forwards"});
          exit.onfinish=()=>{if(layer.isConnected)back.click();};
          return;
        }
        back.click();
      }
      if(layer.isConnected){
        panel.style.transform="";
        layer.style.backgroundColor="";
        animate(panel,[{transform:"translateY("+Math.max(0,dy)+"px)"},{transform:"none"}]);
      }
    });
    const opener=document.activeElement;
    layer.addEventListener("keydown",e=>{
      if(e.key==="Escape"){e.stopPropagation(); e.preventDefault();back.click();}
      if(e.key!=="Tab") return;
      const controls=[...panel.querySelectorAll("input,button,textarea,select,a,summary")].filter(x=>!x.disabled && x.getClientRects().length);
      const edge=e.shiftKey?controls[0]:controls.at(-1);
      if(edge && document.activeElement===edge){
        e.preventDefault();
        (e.shiftKey?controls.at(-1):controls[0]).focus();
      }
    });
    requestAnimationFrame(()=>{
      if(layer.isConnected && !layer.contains(document.activeElement)) back.focus({preventScroll:true});
    });
    const observer=new MutationObserver(()=>{
      if(layer.isConnected) return;
      observer.disconnect();
      if(opener?.isConnected && !app.querySelector(".sheet") && document.activeElement===document.body)
        opener.focus({preventScroll:true});
    });
    observer.observe(app,{childList:true});
  }
  function gallery(area,items,restore) {
    if(!items.length){area.hidden=true;return;}
    let index=restore?Math.min(featured,items.length-1):0;
    area.innerHTML='<div class="arcRail"></div><div class="arcCaption">'+
      '<button aria-label="上一位教练">'+icon("back",20)+'</button><button class="arcOpen" aria-live="polite"></button>'+
      '<button aria-label="下一位教练">'+icon("next",20)+'</button></div>';
    const rail=area.firstElementChild;
    const [prev,open,next]=area.lastElementChild.children;
    rail.innerHTML=items.map((g,i)=>'<button class="arcPhoto" aria-label="选择'+esc(g.name)+'">'+av(g.avatar,150)+'</button>').join("");
    function layout(delta=0) {
      const n=items.length;
      [...rail.children].forEach((el,i)=>{
        let d=i-index;
        if (n>2) d-=Math.round(d/n)*n;
        // Recycle a card behind the rail instead of flying it across the active face.
        const wrap=Math.abs(d-Number(el.dataset.offset))>1;
        el.style.transition=wrap?"none":"";
        el.dataset.offset=String(d);
        const x=d+delta, amount=Math.min(2,Math.abs(x));
        el.style.transform="translateX("+x*89+"%) translateY("+amount*14+"%) rotate("+x*10+"deg) scale("+(1-.155*amount)+")";
        el.style.zIndex=String(100-Math.round(amount*30));
        el.style.opacity=amount>1.55?"0":String(1-amount*.18);
        el.style.pointerEvents=Math.abs(d)>1?"none":"auto";
        el.setAttribute("aria-hidden",String(Math.abs(d)>1));
        el.tabIndex=d===0?0:-1;
        el.setAttribute("aria-pressed",String(d===0));
      });
    }
    function select(i){
      index=featured=(i+items.length)%items.length;
      rail.classList.remove("dragging");
      layout();
      const g=items[index];
      open.innerHTML='<b>'+esc(g.name)+'</b><span>'+esc(g.topic)+'</span>'+icon("next",17);
      animate(open,[{opacity:.55,transform:"translateY(4px)"},{opacity:1,transform:"none"}],270);
    }
    prev.onclick=()=>select(index-1);
    next.onclick=()=>select(index+1);
    open.onclick=()=>openGuide(items[index].id);
    [...rail.children].forEach((el,i)=>el.onclick=()=>i===index?open.click():select(i));
    area.addEventListener("keydown",e=>{
      if(!["ArrowRight","ArrowLeft"].includes(e.key))return;
      e.preventDefault();
      select(index+(e.key==="ArrowRight"?1:-1));
      rail.children[index].focus({preventScroll:true});
    });
    pan(rail,"x",dx=>{
      rail.classList.add("dragging");
      layout(Math.min(1,Math.max(-1,dx/142)));
    },(dx,ms)=>select(index-(Math.abs(dx)>47 || Math.abs(dx/ms)>.47?Math.sign(dx):0)));
    select(index);
  }
  function browse(panel,focus,route){
    if(!panel) return;
    const screen=panel.closest(".mapScreen");
    const fold=panel.querySelector(".dockFold");
    if(screen && fold) {
      const folded=()=>screen.dataset.folded==="true";
      // UI2AI ui-0511. Measure both resting heights with the user's text size.
      let base;
      function change(value,transition=false){
        const height=panel.getBoundingClientRect().height;
        panel.getAnimations().forEach(a=>a.cancel());
        panel.style.height="";
        panel.style.removeProperty("--pull");
        screen.dataset.folded=String(value);
        panel.classList.toggle("isFolded",value);
        fold.setAttribute("aria-expanded",String(!value));
        fold.setAttribute("aria-label",value?"展开节点面板，"+fold.textContent.trim():"收起节点面板");
        if(transition && !mapStill() && !reduce.matches) {
          const target=panel.getBoundingClientRect().height;
          animate(panel,[{height:height+"px"},{height:target+"px"}],280);
          if(!value) animate(panel.querySelector(".mapDockContent"),
            [{opacity:.25,translate:"0 8px"},{opacity:1,translate:"0 0"}],280);
        }
      }
      change(folded());
      fold.onclick=()=>change(!folded(),true);
      pan(fold,"y",dy=>{
        if(mapStill() || reduce.matches) return;
        if(base==null){
          base=panel.getBoundingClientRect().height;
          panel.getAnimations().forEach(a=>a.cancel());
        }
        const shift=folded()?Math.max(-90,Math.min(0,dy)):Math.max(0,Math.min(base-55,dy));
        panel.style.height=Math.max(55,base-shift)+"px";
        panel.style.setProperty("--pull",String(Math.max(.1,1-shift/base)));
      },(dy,ms)=>{
        base=null;
        const toggle=Math.abs(dy)>36 || (Math.abs(dy)>14 && Math.abs(dy)/ms>.5);
        change(toggle ? dy>0 : folded(),true);
      });
    }
    if(route.length<2)return;
    const i=route.indexOf(focus);
    const title=panel.querySelector(".dockTitle");
    const move=direction=>{
      if(route[i+direction] && panel.isConnected) mapSelect(route[i+direction]);
      else title.style.transform="";
    };
    const handles=document.createElement("div");
    handles.className="routeStepper";
    handles.innerHTML='<button aria-label="上一个节点">'+icon("back",19)+'</button><button aria-label="下一个节点">'+icon("next",19)+'</button>';
    panel.querySelector(".mapMeta").append(handles);
    [...handles.children].forEach((el,j)=>{
      const step=j?1:-1;
      el.disabled=!route[i+step];
      el.onclick=()=>move(step);
    });
    pan(title,"x",dx=>title.style.transform="translateX("+Math.min(34,Math.max(-34,dx*.26))+"px)",
      dx=>{title.style.transform="";if(Math.abs(dx)>46)move(-Math.sign(dx));});
  }
  return {enter,drawer,gallery,password,browse};
})();

// DawnUI ui-0540, ui-0520. Required Notice: Copyright 2026 清晨方白晓
// (Fang Baixiao in the morning) · PolyForm Noncommercial 1.0.0 · DawnUI-LICENSE.txt
// Use the measured centres of the actual rows. Preview displacement is visual
// only; cancel, lost capture and navigating away leave the saved answer intact.
function bindOrderGrip(list, move, quiet) {
  let drag;
  list.addEventListener("pointerdown", e=>{
    const grip=e.target.closest(".moveGrip");
    if (!grip || !e.isPrimary || e.button!==0 || drag) return;
    const row=grip.closest("button");
    const rows=[...list.children],from=rows.indexOf(row);
    const rects=rows.map(b=>b.getBoundingClientRect());
    const center=r=>r.top+r.height/2;
    const gap=rects.length>1 ? rects[1].top-rects[0].bottom : 0;
    row.focus({preventScroll:true});
    grip.setPointerCapture(e.pointerId);
    drag={grip,row,rows,from,to:from,y:e.clientY,id:e.pointerId,
      centers:rects.map(center),step:rects[from].height+gap};
    row.classList.add("held");
  });
  list.addEventListener("pointermove",e=>{
    if (!drag || drag.id!==e.pointerId) return;
    const {rows,row,centers,step,y,from}=drag;
    const dy=e.clientY-y;
    const center=centers[from]+dy;
    let to=from;
    while(to+1<rows.length && center>=(centers[to]+centers[to+1])/2)to++;
    while(to>0 && center<=(centers[to]+centers[to-1])/2)to--;
    row.style.transform=`translateY(${dy}px) scale(${quiet.matches?1:1.025})`;
    if (drag.to===to) return;
    drag.to=to;
    rows.forEach((el,i)=>{
      if (el===row) return;
      const offset=i>from && i<=to ? -step : i<from && i>=to ? step : 0;
      el.style.transform=`translateY(${offset}px)`;
    });
  });
  function end(e){
    if (!drag || drag.id!==e.pointerId) return;
    const {row,rows,from,to}=drag;
    drag=null;
    // Keep the preview positions until render() takes the first measurements.
    const before = [];
    rows.forEach(el=>{before[+el.dataset.item]=el.getBoundingClientRect().top;});
    rows.forEach(el=>{el.style.transition="none";el.style.transform=""});
    row.classList.remove("held");
    if (e.type==="pointerup" && to!==from && list.isConnected) move(+row.dataset.item,to,before);
    else if(!quiet.matches) rows.forEach(el=>{
      const dy=before[+el.dataset.item]-el.getBoundingClientRect().top;
      if(dy)el.animate([{translate:"0 "+dy+"px"},{translate:"0 0"}],{duration:260,easing:"ease-out"});
    });
    rows.forEach(el=>{el.style.transition=""});
  }
  for (const type of ["pointerup","pointercancel","lostpointercapture"])list.addEventListener(type,end);
}
