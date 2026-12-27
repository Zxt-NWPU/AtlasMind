/* DawnUI motion adaptations. See UI2AI_REUSED.md.
 * Required Notice: Copyright 2026 清晨方白晓 (Fang Baixiao in the morning)
 * PolyForm Noncommercial 1.0.0 · DawnUI-LICENSE.txt */
const ActionMotion = (() => {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const selector = 'button,[role="button"],summary,input[type="button"],input[type="submit"]';
  const own = ".atlasNav,.graph,.orbit,.arcPhoto,.flashFace,.chatToggle,.favGuide,.reveal,.send,.dockFold,.motionSwitch";
  const ease = "cubic-bezier(.2,.78,.26,1)";
  const active = new WeakMap();
  let press;

  // Existing drag, flip and switch controls keep their own gesture handlers.
  function control(target) {
    const b = target.closest?.(selector);
    if (!b || !app.contains(b) || b.closest(own) ||
        b.matches(':disabled,[aria-disabled=true],[aria-busy=true]') || b.closest("[inert]")) return;
    return b;
  }

  function kind(b) {
    if (b.matches(".danger")) return "danger";
    if (b.matches("#playBeat,#startClock,.playBack,[data-playing]")) return "play";
    if (b.closest(".uploadTools")) return "upload";
    if (b.matches("summary,[aria-expanded]")) return "disclosure";
    if (b.matches("[aria-pressed],[aria-selected],[aria-checked]")) return "select";
    if (b.matches(".primary, input[type=submit]")) return "primary";
    if (b.matches(".ic,.quiet") || b.getAttribute("aria-label") && !b.textContent.trim()) return "icon";
    if (b.matches(".lite,.file,.chatMenuRow") || b.closest(".toolRail")) return "tile";
    return "row";
  }

  function play(el, frames, duration, options = {}) {
    if (!el?.animate || reduced.matches) return;
    active.get(el)?.cancel();
    const animation = el.animate(frames, { duration, easing:ease, ...options });
    active.set(el, animation);
    return animation;
  }

  // ui-0378. Paint outside controls so the ink cannot change SVG geometry,
  // accessible names, form submission or the button's native hit area.
  function ink(b, e, type) {
    const r = b.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const x = e.clientX == null ? r.width / 2 : e.clientX - r.left;
    const y = e.clientY == null ? r.height / 2 : e.clientY - r.top;
    const size = 2 * Math.hypot(Math.max(x,r.width-x),Math.max(y,r.height-y));
    const clip = document.createElement("i");
    clip.className = "actionInk";
    clip.dataset.feedback = type;
    clip.ariaHidden = "true";
    const radius = getComputedStyle(b).borderRadius;
    Object.assign(clip.style, {
      left:r.left+"px", top:r.top+"px", width:r.width+"px", height:r.height+"px",
      borderRadius:radius === "0px" ? (type === "icon" ? "50%" : "15px") : radius,
    });
    const dot = document.createElement("i");
    Object.assign(dot.style, {width:size+"px",height:size+"px",left:x-size/2+"px",top:y-size/2+"px"});
    clip.append(dot);
    document.body.append(clip);
    const ripple = play(dot, [
      {transform:"scale(.05)",opacity:0},
      {opacity:1,offset:.13},
      {transform:"scale(1.1)",opacity:0}
    ],480,{easing:"ease-out"});
    ripple.onfinish = ripple.oncancel = () => clip.remove();
    return clip;
  }

  function clearInk() {
    document.querySelectorAll("body > .actionInk").forEach(el => el.remove());
  }
  function cancel() {
    press?.clip?.remove();
    press?.down?.cancel();
    press?.lift?.cancel();
    press = null;
  }
  function begin(b,e) {
    cancel();
    if (!b || reduced.matches || !b.animate) return;
    clearInk();
    const type = kind(b);
    if (type === "select" && b.closest(".durationList")) {
      const from = b.parentElement.querySelector('[aria-pressed=true]');
      // Keep the mark inside the current row in the two-column phone layout.
      const dx = from && from.offsetTop === b.offsetTop ? from.offsetLeft - b.offsetLeft : 0;
      b.style.setProperty("--from-x",dx+"px");
    }
    const clip = ink(b,e,type);
    // Large list rows must not contract out from under an edge tap.
    const glyph = b.querySelector(":scope > svg, :scope > .attachGlyph, :scope > .sticker, :scope > .av, :scope > .portraitImg");
    const lid = glyph?.querySelector(".binLid");
    const lift = play(lid,[{rotate:"0deg"},{rotate:"-32deg"}],170,{fill:"forwards"});
    const down = play(glyph, [{scale:1},{scale:.83}],145,{fill:"forwards"});
    press = {b, type, clip, glyph, down, lift, id:e.pointerId, x:e.clientX, y:e.clientY, key:e.key};
  }

  // ui-0377, ui-0389, ui-0432. Use individual transforms so page transitions
  // and the drawer can continue moving independently of the pressed control.
  function release() {
    if (!press) return;
    const {b,type,glyph,down,lift} = press;
    press = null;
    down?.cancel();
    lift?.cancel();
    if (!b.isConnected || reduced.matches) return;
    if (type === "play") {
      play(b, [
        {translate:"0 0",scale:"1"},
        {translate:"0 4px",scale:"1.025 .92",offset:.3},
        {translate:"0 -2px",scale:".99 1.04",offset:.65},
        {translate:"0 0",scale:"1"}
      ],500,{easing:"ease-in-out"});
    } else if (type === "primary") {
      play(b, [
        {scale:"1.015 .94"},{scale:".987 1.045",translate:"0 -2px",offset:.25},
        {scale:"1.009 .98",translate:"0 1px",offset:.52},
        {scale:".997 1.008",offset:.78},{scale:"1",translate:"0 0"}
      ],520,{easing:"ease-in-out"});
    } else if (type === "select") {
      play(b,[{scale:"1"},{scale:".92"},{scale:"1.035"},{scale:"1"}],420);
    } else if (type === "tile" || type === "disclosure") {
      play(b,[{scale:".975"},{scale:"1.01"},{scale:"1"}],400);
    }
    if (!glyph) return;
    const name = glyph.dataset.glyph;
    if (name === "back" || name === "next") {
      play(glyph,[{translate:"0"},{translate:(name==="back"?"-5px":"5px")},{translate:"0"}],410);
    } else if (name === "refresh" || name === "close" || name === "add") {
      play(glyph,[{rotate:"0deg"},{rotate:name==="refresh"?"360deg":"90deg"}],510);
    } else if (name === "trash") {
      // ui-0423. Only lift the lid; the following confirmation owns deletion.
      play(glyph.querySelector(".binLid"),[{rotate:"-32deg"},{rotate:"5deg"},{rotate:"0deg"}],560);
      play(glyph,[{rotate:"0deg"},{rotate:"-5deg"},{rotate:"4deg"},{rotate:"0deg"}],500);
    } else if (type === "upload") {
      play(glyph,[{translate:"0 3px"},{translate:"0 -5px"},{translate:"0 1px"},{translate:"0"}],440);
    } else {
      play(glyph,[{scale:".84"},{scale:"1.12"},{scale:".97"},{scale:"1"}],435);
    }
  }

  document.addEventListener("pointerdown", e => {
    if (e.button===0 && e.isPrimary) begin(control(e.target),e);
    else cancel();
  },true);
  document.addEventListener("pointermove",e=>{
    if (press && press.id===e.pointerId &&
        (!press.b.contains(e.target) || Math.hypot(e.clientX-press.x,e.clientY-press.y)>11)) cancel();
  },{capture:true,passive:true});
  document.addEventListener("pointerup",e=>{
    if (!press || press.id!==e.pointerId) return;
    if (!press.b.contains(e.target) || Math.hypot(e.clientX-press.x,e.clientY-press.y)>11) cancel();
    else release();
  },true);
  document.addEventListener("keydown",e=>{
    if (!e.repeat && !e.isComposing && ["Enter"," "].includes(e.key) && !e.target.isContentEditable &&
        !e.target.matches("textarea,input:not([type=button],[type=submit])")) {
      begin(control(e.target),e);
      if (e.key==="Enter") release();
    }
  },true);
  document.addEventListener("keyup",e=>{ if (press?.key===e.key) release(); },true);
  document.addEventListener("focusout",()=>{ if (press?.key) cancel(); },true);
  for (const event of ["pointercancel","contextmenu","scroll","pagehide"]) {
    window.addEventListener(event,()=>{ cancel(); clearInk(); },{capture:true,passive:true});
  }
  window.addEventListener("blur",()=>{ cancel(); clearInk(); });
  reduced.addEventListener("change",()=>{ cancel(); clearInk(); });

  // ui-0536. Measure by persistent coach ID before home() rebuilds the inbox.
  function positions(coaches) {
    const rows = new Map();
    for (const el of app.querySelectorAll(".thread[data-coach-index]")) {
      const coach = coaches[el.dataset.coachIndex];
      if (coach && el.offsetHeight) rows.set(coach.id,{el,top:el.getBoundingClientRect().top});
    }
    return rows;
  }
  function reorder(coaches, id) {
    if (reduced.matches) return () => {};
    const before = positions(coaches);
    return current => {
      for (const [key,{el,top}] of positions(current)) {
        if (!before.has(key)) continue;
        const dy = before.get(key).top - top;
        if (dy) play(el,[{translate:"0 "+dy+"px"},{translate:"0 0"}],610);
        if (key === id) play(el.querySelector('[data-glyph=pin]'),[
          {transform:"translate(14px,-22px) rotate(40deg)",opacity:0},
          {transform:"translate(1px,-3px) rotate(-8deg)",opacity:1,offset:.75},
          {transform:"translateY(1px) scale(1.1,.85)",offset:.88},
          {transform:"none"}
        ],480,{easing:"cubic-bezier(.5,0,.7,.4)"});
      }
    };
  }

  // ui-0516. An SVG with a normalized perimeter adapts to long translated labels.
  function busy(b) {
    if (!b.matches("button") || b.closest(".graph")) return;
    const line = b.querySelector(":scope > .actionWait");
    if (b.getAttribute("aria-busy") !== "true") return line?.remove();
    if (!line) b.insertAdjacentHTML("beforeend",
      '<svg aria-hidden="true" class="actionWait"><rect x="1" y="1" pathLength="100"/></svg>');
  }
  new MutationObserver(entries => {
    for (const entry of entries) busy(entry.target);
  }).observe(app,{subtree:true,attributes:true,attributeFilter:["aria-busy"]});
  return {reorder};
})();
