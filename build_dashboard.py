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
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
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


# ---------------------------------------------------------------------------
# Quartiere (barrio) ricavato dall'indirizzo
# ---------------------------------------------------------------------------

def _norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


# Comuni fuori dalla citta' di Barcellona (controllati per primi).
TOWNS = [
    ("sant andreu de la barca", "Sant Andreu de la Barca"),
    ("hospitalet", "L'Hospitalet"),
    ("sant boi", "Sant Boi"),
    ("badalona", "Badalona"),
    ("sabadell", "Sabadell"),
    ("terrassa", "Terrassa"),
    ("sant cugat", "Sant Cugat"),
    ("cornella", "Cornellà"),
    ("viladecans", "Viladecans"),
    ("castelldefels", "Castelldefels"),
    ("mataro", "Mataró"),
    ("esplugues", "Esplugues"),
    ("sant adria", "Sant Adrià"),
    ("santa coloma", "Santa Coloma"),
    ("el prat", "El Prat"),
    ("cerdanyola", "Cerdanyola"),
    ("rubi", "Rubí"),
    ("sitges", "Sitges"),
]

# Nomi di quartiere esplicitamente citati nel testo (testo normalizzato, senza accenti).
NAMES = [
    (r"sarria[- ]+sant gervasi|sant gervasi", "Sant Gervasi"),
    (r"sarria", "Sarrià"),
    (r"poblenou|poble nou|22@", "Poblenou"),
    (r"sagrada familia", "Sagrada Família"),
    (r"gracia", "Gràcia"),
    (r"eixample", "Eixample"),
    (r"\bborn\b|sant pere", "Born"),
    (r"gotic", "Gòtic"),
    (r"raval", "Raval"),
    (r"barceloneta", "Barceloneta"),
    (r"poble[- ]?sec", "Poble-sec"),
    (r"\bsants\b", "Sants"),
    (r"les corts", "Les Corts"),
    (r"pedralbes", "Pedralbes"),
    (r"nou barris", "Nou Barris"),
    (r"sant andreu", "Sant Andreu"),
    (r"\bhorta\b", "Horta"),
    (r"sant antoni", "Sant Antoni"),
    (r"montjuic", "Montjuïc"),
    (r"glories", "Glòries"),
]

# Strade che contengono nomi di quartiere ma non sono nel quartiere omonimo.
_STRIP = ["passeig de gracia", "gran via de les corts catalanes", "corts catalanes"]

# Strade note (Barcellona), usate solo se manca un codice postale o un nome di quartiere.
STREETS = [
    (r"pau claris|roger de lluria|diputacio|\barago\b|mallorca|provenca|consell de cent|enric granados|rambla (de )?catalunya|gran via|balmes|carrer de valencia|passeig de gracia|bailen", "Eixample"),
    (r"via laietana", "Born"),
    (r"roc boronat|pujades|pallars|ramon turro|llacuna|badajoz|bilbao|diagonal mar", "Poblenou"),
    (r"francesc macia", "Sant Gervasi"),
]

# Distretti ampi, usati solo se non c'e' niente di piu' preciso.
DISTRICTS = [
    (r"ciutat vella", "Ciutat Vella"),
    (r"sant marti", "Sant Martí"),
]

POSTCODES = {
    "08001": "Raval", "08002": "Gòtic", "08003": "Born", "08004": "Poble-sec",
    "08005": "Poblenou", "08006": "Sant Gervasi", "08007": "Eixample", "08008": "Eixample",
    "08009": "Eixample", "08010": "Eixample", "08011": "Eixample", "08012": "Gràcia",
    "08013": "Eixample", "08014": "Sants", "08015": "Eixample", "08016": "Nou Barris",
    "08017": "Sarrià", "08018": "Poblenou", "08019": "Sant Martí", "08020": "Sant Martí",
    "08021": "Sant Gervasi", "08022": "Sant Gervasi", "08023": "Gràcia", "08024": "Gràcia",
    "08025": "Sagrada Família", "08026": "Sagrada Família", "08027": "Sant Andreu",
    "08028": "Les Corts", "08029": "Les Corts", "08030": "Sant Andreu", "08031": "Horta",
    "08032": "Horta", "08033": "Nou Barris", "08034": "Pedralbes", "08035": "Horta",
    "08036": "Eixample", "08037": "Eixample", "08038": "Montjuïc", "08039": "Barceloneta",
    "08040": "Zona Franca", "08041": "Horta", "08042": "Nou Barris",
}

