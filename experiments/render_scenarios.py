"""Generate the standalone mobile comparison page. No network requests."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>AtlasMind · 同题实测</title>
<style>
*{box-sizing:border-box}
body{margin:0;color:#192234;font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif;background:white}
main{width:min(100%,880px);margin:auto;padding:clamp(16px,4vw,48px)}
header{display:flex;align-items:center;justify-content:space-between;border-bottom:2px solid;padding-bottom:13px}
header b{display:flex;align-items:center;gap:9px}
svg{width:30px;color:#315cbb}
h1{font-size:clamp(27px,4vw,42px);line-height:1.28;margin:32px 0 14px}
h2{margin:32px 0 12px;font-size:22px}
p{margin:10px 0;overflow-wrap:anywhere;white-space:pre-line}
nav{display:flex;flex-wrap:wrap;gap:6px;margin:24px 0 16px}
button,summary{font:inherit;cursor:pointer;min-height:44px}
button{background:#f1f3f7;color:inherit;border:0;border-radius:24px;padding:7px 15px}
button[aria-pressed=true]{background:#192234;color:white}
:focus-visible{outline:3px solid #3164c6;outline-offset:3px}
table{font:inherit;border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:13px 6px;border-bottom:1px solid #e3e7ed}
th:first-child{text-align:left;font-weight:500;width:48%}
thead{color:#4f6074}td:nth-child(2){font-weight:600}
td:last-child{position:relative;min-width:80px}
td:last-child:after{position:absolute;right:5px;bottom:6px;background:#98a4b7;width:var(--len);content:"";height:3px}
tr:first-child td:last-child:after{background:#295fc1}
tbody tr:first-child{background:#f0f5ff;color:#16408a}
details{border-bottom:1px solid #dfe3ea;padding:6px 0}
summary{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 0;font-weight:550}
summary::-webkit-details-marker{display:none}
summary:after{content:"＋";font-size:20px}
details[open]>summary:after{content:"−"}
article{margin:12px 0 24px;border-left:3px solid #dfe3ea;padding-left:14px}
article:first-of-type{border-color:#315cbb}
article div{display:flex;gap:12px;flex-wrap:wrap;justify-content:space-between;font-weight:600}
article div span{color:#425774}
.feedback{color:#8b3c19}
@media(max-width:480px){button{padding:7px 12px}th,td{padding:12px 3px}th:first-child{width:40%}}
</style>
<main>
<header><b><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M3 26 14 5l5 10 4-6 7 17H3Zm7 0 9-11" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-width="3"/></svg>AtlasMind</b>教学实测</header>
<h1>同样的题，工具帮了多少忙？</h1>
<p>在这 9 道合成题上，私教开启复算后，三项检查全过的题目从 7 道增到 9 道。DeepSeek 直连提高单次输出上限后也通过了 9 道。</p>
<nav aria-label="选择场景"></nav>
<table><thead><tr><th scope="col">测试组</th><th scope="col">全过</th><th scope="col">中位秒数</th></tr></thead><tbody></tbody></table>
<details><summary>怎么判分</summary>
<p>依次检查第一个带单位的数值、方向或达标判断、恰好一个问号。三项都满足才计入全过。每题每组各一次，耗时含所有模型请求。图线只比较所选场景内的中位耗时。</p>
<p>直连两组使用 DeepSeek Flash，输出上限分别为 3,200 和 6,400 token。私教每题可多轮调用。千问为魔搭 Qwen3.8-27B 快速模式。思考模式只完成一题，第二题超过 300 秒后停止，未纳入表格。</p>
<p>关闭复算的配色第 2 题实际给出了正确的最终答案，首个比值多一位小数，严格规则判为未通过。调音第 2 题相差 0.01 音分。这组数据无法推断长期学习成效。</p>
</details>
<h2>逐题核对</h2>
<section id="cases"></section></main>
<script>
const data=__REPORT__;
const arms={atlas:"AtlasMind",no_measure:"关闭复算",deepseek6400:"直连 6,400",deepseek:"直连 3,200",qwenfast:"千问快速"};
const names=["全部","配色","调音","F1"];
const units=[":1"," 音分","%"];
function add(parent,tag,text){
 const n=document.createElement(tag); if(text!==undefined)n.textContent=text;parent.append(n);return n;
}
const passed=r=>r.number&&r.decision&&r.question;
const tabs=names.map((title,i)=>{
 const b=add(document.querySelector("nav"),"button",title);
 b.onclick=()=>render(i);return b;
});
function render(i){
 tabs.forEach((b,k)=>b.setAttribute("aria-pressed",String(k===i)));
 const body=document.querySelector("tbody"),cases=document.querySelector("#cases");
 body.replaceChildren();cases.replaceChildren();
 const ids=data.tasks.map((_,j)=>j).filter(j=>!i||Math.floor(j/3)===i-1);
 const rows=Object.entries(arms).map(([k,title])=>{
  const entries=ids.map(j=>data.runs[k][j]);
  const sorted=entries.map(e=>e.seconds).sort((a,b)=>a-b);
  return {title,mid:sorted[Math.floor(sorted.length/2)],n:entries.filter(passed).length};
 });
 const max=Math.max(...rows.map(r=>r.mid));
 rows.forEach(({title,n,mid})=>{
  const tr=add(body,"tr");add(tr,"th",title).scope="row";
  add(tr,"td",n+"/"+ids.length);
  add(tr,"td",mid.toFixed(2)).style.setProperty("--len",(mid/max*87)+"%");
 });
 ids.forEach(j=>{
  const task=data.tasks[j],type=Math.floor(j/3);
  const d=add(cases,"details");
  add(d,"summary",names[type+1]+" "+(1+j%3)+"　"+task.answer[0]+units[type]+" · "+task.answer[1]);
  add(d,"p",task.prompt);
  for(const [k,title] of Object.entries(arms)){
   const r=data.runs[k][j],a=add(d,"article");
   const hd=add(a,"div",title);
   add(hd,"span",r.seconds.toFixed(2)+" 秒");
   add(a,"p",r.reply||"未返回正文");
   if(!passed(r))add(a,"p","未通过　"+[!r.number&&"数值",!r.decision&&"判断",!r.question&&"问号"].filter(Boolean).join("、")).className="feedback";
   if(r.steps.length){
    const s=add(a,"details");add(s,"summary","工具记录");r.steps.forEach(line=>add(s,"p",line));
   }
  }
 });
}
render(0);
</script></html>
"""
if __name__ == "__main__":
    raw = (ROOT / "experiments/scenario_results.json").read_text(encoding="utf8")
    (ROOT / "docs/benchmark-24.html").write_text(
        PAGE.replace("__REPORT__", raw.replace("<", r"\u003c")), encoding="utf8"
    )
