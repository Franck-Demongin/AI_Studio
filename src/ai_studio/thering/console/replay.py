"""Replay statique d'un run du harness (PRD-021/T02, phase 0).

Génère une **page HTML autonome** depuis un dossier de run (`meta.json`, `log.jsonl`,
`forum.jsonl`, `report.json`) : panneaux d'agents (CoT, outils, mission, ressources,
artefact), timeline, forum, rapport et **scène 2D** simple. Aucun serveur, aucune
dépendance : le fichier produit s'ouvre directement dans un navigateur.

Usage::

    uv run python -m ai_studio.thering.console.replay ~/thering-runs/TEST-003/<run> \\
        -o /tmp/run.html

Le modèle de vue vient de :mod:`ai_studio.thering.observability` (même source que le dashboard
terminal et l'API web).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ai_studio.thering.observability import view_from_events

_PALETTE = [
    "cyan",
    "magenta",
    "green",
    "yellow",
    "blue",
    "red",
    "#22d3ee",
    "#facc15",
]


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    """Lit un JSONL (lignes invalides ignorées)."""
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records


def load_run(run_dir: Path) -> dict[str, Any]:
    """Charge un run et construit le payload du replay (vue + événements + forum)."""
    meta_path = run_dir / "meta.json"
    meta: dict[str, Any] = (
        json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    )
    events = _read_jsonl(run_dir / "log.jsonl")
    forum = _read_jsonl(run_dir / "forum.jsonl")
    report_path = run_dir / "report.json"
    report: dict[str, Any] = (
        json.loads(report_path.read_text(encoding="utf-8"))
        if report_path.exists()
        else {}
    )
    view = view_from_events(meta, events)
    # Couleurs de la scène/console (le modèle partagé ne les fixe pas).
    for index, agent in enumerate(view.agents.values()):
        agent.color = _PALETTE[index % len(_PALETTE)]
    payload = view.snapshot()
    payload["meta"] = meta
    payload["report"] = report
    payload["events"] = events
    payload["forum"] = forum
    payload["run_dir"] = str(run_dir)
    return payload


def render_html(payload: dict[str, Any]) -> str:
    """Rend la page HTML autonome (CSS/JS inline)."""
    # JSON embarqué : on neutralise la séquence de fermeture de balise.
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return _TEMPLATE.replace("__DATA__", data)


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée CLI du replay statique."""
    parser = argparse.ArgumentParser(description="Replay statique d'un run TheRing.")
    parser.add_argument("run_dir", type=Path, help="dossier du run à rejouer")
    parser.add_argument(
        "-o", "--output", type=Path, default=None, help="fichier HTML de sortie"
    )
    args = parser.parse_args(argv)
    if not args.run_dir.exists():
        print(f"Erreur : dossier introuvable : {args.run_dir}", file=sys.stderr)
        return 1
    payload = load_run(args.run_dir)
    output = args.output or (args.run_dir / "replay.html")
    output.write_text(render_html(payload), encoding="utf-8")
    print(output)
    return 0