_PLACEHOLDER = re.compile(r"^(barcelona|spain|espana|españa|online|check event page.*|ct)?$", re.I)


def _venue(where):
    first = re.split(r"\s*[,·|]\s*", where.strip())[0].strip()
    if _PLACEHOLDER.match(_norm(first)) and _norm(first) != "online":
        return ""
    return first


def barrio(where):
    """Quartiere/distretto dall'indirizzo; altrimenti il comune; altrimenti il nome del locale."""
    if not where:
        return ""
    t = _norm(where)
    for s in _STRIP:
        t = t.replace(s, " ")
    pc = re.search(r"\b(0[89]\d{3})\b", t)
    if pc and not pc.group(1).startswith("080"):
        town = re.search(r"\b0[89]\d{3}\s+([^,·|]+)", t)
        for key, label in TOWNS:
            if key in t:
                return label
        if town and "barcelona" not in town.group(1):
            return town.group(1).strip().title()
    for key, label in TOWNS:
        if key in t:
            return label
    for rx, label in NAMES:
        if re.search(rx, t):
            return label
    if pc and pc.group(1) in POSTCODES:
        return POSTCODES[pc.group(1)]
    for rx, label in STREETS:
        if re.search(rx, t):
            return label
    for rx, label in DISTRICTS:
        if re.search(rx, t):
            return label
    return _venue(where)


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
        ev = {
            "name": e["name"],
            "url": e["url"],
            "source": platform(e),
            "organizer": "" if e["organizer"] == "vedi pagina evento" else e["organizer"],
            "where": e["where"],
            "barrio": barrio(e["where"]),
            "date": start.strftime("%Y-%m-%d"),
            "time": start.strftime("%H:%M"),
            "start": start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "first_seen": prev.get(e["url"]) or default_seen.isoformat(),
        }
        if e.get("end"):
            ev["end"] = datetime.fromisoformat(e["end"]).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        events.append(ev)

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
<meta name="color-scheme" content="light dark">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' fill='%23c8102e'/%3E%3Cpath d='M9 12h14M9 12v11h14V12M13 9v5M19 9v5' stroke='white' stroke-width='2' fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E">
<style>
:root{--bg:#faf8f3;--tint:#f1ede3;--ink:#1a1814;--muted:#5f5a50;--line:#d8d1c1;--accent:#c8102e;--focus:#c8102e;--serif:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;--sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
@media (prefers-color-scheme:dark){:root{--bg:#1b1917;--tint:#2a2522;--ink:#f2eee6;--muted:#a9a397;--line:#3b3631;--accent:#ff7d8c;--focus:#ff7d8c}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 var(--sans)}
.wrap{max-width:820px;margin:0 auto;padding:44px 20px 64px}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
h1{font:700 56px/.98 var(--serif);letter-spacing:-.025em;margin:0 0 14px}
h1 em{font-style:italic;font-weight:400;color:var(--accent)}
.sub{color:var(--muted);margin:0 0 36px;font-size:.88rem;letter-spacing:.01em}
/* calendario */
.cal{max-width:336px;margin:0 0 36px}
.calh{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--ink);padding-bottom:6px;margin-bottom:6px}
.calt{font:700 1.25rem/1.2 var(--serif)}
.calnav{display:flex;gap:2px}
.navb{font:inherit;font-size:1.3rem;line-height:1;width:40px;height:40px;background:none;border:0;color:var(--ink);cursor:pointer}
.navb:hover:not(:disabled){color:var(--accent)}
.navb:disabled{color:var(--line);cursor:default}
.grid{display:grid;grid-template-columns:repeat(7,1fr);gap:2px 0;text-align:center}
.wd{font-size:.68rem;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);padding:4px 0}
.cd{position:relative;height:40px;display:flex;align-items:center;justify-content:center;font:inherit;font-size:.92rem;font-variant-numeric:tabular-nums;color:var(--muted);background:none;border:1px solid transparent;padding:0}
button.cd{color:var(--ink);font-weight:700;cursor:pointer}
button.cd:hover{background:var(--tint)}
.cd.today{border-color:var(--ink)}
.cd i{position:absolute;bottom:5px;left:50%;width:5px;height:5px;margin-left:-2.5px;border-radius:50%;background:var(--ink)}
.cd i.fav{background:var(--accent);width:7px;height:7px;margin-left:-3.5px;bottom:4px}
.caltog{display:none}
.calkey{color:var(--muted);font-size:.74rem;margin:8px 0 0}
/* filtri */
.bar{display:grid;gap:12px;margin-bottom:12px}
.search{width:100%;padding:8px 0;font:1.05rem var(--serif);color:var(--ink);background:none;border:0;border-bottom:1px solid var(--ink);border-radius:0;-webkit-appearance:none;appearance:none}
.search::placeholder{color:var(--muted);font-style:italic}
.search:focus-visible{outline:none;border-bottom:3px solid var(--accent);padding-bottom:6px}
.row{display:flex;flex-wrap:wrap;gap:2px 16px;align-items:baseline}
.lbl{font-size:.7rem;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);min-width:4.2rem}
.chip{font:inherit;font-size:.92rem;padding:7px 0;background:none;border:0;border-bottom:2px solid transparent;color:var(--muted);cursor:pointer}
.chip:hover{color:var(--ink)}
.chip[aria-pressed=true]{color:var(--accent);border-bottom-color:var(--accent);font-weight:700}
.chip:focus-visible{outline-offset:0}
/* elenco */
.month{font:700 2.1rem/1.1 var(--serif);letter-spacing:-.015em;margin:52px 0 14px;padding-top:0}
.month:first-child{margin-top:28px}
.day{display:grid;grid-template-columns:76px 1fr;gap:0 24px;border-top:1px solid var(--line);scroll-margin-top:12px;transition:background .6s}
.day:focus{outline:none}
.day.flash{background:var(--tint)}
.dh{margin:0;padding:18px 0;font-weight:400;text-align:left;line-height:1}
.dnum{display:block;font:700 40px/1 var(--serif);letter-spacing:-.02em}
.dmon{display:block;margin-top:5px;font-size:.72rem;letter-spacing:.14em;text-transform:uppercase;font-weight:700;color:var(--muted)}
.dtag.wk{color:var(--muted)}
.dtag{display:block;margin-top:5px;font-size:.66rem;letter-spacing:.12em;text-transform:uppercase;font-weight:700;color:var(--accent)}
.evs{list-style:none;margin:0;padding:0}
.ev{padding:18px 0}
.ev+.ev{border-top:1px solid var(--line)}
.title{font:700 22px/1.2 var(--serif);color:var(--ink);text-decoration:none;overflow-wrap:anywhere}
.title:hover{color:var(--accent);text-decoration:underline;text-underline-offset:3px}
.ev.skipped .title{color:var(--muted);font-weight:400}
.meta{margin:6px 0 0;color:var(--muted);font-size:.88rem;overflow-wrap:anywhere}
.meta b{color:var(--ink);font-weight:600;font-variant-numeric:tabular-nums}
.meta .new{color:var(--accent);font-weight:700;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase}
.meta [title]{cursor:help}
.acts{display:flex;flex-wrap:wrap;gap:0 18px;margin-top:4px}
.btn{font:inherit;font-size:.86rem;padding:8px 0;background:none;border:0;border-bottom:1px solid transparent;color:var(--muted);cursor:pointer}
.btn:hover{color:var(--accent);border-bottom-color:var(--accent)}
.btn[aria-pressed=true]{color:var(--accent);font-weight:700}
.btn:focus-visible{outline-offset:1px}
.empty{padding:40px 0;color:var(--muted);font:italic 1.1rem var(--serif);border-top:1px solid var(--line)}
footer{margin-top:56px;padding-top:14px;border-top:1px solid var(--ink);color:var(--muted);font-size:.8rem}
@media (max-width:560px){
 .wrap{padding:28px 16px 48px}
 h1{font-size:38px;line-height:1}
 .sub{margin-bottom:26px}
 .cal{max-width:none;margin-bottom:28px}
 .caltog{display:flex;align-items:center;justify-content:space-between;cursor:pointer;list-style:none;font:700 1.1rem/1.2 var(--serif);padding:10px 0;border-top:1px solid var(--ink);border-bottom:1px solid var(--line);margin-bottom:20px}
 .caltog::-webkit-details-marker{display:none}
 .caltog::after{content:"+";font:400 1.5rem/1 var(--sans,system-ui);color:var(--accent)}
 .calwrap[open] .caltog::after{content:"\2212"}
 .calwrap[open] .caltog{margin-bottom:14px}
 .month{font-size:1.7rem;margin-top:40px}
 .day{grid-template-columns:52px 1fr;gap:0 14px}
 .dnum{font-size:34px}
 .title{font-size:19px}
 .lbl{min-width:100%}
}
@media (prefers-reduced-motion:reduce){.day{transition:none}}
</style>
</head>
<body>
<div class="wrap">
<header>
<h1>Eventi AI<br><em>a Barcellona</em></h1>
<p class="sub" id="sub"></p>
</header>
<details class="calwrap" id="calwrap" open>
<summary class="caltog">Calendario del mese</summary>
<section class="cal" aria-label="Calendario">
<div class="calh"><span class="calt" id="calt"></span><span class="calnav" id="calnav"></span></div>
<div class="grid" id="grid"></div>
<p class="calkey">Un punto = giorno con eventi. Punto rosso = c&rsquo;&egrave; un evento che ti interessa.</p>
</section>
</details>
<section class="bar" aria-label="Filtri">
<input type="search" class="search" id="q" placeholder="Cerca per titolo, organizzatore o luogo" aria-label="Cerca eventi">
<div class="row" id="srcs" role="group" aria-label="Fonte"><span class="lbl" aria-hidden="true">Fonte</span></div>
<div class="row" id="times" role="group" aria-label="Periodo"><span class="lbl" aria-hidden="true">Quando</span></div>
<div class="row" role="group" aria-label="Opzioni"><span class="lbl" aria-hidden="true">Mostra</span>
<button class="chip" id="onlyNew" aria-pressed="false">Solo nuovi</button>
<button class="chip" id="saved" aria-pressed="false">Salvati</button>
<button class="chip" id="hideSkip" aria-pressed="true">Nascondi saltati</button>
</div>
</section>
<div class="sr" id="status" role="status" aria-live="polite"></div>
<main id="list"></main>
<footer>I segni &ldquo;Mi interessa&rdquo; e &ldquo;Salta&rdquo; sono salvati solo in questo browser. &ldquo;Nuovo&rdquo; = comparso negli ultimi 7 giorni. &ldquo;Calendario&rdquo; scarica un file .ics da aprire con la tua app di calendario. Il quartiere &egrave; ricavato dall&rsquo;indirizzo: passa il mouse (o tieni premuto) per vedere l&rsquo;indirizzo completo.</footer>
</div>
<script id="data" type="application/json">__DATA__</script>
<script>
(function(){
var D=JSON.parse(document.getElementById('data').textContent),E=D.events;
var WD=['domenica','luned\u00ec','marted\u00ec','mercoled\u00ec','gioved\u00ec','venerd\u00ec','sabato'];
var MON=['gennaio','febbraio','marzo','aprile','maggio','giugno','luglio','agosto','settembre','ottobre','novembre','dicembre'];
var $=function(id){return document.getElementById(id)};
var TODAY=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Madrid'}).format(new Date());
function addDays(iso,n){var d=new Date(iso+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)}
function cap(s){return s.charAt(0).toUpperCase()+s.slice(1)}
function isNew(e){return e.first_seen>=addDays(TODAY,-7)}
var mem={};
var store={get:function(k){try{var v=localStorage.getItem(k);if(v!==null)return JSON.parse(v)||{}}catch(x){}return mem[k]||{}},set:function(k,v){mem[k]=v;try{localStorage.setItem(k,JSON.stringify(v))}catch(x){}}};
var fav=store.get('bcn_fav'),skip=store.get('bcn_skip');
var st={q:'',src:null,time:'all',onlyNew:false,saved:false,hideSkip:true,cal:null};
var focusKey=null;
var reduce=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;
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

/* ---- .ics ---- */
function icsEsc(s){return String(s||'').replace(/\\/g,'\\\\').replace(/;/g,'\\;').replace(/,/g,'\\,').replace(/\r?\n/g,'\\n')}
function icsFold(line){var out=[],s=line;while(s.length>66){out.push(s.slice(0,66));s=' '+s.slice(66)}out.push(s);return out.join('\r\n')}
function icsDate(d){return d.toISOString().replace(/[-:]/g,'').replace(/\.\d+Z$/,'Z')}
function slug(s){return s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'').slice(0,60)||'evento'}
function makeIcs(e){
 var s=new Date(e.start),en=e.end?new Date(e.end):new Date(s.getTime()+2*3600*1000);
 var desc=[e.organizer?'Organizzatore: '+e.organizer:'','Fonte: '+e.source,e.url].filter(Boolean).join('\n');
 var L=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//claude-bcn-watch//IT','CALSCALE:GREGORIAN','METHOD:PUBLISH','BEGIN:VEVENT',
  'UID:'+icsEsc(e.url)+'@bcn-watch','DTSTAMP:'+icsDate(new Date()),'DTSTART:'+icsDate(s),'DTEND:'+icsDate(en),
  'SUMMARY:'+icsEsc(e.name)];
 if(e.where)L.push('LOCATION:'+icsEsc(e.where));
 L.push('URL:'+e.url,'DESCRIPTION:'+icsEsc(desc),'END:VEVENT','END:VCALENDAR');
 return L.map(icsFold).join('\r\n')+'\r\n'}
