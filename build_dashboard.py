"""Genera la dashboard statica: site/index.html (un solo file) e site/events.json.

Uso: python3 check.py --all | python3 build_dashboard.py [cartella_output]
     python3 build_dashboard.py eventi.json [cartella_output]

Lo stato ("Nuovo") e' first_seen di ogni evento, ricordato in site/events.json: se
il file esiste gia' (nel workflow e' la copia del repo pubblico) la data si conserva.
Alla primissima esecuzione, senza file precedente, tutti gli eventi risultano gia'
visti da una settimana, cosi' non e' tutto "Nuovo".
"""
import json
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

MADRID = ZoneInfo("Europe/Madrid")


def platform(ev):
    if ev["source"] == "Claude Community":
        return "Claude Community"
    u = ev["url"]
    if "meetup.com" in u:
        return "Meetup"
    if "eventbrite." in u:
        return "Eventbrite"
    if "luma.com" in u or "lu.ma" in u:
        return "Luma"
    return ev["source"]


def main():
    args = [a for a in sys.argv[1:]]
    src = args[0] if args and args[0].endswith(".json") else None
    out_dir = next((a for a in args if not a.endswith(".json")), "site")
    raw = open(src, encoding="utf-8").read() if src else sys.stdin.read()
    if not raw.strip():
        sys.exit("ERRORE: nessun input (JSON di check.py --all)")
    found = json.loads(raw)

    now = datetime.now(MADRID)
    today = now.date()
    os.makedirs(out_dir, exist_ok=True)
    prev_path = os.path.join(out_dir, "events.json")
    prev = {}
    have_prev = os.path.exists(prev_path)
    if have_prev:
        try:
            old = json.load(open(prev_path, encoding="utf-8"))
            prev = {e["url"]: e.get("first_seen") for e in old.get("events", [])}
        except (ValueError, KeyError, TypeError):
            have_prev = False
    default_seen = today if have_prev else today - timedelta(days=8)

    events = []
    for e in sorted(found, key=lambda e: e["sort"]):
        start = datetime.fromisoformat(e["sort"]).astimezone(MADRID)
        events.append({
            "name": e["name"],
            "url": e["url"],
            "source": platform(e),
            "organizer": "" if e["organizer"] == "vedi pagina evento" else e["organizer"],
            "where": e["where"],
            "date": start.strftime("%Y-%m-%d"),
            "time": start.strftime("%H:%M"),
            "first_seen": prev.get(e["url"]) or default_seen.isoformat(),
        })

    data = {"updated": now.isoformat(timespec="minutes"), "events": events}
    with open(prev_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(TEMPLATE.replace("__DATA__", blob))
    print(f"Dashboard: {len(events)} eventi in {out_dir}/index.html")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Eventi AI &amp; tech a Barcellona</title>
<meta name="robots" content="noindex">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%232563eb'/%3E%3Cpath d='M9 12h14M9 12v11h14V12M13 9v5M19 9v5' stroke='white' stroke-width='2' fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E">
<style>
:root{--bg:#f6f7f9;--card:#fff;--text:#14171c;--muted:#5b6472;--line:#e3e6eb;--accent:#2563eb;--accent-bg:#e8effd;--new:#047857;--new-bg:#d9f5e8;--chip:#fff;--focus:#1d4ed8}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--card:#171a21;--text:#eceff4;--muted:#9aa4b2;--line:#2a2f3a;--accent:#7aa2ff;--accent-bg:#1c2640;--new:#6ee7b7;--new-bg:#12332a;--chip:#171a21;--focus:#9db8ff}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:860px;margin:0 auto;padding:28px 16px 48px}
h1{font-size:1.65rem;line-height:1.2;margin:0 0 4px}
.sub{color:var(--muted);margin:0 0 20px;font-size:.95rem}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px;border-radius:6px}
.bar{display:grid;gap:10px;margin-bottom:22px}
input[type=search]{width:100%;padding:11px 14px;font:inherit;color:var(--text);background:var(--card);border:1px solid var(--line);border-radius:10px}
.row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.row .lbl{color:var(--muted);font-size:.8rem;margin-right:2px}
.chip{font:inherit;font-size:.88rem;padding:6px 12px;border-radius:999px;border:1px solid var(--line);background:var(--chip);color:var(--text);cursor:pointer}
.chip:hover{border-color:var(--accent)}
.chip[aria-pressed=true]{background:var(--accent-bg);border-color:var(--accent);color:var(--accent);font-weight:600}
h2{font-size:.82rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:26px 0 8px;font-weight:700}
ul{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.card{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.card.skipped{opacity:.55}
.time{font-variant-numeric:tabular-nums;font-weight:700;color:var(--accent);padding-top:1px}
.title{font-weight:600;font-size:1.02rem;color:var(--text);text-decoration:none;overflow-wrap:anywhere}
.title:hover{text-decoration:underline}
.meta{grid-column:2;color:var(--muted);font-size:.88rem;overflow-wrap:anywhere}
.tags{grid-column:2;display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-top:4px}
.badge{font-size:.72rem;font-weight:700;padding:2px 8px;border-radius:999px;background:var(--accent-bg);color:var(--accent)}
.badge.new{background:var(--new-bg);color:var(--new)}
.acts{margin-left:auto;display:flex;gap:6px}
.btn{font:inherit;font-size:.82rem;padding:5px 11px;border-radius:8px;border:1px solid var(--line);background:transparent;color:var(--text);cursor:pointer}
.btn:hover{border-color:var(--accent)}
.btn[aria-pressed=true]{background:var(--accent-bg);border-color:var(--accent);color:var(--accent);font-weight:600}
.empty{text-align:center;color:var(--muted);padding:40px 12px;border:1px dashed var(--line);border-radius:12px}
footer{margin-top:36px;color:var(--muted);font-size:.82rem}
@media (max-width:480px){.wrap{padding:20px 12px 40px}.card{grid-template-columns:1fr}.meta,.tags{grid-column:1}.acts{margin-left:0;width:100%}}
</style>
</head>
<body>
<div class="wrap">
<header>
<h1>Eventi AI &amp; tech a Barcellona</h1>
<p class="sub" id="sub"></p>
</header>
<section class="bar" aria-label="Filtri">
<input type="search" id="q" placeholder="Cerca per titolo, organizzatore o luogo" aria-label="Cerca eventi">
<div class="row" id="srcs" role="group" aria-label="Fonte"><span class="lbl">Fonte</span></div>
<div class="row" id="times" role="group" aria-label="Periodo"><span class="lbl">Quando</span></div>
<div class="row" role="group" aria-label="Opzioni">
<button class="chip" id="onlyNew" aria-pressed="false">Solo nuovi</button>
<button class="chip" id="saved" aria-pressed="false">Salvati</button>
<button class="chip" id="hideSkip" aria-pressed="true">Nascondi saltati</button>
</div>
</section>
<main id="list" aria-live="polite"></main>
<footer>I segni &ldquo;Mi interessa&rdquo; e &ldquo;Salta&rdquo; sono salvati solo in questo browser. &ldquo;Nuovo&rdquo; = comparso negli ultimi 7 giorni.</footer>
</div>
<script id="data" type="application/json">__DATA__</script>
<script>
(function(){
var D=JSON.parse(document.getElementById('data').textContent),E=D.events;
var DAYS=['dom','lun','mar','mer','gio','ven','sab'],MON=['gen','feb','mar','apr','mag','giu','lug','ago','set','ott','nov','dic'];
var $=function(id){return document.getElementById(id)};
function madridToday(){var p=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Madrid'}).format(new Date());return p}
var TODAY=madridToday();
function addDays(iso,n){var d=new Date(iso+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)}
function dayLabel(iso){var d=new Date(iso+'T12:00:00Z');var s=DAYS[d.getUTCDay()]+' '+d.getUTCDate()+' '+MON[d.getUTCMonth()];return iso===TODAY?'Oggi, '+s:iso===addDays(TODAY,1)?'Domani, '+s:s}
function isNew(e){return e.first_seen>=addDays(TODAY,-7)}
var store={get:function(k){try{return JSON.parse(localStorage.getItem(k)||'{}')}catch(x){return{}}},set:function(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(x){}}};
var fav=store.get('bcn_fav'),skip=store.get('bcn_skip');
var st={q:'',src:null,time:'all',onlyNew:false,saved:false,hideSkip:true};
var upd=new Date(D.updated);
$('sub').textContent='Aggiornato '+new Intl.DateTimeFormat('it-IT',{timeZone:'Europe/Madrid',day:'numeric',month:'long',hour:'2-digit',minute:'2-digit'}).format(upd)+' (ora di Barcellona) \u00b7 '+E.length+' eventi';
function chips(id,items,key){var box=$(id);items.forEach(function(it){var b=document.createElement('button');b.className='chip';b.textContent=it[1];b.setAttribute('aria-pressed',String(st[key]===it[0]));b.onclick=function(){st[key]=(key==='src'&&st.src===it[0])?null:it[0];[].forEach.call(box.querySelectorAll('button'),function(x,i){x.setAttribute('aria-pressed',String(st[key]===items[i][0]))});render()};box.appendChild(b)})}
var srcs=[];E.forEach(function(e){if(srcs.indexOf(e.source)<0)srcs.push(e.source)});srcs.sort();
chips('srcs',srcs.map(function(s){return[s,s+' ('+E.filter(function(e){return e.source===s}).length+')']}),'src');
chips('times',[['week','Questa settimana'],['two','Prossime 2 settimane'],['all','Tutto']],'time');
function tog(id,key){var b=$(id);b.onclick=function(){st[key]=!st[key];b.setAttribute('aria-pressed',String(st[key]));render()}}
tog('onlyNew','onlyNew');tog('saved','saved');tog('hideSkip','hideSkip');
$('q').oninput=function(){st.q=this.value.trim().toLowerCase();render()};
function el(t,c,x){var n=document.createElement(t);if(c)n.className=c;if(x!=null)n.textContent=x;return n}
function card(e){
 var li=el('li'),c=el('div','card'+(skip[e.url]?' skipped':''));
 c.appendChild(el('div','time',e.time));
 var a=el('a','title',e.name);a.href=e.url;a.target='_blank';a.rel='noopener noreferrer';c.appendChild(a);
 var m=[e.organizer,e.where].filter(Boolean).join(' \u00b7 ');if(m)c.appendChild(el('div','meta',m));
 var t=el('div','tags');t.appendChild(el('span','badge',e.source));
 if(isNew(e))t.appendChild(el('span','badge new','Nuovo'));
 var acts=el('div','acts');
 [['Mi interessa',fav],['Salta',skip]].forEach(function(p){
  var b=el('button','btn',p[0]);b.setAttribute('aria-pressed',String(!!p[1][e.url]));
  b.onclick=function(){var on=!p[1][e.url];if(on){p[1][e.url]=1;var o=p[0]==='Salta'?fav:skip;delete o[e.url]}else delete p[1][e.url];store.set('bcn_fav',fav);store.set('bcn_skip',skip);render()};
  acts.appendChild(b)});
 t.appendChild(acts);c.appendChild(t);li.appendChild(c);return li}
function render(){
 var end=st.time==='week'?addDays(TODAY,6):st.time==='two'?addDays(TODAY,13):'9999';
 var rows=E.filter(function(e){
  if(e.date<TODAY||e.date>end)return false;
  if(st.src&&e.source!==st.src)return false;
  if(st.onlyNew&&!isNew(e))return false;
  if(st.saved)return !!fav[e.url];
  if(st.hideSkip&&skip[e.url])return false;
  if(st.q&&(e.name+' '+e.organizer+' '+e.where).toLowerCase().indexOf(st.q)<0)return false;
  return true});
 var box=$('list');box.textContent='';
 if(!rows.length){var d=el('div','empty',st.saved?'Nessun evento salvato: tocca \u201cMi interessa\u201d su un evento per ritrovarlo qui.':'Nessun evento con questi filtri. Prova ad allargare il periodo o a togliere qualche filtro.');box.appendChild(d);return}
 var cur=null,ul=null;
 rows.forEach(function(e){if(e.date!==cur){cur=e.date;var h=el('h2',null,dayLabel(cur));box.appendChild(h);ul=el('ul');box.appendChild(ul)}ul.appendChild(card(e))})}
render();
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