#: Gabarit HTML/CSS/JS (aucune dépendance ; données injectées en JSON).
_TEMPLATE = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Replay — TheRing (AI Studio)</title>
<style>
  :root { --bg:#0b1020; --panel:#151b30; --muted:#8b95b5; --text:#e6ebff; --line:#2a3352; }
  * { box-sizing:border-box; }
  body { margin:0; font:14px/1.45 ui-monospace, SFMono-Regular, Menlo, monospace;
         background:var(--bg); color:var(--text); }
  header { padding:14px 18px; border-bottom:1px solid var(--line); display:flex;
           gap:18px; align-items:baseline; flex-wrap:wrap; }
  header h1 { font-size:16px; margin:0; }
  header .dim { color:var(--muted); }
  nav { display:flex; gap:8px; padding:10px 18px; border-bottom:1px solid var(--line); }
  nav button { background:var(--panel); color:var(--text); border:1px solid var(--line);
               padding:6px 12px; border-radius:6px; cursor:pointer; }
  nav button.on { border-color:#22d3ee; color:#22d3ee; }
  main { padding:16px 18px 40px; }
  .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:12px; }
  .card { background:var(--panel); border:1px solid var(--line); border-radius:10px;
          padding:12px 14px; }
  .card h2 { font-size:14px; margin:0 0 8px; display:flex; gap:8px; align-items:center; }
  .row { display:grid; grid-template-columns:92px 1fr; gap:8px; margin:4px 0; }
  .row .k { color:var(--muted); }
  .feed { margin-top:8px; padding-top:8px; border-top:1px dashed var(--line); }
  .feed div { color:var(--muted); white-space:pre-wrap; }
  .feed .tool { color:#67e8f9; } .feed .post { color:#93c5fd; }
  .feed .mission { color:#86efac; } .feed .death { color:#fca5a5; }
  .feed .artifact { color:#a5f3fc; } .feed .end, .feed .wake { color:#64748b; }
  .tag { font-size:12px; padding:1px 7px; border:1px solid var(--line); border-radius:999px; }
  .ok { color:#86efac; border-color:#166534; } .warn { color:#fde68a; border-color:#854d0e; }
  .bad { color:#fca5a5; border-color:#7f1d1d; }
  .forum, .timeline { background:var(--panel); border:1px solid var(--line);
                      border-radius:10px; padding:12px 14px; }
  .msg { margin:6px 0; } .msg .who { color:#22d3ee; } .msg .seq { color:var(--muted); }
  .ev { display:grid; grid-template-columns:150px 130px 1fr; gap:8px; padding:2px 0;
        border-bottom:1px solid rgba(42,51,82,.4); font-size:12px; }
  .ev .t { color:var(--muted); } .ev .n { color:#93c5fd; }
  .scene { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:8px; }
  svg { width:100%; height:460px; display:block; }
  .hidden { display:none; }
  .verdict { font-weight:700; }
</style>
</head>
<body>
<header id="head"></header>
<nav>
  <button data-tab="console" class="on">Console</button>
  <button data-tab="scene">Scène</button>
  <button data-tab="timeline">Timeline</button>
  <button data-tab="forum">Forum</button>
</nav>
<main>
  <section id="console"><div class="grid" id="agents"></div></section>
  <section id="scene" class="hidden"><div class="scene"><svg id="svg" viewBox="0 0 900 460"></svg></div></section>
  <section id="timeline" class="hidden"><div class="timeline" id="events"></div></section>
  <section id="forum" class="hidden"><div class="forum" id="forum"></div></section>
</main>
<script id="payload" type="application/json">__DATA__</script>
<script>
const P = JSON.parse(document.getElementById('payload').textContent);
const els = (id) => document.getElementById(id);
const el = (tag, cls, text) => { const n = document.createElement(tag);
  if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
const stateLabel = { active:"🤔 actif", waiting_timer:"⏰ réveil programmé",
  waiting_fallback:"⏳ en attente", dead:"💀 mort", error:"⚠️ erreur", attente:"⏳ en attente" };
const mission = (a) => !a.artifact_seen ? "—" : (a.mission_satisfied ? "✅ satisfaite" : "⚠️ non satisfaite");

// En-tête
const meta = P.meta || {};
const report = P.report || {};
const verif = report.verification || {};
const h = els('head');
h.append(el('h1', '', meta.name || P.title || 'Run'));
h.append(el('span', 'dim', meta.test_id || P.subtitle || ''));
h.append(el('span', 'dim', 'run ' + (meta.started_at || '')));
if (verif.verdict) {
  const v = el('span', 'tag ' + (verif.verdict==='pass'?'ok':verif.verdict==='fail'||verif.verdict==='abort'?'bad':'warn'),
               'verdict : ' + verif.verdict);
  h.append(v);
}

// Panneaux agents
for (const [handle, a] of Object.entries(P.agents || {})) {
  const card = el('div', 'card');
  const t = el('h2'); t.append(el('span', '', '●')); t.lastChild.style.color = a.color || '#22d3ee';
  t.append(el('span', '', handle)); if (a.role) t.append(el('span', 'dim', '· ' + a.role));
  card.append(t);
  const rows = [
    ['état', stateLabel[a.state] || a.state],
    ['mission', mission(a) + (a.artifact_seen ? ` · artefact (${a.artifact_changes})` : '')],
    ['ress.', `contexte ${a.occupancy} · palier ${a.tier || '—'} · réveils ${a.wakes} · cumul ${a.tokens}`],
    ['pensée', a.thought || '(aucune)'],
    ['outil', a.tool ? `${a.tool} → ${a.result}` : '—'],
  ];
  for (const [k, v] of rows) { const r = el('div','row'); r.append(el('span','k',k)); r.append(el('span','',v)); card.append(r); }
  if (a.feed && a.feed.length) {
    const f = el('div','feed');
    for (const e of a.feed) f.append(el('div', e.kind, e.text));
    card.append(f);
  }
  els('agents').append(card);
}

// Timeline
for (const e of (P.events || [])) {
  const n = el('div','ev');
  n.append(el('span','t', (e.ts || '').replace('T',' ').slice(0,19)));
  n.append(el('span','n', e.agent ? `${e.agent} · ${e.event}` : e.event));
  const info = e.stopped_reason || e.name || e.cause || e.content || e.author || '';
  n.append(el('span','', String(info).slice(0,140)));
  els('events').append(n);
}

// Forum
for (const m of (P.forum || [])) {
  const n = el('div','msg');
  n.append(el('span','seq', `[${m.seq}] `));
  n.append(el('span','who', m.author + ' '));
  n.append(el('span','', m.content));
  els('forum').append(n);
}

// Scène 2D
const svg = els('svg');
const NS = 'http://www.w3.org/2000/svg';
const mk = (tag, attrs={}) => { const n=document.createElementNS(NS,tag);
  for (const [k,v] of Object.entries(attrs)) n.setAttribute(k,v); return n; };
const agents = Object.entries(P.agents || {});
const centerX=450, centerY=230;
svg.append(mk('rect',{x:340,y:200,width:220,height:60,rx:10,fill:'#0f172a',stroke:'#2a3352'}));
const ft = mk('text',{x:450,y:225,'text-anchor':'middle',fill:'#8b95b5','font-size':'12'});
ft.textContent='FORUM'; svg.append(ft);
const last = (P.forum || []).slice(-1)[0];
if (last) { const lt=mk('text',{x:450,y:245,'text-anchor':'middle',fill:'#93c5fd','font-size':'11'});
  lt.textContent=`[${last.seq}] ${last.author}: ${String(last.content).slice(0,28)}`; svg.append(lt); }
agents.forEach(([handle,a], i) => {
  const angle = (2*Math.PI*i)/Math.max(1,agents.length) - Math.PI/2;
  const x = centerX + Math.cos(angle)*280, y = centerY + Math.sin(angle)*160;
  const g = mk('g',{});
  g.append(mk('line',{x1:x,y1:y,x2:centerX,y2:centerY,stroke:a.color||'#22d3ee','stroke-opacity':'0.25'}));
  g.append(mk('circle',{cx:x,cy:y,r:26,fill:a.color||'#22d3ee','fill-opacity':'0.18',stroke:a.color||'#22d3ee','stroke-width':'2'}));
  const txt = mk('text',{x:x,y:y+4,'text-anchor':'middle',fill:a.color||'#22d3ee','font-size':'12','font-weight':'700'});
  txt.textContent = handle; g.append(txt);
  const st = mk('text',{x:x,y:y+44,'text-anchor':'middle',fill:'#e6ebff','font-size':'11'});
  st.textContent = (stateLabel[a.state]||a.state) + (a.mission_satisfied ? ' · ✅' : '');
  g.append(st);
  // jauge tokens (occupancy)
  const max = Math.max(1, a.occupancy + 1);
  g.append(mk('rect',{x:x-30,y:y+52,width:60,height:5,rx:2,fill:'#2a3352'}));
  g.append(mk('rect',{x:x-30,y:y+52,width:Math.min(60, 60*a.occupancy/max),height:5,rx:2,fill:a.color||'#22d3ee'}));
  svg.append(g);
});

// Onglets
document.querySelectorAll('nav button').forEach(btn => btn.addEventListener('click', () => {
  document.querySelectorAll('nav button').forEach(b => b.classList.remove('on'));
  btn.classList.add('on');
  for (const id of ['console','scene','timeline','forum'])
    els(id).classList.toggle('hidden', id !== btn.dataset.tab);
}));
</script>
</body>
</html>
"""

if __name__ == "__main__":
    raise SystemExit(main())