function downloadIcs(e){
 var txt=makeIcs(e),name=slug(e.name)+'.ics';
 try{var u=URL.createObjectURL(new Blob([txt],{type:'text/calendar;charset=utf-8'}));var a=document.createElement('a');a.href=u;a.download=name;document.body.appendChild(a);a.click();document.body.removeChild(a);setTimeout(function(){URL.revokeObjectURL(u)},4000)}
 catch(x){window.open('data:text/calendar;charset=utf-8,'+encodeURIComponent(txt))}}

/* ---- elenco ---- */
function persist(){store.set('bcn_fav',fav);store.set('bcn_skip',skip)}
function row(e){
 var li=el('li','ev'+(skip[e.url]?' skipped':''));
 var a=el('a','title',e.name);a.href=e.url;a.target='_blank';a.rel='noopener noreferrer';li.appendChild(a);
 var m=el('p','meta'),first=true;
 function add(n){if(!first)m.appendChild(document.createTextNode(' \u00b7 '));first=false;m.appendChild(n)}
 if(isNew(e))add(el('span','new','Nuovo'));
 add(el('b',null,e.time));
 if(e.organizer&&e.organizer!==e.source&&e.name.toLowerCase().indexOf(e.organizer.toLowerCase())<0)add(el('span',null,e.organizer));
 if(e.barrio){var b=el('span',null,e.barrio);if(e.where)b.title=e.where;add(b)}
 add(el('span',null,e.source));
 li.appendChild(m);
 var acts=el('div','acts');
 [['Mi interessa',fav],['Salta',skip]].forEach(function(p){
  var on=!!p[1][e.url],b=el('button','btn');
  if(p[0]==='Mi interessa'){var h=el('span',null,on?'\u2665 ':'\u2661 ');h.setAttribute('aria-hidden','true');b.appendChild(h)}
  b.appendChild(document.createTextNode(p[0]));b.setAttribute('aria-pressed',String(on));b.dataset.fk=p[0]+e.url;
  b.onclick=function(){var n=!p[1][e.url];if(n){p[1][e.url]=1;delete (p[0]==='Salta'?fav:skip)[e.url]}else delete p[1][e.url];persist();focusKey=b.dataset.fk;render()};
  acts.appendChild(b)});
 var c=el('button','btn','Calendario');c.setAttribute('aria-label','Aggiungi al calendario: '+e.name);c.onclick=function(){downloadIcs(e)};acts.appendChild(c);
 li.appendChild(acts);return li}
