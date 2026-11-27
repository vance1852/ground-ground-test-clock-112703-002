"""只读本地复核网页（标准库）。

启动后在回环地址提供当前报告、版本 diff 与会话游标的 JSON，以及一个无需
构建、无外部依赖的单页界面。所有判定仍来自 :mod:`reconcile`，网页只负责展示。

通过 ``python3 analyze.py view --port 8770`` 启动；测试可用 ``make_view_server(..., 0)``。
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>试验场对时与工况交验复核台</title>
<style>
  :root{--ok:#1a7f37;--warn:#9a6700;--bad:#cf222e;--line:#d8dee4;--bg:#f6f8fa;--ink:#1f2328;--mono:ui-monospace,Menlo,Consolas,monospace}
  *{box-sizing:border-box} body{margin:0;font:14px/1.55 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:var(--ink);background:#fff}
  header{padding:14px 22px;background:#0b2e59;color:#fff} header h1{margin:0;font-size:18px} header .meta{opacity:.85;font-size:12px;margin-top:4px}
  nav{display:flex;gap:6px;padding:8px 16px;border-bottom:1px solid var(--line);background:var(--bg);position:sticky;top:0;z-index:2}
  nav button{border:1px solid var(--line);background:#fff;border-radius:6px;padding:5px 12px;cursor:pointer}
  nav button.active{background:#0b2e59;color:#fff;border-color:#0b2e59}
  main{padding:18px 22px;max-width:1280px;margin:0 auto}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
  .card{border:1px solid var(--line);border-radius:10px;padding:12px 14px;background:#fff}
  .card h3{margin:0 0 6px;font-size:15px}
  .pill{display:inline-block;border-radius:999px;padding:1px 10px;font-size:12px;font-weight:600}
  .s-deliverable{background:#dafbe1;color:var(--ok)} .s-deliverable_with_holds{background:#fff8c5;color:var(--warn)} .s-blocked{background:#ffebe9;color:var(--bad)}
  .s-affected{background:#ffebe9;color:var(--bad)} .s-upheld{background:#dafbe1;color:var(--ok)}
  table{border-collapse:collapse;width:100%;font-size:12.5px;margin:6px 0 14px} th,td{border:1px solid var(--line);padding:4px 8px;text-align:left;vertical-align:top}
  th{background:var(--bg)} code,.mono{font-family:var(--mono);font-size:12px}
  .coord{font-family:var(--mono);color:#0b4ea2;cursor:pointer;text-decoration:underline dotted}
  .muted{color:#57606a} .bad{color:var(--bad);font-weight:600} .warn{color:var(--warn);font-weight:600} .ok{color:var(--ok);font-weight:600}
  .hold{border-left:3px solid var(--warn);padding:4px 10px;background:#fffdf2;margin:6px 0} .block{border-left:3px solid var(--bad);padding:4px 10px;background:#fff5f5;margin:6px 0}
  .hide{display:none} input[type=search]{padding:6px 10px;border:1px solid var(--line);border-radius:6px;width:320px;max-width:90%}
  .section{margin-bottom:26px} pre{white-space:pre-wrap;word-break:break-all;background:var(--bg);padding:10px;border-radius:8px;font-size:12px}
  .tag{font-family:var(--mono);font-size:11px;background:#eaeef2;border-radius:4px;padding:0 5px;margin-right:4px}
</style></head>
<body>
<header><h1>地面试验 · 对时与工况交验复核台</h1>
<div class="meta" id="meta">加载中…</div></header>
<nav>
  <button data-tab="phases" class="active">工况准备</button>
  <button data-tab="citations">正式引用/更正</button>
  <button data-tab="waiting">待材料</button>
  <button data-tab="samples">样本溯源</button>
  <button data-tab="diff">版本比较</button>
</nav>
<main>
  <section id="tab-phases"></section>
  <section id="tab-citations" class="hide"></section>
  <section id="tab-waiting" class="hide"></section>
  <section id="tab-samples" class="hide">
    <p><input type="search" id="q" placeholder="筛选 设备 / boot / 采样号 / seq，如 wheel/W0#19 或 TR-9"/></p>
    <div id="samples-table"></div>
  </section>
  <section id="tab-diff" class="hide"></section>
</main>
<script>
const ZH={deliverable:"可交验",deliverable_with_holds:"可交验(含保留)",blocked:"阻塞",affected:"受影响/需重验",upheld:"维持"};
let REPORT=null, DIFF=null;
const el=(h)=>{const t=document.createElement('template');t.innerHTML=h.trim();return t.content.firstElementChild;};
const esc=(x)=>String(x??'—').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function pill(s){return `<span class="pill s-${s}">${ZH[s]||s}</span>`;}
function coord(c){return `<span class="coord" data-c="${esc(c)}">${esc(c)}</span>`;}
async function init(){
  REPORT=await (await fetch('/api/report')).json();
  try{const r=await fetch('/api/diff'); if(r.ok) DIFF=await r.json();}catch(e){}
  const st=await (await fetch('/api/state')).json();
  const e=REPORT.evidence;
  document.getElementById('meta').textContent=
    `证据 seq≤${e.upto_seq}（${e.rows_considered} 行） · 配对误差 ±${REPORT.policy.pair_tolerance_ms}ms · `+
    `会话游标 ${st.cursor??'-'} / ${st.total_rows??'-'} 行${st.state_path?(' · '+st.state_path):''}`;
  renderPhases();renderCitations();renderWaiting();renderSamples(REPORT.samples);renderDiff();
  document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{
    document.querySelectorAll('nav button').forEach(x=>x.classList.remove('active'));b.classList.add('active');
    for(const t of ['phases','citations','waiting','samples','diff'])
      document.getElementById('tab-'+t).classList.toggle('hide',t!==b.dataset.tab);
  });
  document.getElementById('q').addEventListener('input',ev=>{
    const q=ev.target.value.toLowerCase();
    renderSamples(REPORT.samples.filter(s=>JSON.stringify(s).toLowerCase().includes(q)));
  });
  document.addEventListener('click',ev=>{const c=ev.target.dataset&&ev.target.dataset.c; if(c){document.querySelector('[data-tab=samples]').click();document.getElementById('q').value=c;document.getElementById('q').dispatchEvent(new Event('input'));}});
}
function renderPhases(){
  const root=document.getElementById('tab-phases');root.innerHTML='';
  const grid=el('<div class="grid"></div>');
  for(const p of REPORT.phases){
    const jp=p.peaks.joint_peak;
    const card=el(`<div class="card"><h3>${esc(p.id)} <span class="muted mono">[${p.start},${p.end})</span> ${pill(p.status)}</h3>
      <div class="muted">assured 配对 ${p.confident_pairs.length} · 跨边界配对 ${(p.phase_uncertain_pairs||[]).length} · 弱配对 ${(p.weak_pairs||[]).length}</div>
      <div>${jp?('<div class="ok">联合峰值：'+Object.entries(jp.coordinates).map(([d,c])=>coord(c)+'='+jp.values[d]).join('，')+'</div>'):'<div class="warn">无 assured 联合峰值结论</div>'}</div>
      <div><b>等待：</b>${[...new Set(p.awaiting)].map(a=>'<div class="muted">⏳ '+esc(a)+'</div>').join('')||'无'}</div>
    </div>`);
    card.onclick=()=>showPhase(p.id); card.style.cursor='pointer'; grid.appendChild(card);
  }
  root.appendChild(grid); root.appendChild(el('<div id="phase-detail" class="section"></div>'));
  showPhase(REPORT.phases[0].id);
}
function pairRow(q){return `<tr><td>${coord(q.a)}</td><td>${coord(q.b)}</td><td class="mono">${q.min_distance_ms} / ${q.max_distance_ms}</td><td>${q.assured?'✓ assured':'仅 possible'}</td><td>${q.confident_merge?'<span class=ok>可同段合并</span>':'—'}</td></tr>`;}
function showPhase(id){
  const p=REPORT.phases.find(x=>x.id===id); const d=document.getElementById('phase-detail');
  let dev='';for(const [name,dd] of Object.entries(p.devices)){
    dev+=`<p><b>${esc(name)}</b> boot ${esc(dd.boots)}<br>保证在段：${dd.assured_samples.map(s=>coord(s.coordinate)+'='+s.value).join('，')||'无'}<br>
    跨边界/不确定：${dd.boundary_or_uncertain_samples.map(s=>coord(s.coordinate)).join('，')||'无'}</p>`;
  }
  d.innerHTML=`<h2>工况 ${esc(p.id)} 明细</h2>${dev}
   <h3>可保证同段对齐</h3><table><tr><th>A</th><th>B</th><th>最近/最远偏差 ms</th><th>几何</th><th>结论</th></tr>${p.confident_pairs.map(pairRow).join('')||'<tr><td colspan=5 class=muted>无</td></tr>'}</table>
   <h3>跨边界但可对齐 / 仅可能配对（保留不确定性）</h3>
   <table><tr><th>A</th><th>B</th><th>最近/最远 ms</th><th>几何</th><th>结论</th></tr>
   ${(p.phase_uncertain_pairs||[]).map(pairRow).join('')}${(p.weak_pairs||[]).map(pairRow).join('')||'<tr><td colspan=5 class=muted>无弱配对</td></tr>'}</table>
   ${p.blockers.map(b=>`<div class=block><b>[${b.code}]</b> ${esc(b.message)}<br><span class=muted>等待：${(b.await||[]).map(esc).join('；')}</span></div>`).join('')}
   ${p.holds.map(h=>`<div class=hold><b>[${h.code}]</b> ${esc(h.message)}${h.await?'<br><span class=muted>等待：'+h.await.map(esc).join('；')+'</span>':''}</div>`).join('')}`;
}
function renderCitations(){
  const root=document.getElementById('tab-citations');
  root.innerHTML=REPORT.citations.map(c=>{const b=c.basis_frozen_at_citation||{};
   return `<div class="card section"><h3>${esc(c.draft)} · 引用工况 ${esc(c.cited_phase)} · issue seq ${c.issue_seq} ${pill(c.status)}</h3>
   <p>${esc(c.impact_summary_zh)}</p>
   <p class=muted>触发证据 seq：${(c.trigger_evidence_seqs||[]).join(', ')||'无'}；引用时依据成立=${b.geometric_basis_supported_cited_phase}，当时 assured 配对=${b.assured_pair_at_citation}，锚点=${(b.anchors_used||[]).map(a=>a.pulse).join('/')}</p>
   <table><tr><th>引用坐标</th><th>当前状态</th><th>当前区间</th><th>保证工况</th><th>可能工况</th></tr>
   ${c.current_source_status.map(s=>`<tr><td>${coord(s.coordinate||s.coordinate_before)}${s.new_coordinate?(' → '+coord(s.new_coordinate)):''}</td><td>${esc(s.status)}</td><td class=mono>${esc(s.interval_ms)}</td><td>${esc(s.assured_phase)}</td><td>${esc((s.possible_phases||[]).join(','))}</td></tr>`).join('')}
   </table></div>`;}).join('')||'<p class=muted>无 issue 引用。</p>';
}
function renderWaiting(){
  document.getElementById('tab-waiting').innerHTML='<table><tr><th>级别</th><th>工况</th><th>类型</th><th>坐标</th><th>等待材料</th></tr>'+
   REPORT.waiting.map(w=>`<tr><td class="${w.severity==='blocker'?'bad':'warn'}">${w.severity}</td><td>${esc(w.phase)}</td><td><code>${esc(w.code)}</code></td><td>${(w.coordinates||[]).map(coord).join(' ')}</td><td>${esc(w.material)}</td></tr>`).join('')+'</table>';
}
function renderSamples(list){
  document.getElementById('samples-table').innerHTML=`<table><tr><th>坐标</th><th>值</th><th>区间 ms</th><th>中点(仅显示)</th><th>保证工况</th><th>可能位置</th><th>溯源 seq/包/到达</th></tr>`+
   list.map(s=>`<tr><td>${coord(s.coordinate)}</td><td>${esc(s.value)}</td><td class=mono>${s.interval_ms?('['+s.interval_ms[0]+', '+s.interval_ms[1]+']'):esc(s.interval_status)}</td><td class=mono>${esc(s.mid_ms)}</td><td>${s.assured_phase?('<span class=ok>'+s.assured_phase+'</span>'):'—'}</td><td>${esc((s.possible_locations||s.possible_phases||[]).join(','))}</td><td>${(s.provenance||[]).map(d=>`<span class=tag>seq${d.seq}${d.packet?('/'+d.packet):''}${d.retagged?(' retag←'+d.original_boot):''}${d.arrived_ms?(' arr'+d.arrived_ms):''}</span>`).join('')}</td></tr>`).join('')+'</table>';
}
function renderDiff(){
  const root=document.getElementById('tab-diff');
  if(!DIFF){root.innerHTML='<p class=muted>启动 view 时用 --compare old.json new.json 可展示版本差异。</p>';return;}
  root.innerHTML=`<p>旧 seq≤${DIFF.old_upto_seq} → 新 seq≤${DIFF.new_upto_seq}，共 <b>${DIFF.change_count}</b> 项。</p>
   <table><tr><th>类别</th><th>说明</th><th>溯源</th></tr>`+
   DIFF.changes.map(c=>`<tr><td><code>${esc(c.kind)}</code></td><td>${esc(c.summary_zh)}</td><td>${(c.provenance||[]).map(coord).join('<br>')}</td></tr>`).join('')+'</table>';
}
init();
</script>
</body></html>
"""


def make_view_server(report: dict, port: int = 0, *, diff: dict | None = None,
                     state_meta: dict | None = None):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes, ctype: str):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, obj):
            self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/" or path == "/index.html":
                self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            elif path == "/api/report":
                self._json(200, report)
            elif path == "/api/diff":
                if diff is None:
                    self._json(404, {"error": "no comparison loaded"})
                else:
                    self._json(200, diff)
            elif path == "/api/state":
                self._json(200, state_meta or {})
            else:
                self._json(404, {"error": "not found"})

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