function visible(){
 var end=st.time==='week'?addDays(TODAY,6):st.time==='two'?addDays(TODAY,13):'9999';
 return E.filter(function(e){
  if(e.date<TODAY||e.date>end)return false;
  if(st.src&&e.source!==st.src)return false;
  if(st.onlyNew&&!isNew(e))return false;
  if(st.saved)return !!fav[e.url];
  if(st.hideSkip&&skip[e.url])return false;
  if(st.q&&(e.name+' '+e.organizer+' '+e.where+' '+e.barrio).toLowerCase().indexOf(st.q)<0)return false;
  return true})}
function longDay(iso){var d=new Date(iso+'T12:00:00Z');return WD[d.getUTCDay()]+' '+d.getUTCDate()+' '+MON[d.getUTCMonth()]}
function goDay(iso){
 var t=$('d-'+iso);if(!t)return;
 t.scrollIntoView({behavior:reduce?'auto':'smooth',block:'start'});
 try{t.focus({preventScroll:true})}catch(x){t.focus()}
 t.classList.remove('flash');void t.offsetWidth;t.classList.add('flash');
 setTimeout(function(){t.classList.remove('flash')},1800)}

/* ---- calendario mensile ---- */
function renderCal(rows){
 var by={},months=[],cm=TODAY.slice(0,7);
 rows.forEach(function(e){var m=e.date.slice(0,7);var o=by[e.date]||(by[e.date]={n:0,fav:false});o.n++;if(fav[e.url])o.fav=true;if(months.indexOf(m)<0)months.push(m)});
 if(!months.length)months=[cm];
 months.sort();
 if(months.indexOf(st.cal)<0)st.cal=months.filter(function(m){return m>=cm})[0]||months[months.length-1];
 var i=months.indexOf(st.cal),y=+st.cal.slice(0,4),mo=+st.cal.slice(5,7)-1;
 $('calt').textContent=cap(MON[mo])+' '+y;
 var nav=$('calnav');nav.textContent='';
 [['\u2039','Mese precedente',i-1,'cal-prev'],['\u203a','Mese successivo',i+1,'cal-next']].forEach(function(p){
  var b=el('button','navb',p[0]);b.setAttribute('aria-label',p[1]);b.dataset.fk=p[3];b.disabled=!months[p[2]];
  b.onclick=function(){st.cal=months[p[2]];focusKey=p[3];render()};nav.appendChild(b)});
 var g=$('grid');g.textContent='';
 ['L','M','M','G','V','S','D'].forEach(function(w,k){var s=el('span','wd',w);s.setAttribute('aria-hidden','true');g.appendChild(s)});
 var lead=(new Date(Date.UTC(y,mo,1)).getUTCDay()+6)%7,dim=new Date(Date.UTC(y,mo+1,0)).getUTCDate();
 for(var k=0;k<lead;k++)g.appendChild(el('span'));
 for(var d=1;d<=dim;d++){
  var iso=st.cal+'-'+(d<10?'0':'')+d,info=by[iso],c;
  if(info){
   c=el('button','cd'+(iso===TODAY?' today':''),String(d));
   c.setAttribute('aria-label',d+' '+MON[mo]+', '+info.n+(info.n===1?' evento':' eventi')+(info.fav?', ti interessa':'')+(iso===TODAY?', oggi':''));
   c.appendChild(el('i',info.fav?'fav':''));
   (function(x){c.onclick=function(){goDay(x)}})(iso);
  }else{
   c=el('span','cd'+(iso===TODAY?' today':''),String(d));
   if(iso===TODAY)c.setAttribute('aria-label',d+' '+MON[mo]+', oggi, nessun evento');
  }
  g.appendChild(c)}}

function render(){
 var rows=visible(),box=$('list');
 renderCal(rows);
 box.textContent='';
 $('status').textContent=rows.length+(rows.length===1?' evento':' eventi');
 if(!rows.length){box.appendChild(el('p','empty',st.saved?'Nessun evento salvato: tocca \u201cMi interessa\u201d su un evento per ritrovarlo qui.':'Nessun evento con questi filtri. Prova ad allargare il periodo o a togliere qualche filtro.'))}
 else{
  var cur=null,curM=null,ul=null;
  rows.forEach(function(e){
   if(e.date.slice(0,7)!==curM){curM=e.date.slice(0,7);box.appendChild(el('h2','month',cap(MON[+curM.slice(5,7)-1])+' '+curM.slice(0,4)))}
   if(e.date!==cur){
    cur=e.date;
    var sec=el('section','day');sec.id='d-'+cur;sec.tabIndex=-1;
    var h=el('h3','dh'),dt=new Date(cur+'T12:00:00Z');
    h.appendChild(el('span','sr',cap(longDay(cur))+(cur===TODAY?' (oggi)':cur===addDays(TODAY,1)?' (domani)':'')));
    var vis=el('span');vis.setAttribute('aria-hidden','true');
    vis.appendChild(el('span','dnum',String(dt.getUTCDate())));
    vis.appendChild(el('span','dmon',MON[dt.getUTCMonth()].slice(0,3)));
    vis.appendChild(el('span','dtag'+((cur===TODAY||cur===addDays(TODAY,1))?'':' wk'),cur===TODAY?'Oggi':cur===addDays(TODAY,1)?'Domani':WD[dt.getUTCDay()].slice(0,3)));
    h.appendChild(vis);sec.appendChild(h);
    ul=el('ul','evs');sec.appendChild(ul);box.appendChild(sec)}
   ul.appendChild(row(e))})}
 if(focusKey){var f=document.querySelectorAll('[data-fk]');for(var i=0;i<f.length;i++){if(f[i].dataset.fk===focusKey&&!f[i].disabled){f[i].focus({preventScroll:true});break}}focusKey=null}}
(function(){var d=$('calwrap'),mq=window.matchMedia('(max-width:560px)');
 function sync(){if(mq.matches)d.removeAttribute('open');else d.setAttribute('open','')}
 sync();if(mq.addEventListener)mq.addEventListener('change',sync);else if(mq.addListener)mq.addListener(sync);
 d.addEventListener('toggle',function(){if(!mq.matches&&!d.open)d.open=true});})();
render();
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
