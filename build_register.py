#!/usr/bin/env python3
"""
The memory register — a self-contained, frozen-design renderer for Claude Code's
file-based memories.

Scans every memory store on this machine (`<claude-config>/projects/*/memory/*.md`),
reads each memory's frontmatter + body + creation date, and renders a single
self-contained HTML page: an accession timeline ribbon, type/store stats, live
search + filter chips, a light/dark theme toggle, and one card per memory.

The visual design is BAKED IN here on purpose. Re-running only refreshes the
data — the look and feel never drift. Stdlib only; no third-party packages.

Usage:
    python3 build_register.py                 # write to ~/memory-register.html and open it
    python3 build_register.py --out FILE      # choose the output path
    python3 build_register.py --no-open       # don't launch a browser
    python3 build_register.py --config-dir D  # point at a different .claude dir

Portable by design: the home directory and the Claude config dir are resolved at
runtime (honoring $CLAUDE_CONFIG_DIR), so the same script works on any machine.
"""

import argparse
import datetime
import hashlib
import html
import http.server
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Design tokens — type → accent colour (dark-theme hex; the CSS recolours for light)
# ---------------------------------------------------------------------------
TYPE_HEX = {
    "feedback":  "#E2A23E",
    "project":   "#5BC477",
    "reference": "#3FB8B2",
    "user":      "#9D8DEA",
    "note":      "#8499A4",
}
KNOWN_TYPES = list(TYPE_HEX)              # also defines stable ordering for ties
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# Inline icons for the folders bulk toggles (stroke currentColor → inherit theme/hover).
_SVG = ('<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round">')
ICON_ALL = _SVG + '<rect x="1.6" y="1.6" width="12.8" height="12.8" rx="3"/><path d="M4.6 8.2l2.3 2.3 4.5-4.9"/></svg>'
ICON_NONE = _SVG + '<rect x="1.6" y="1.6" width="12.8" height="12.8" rx="3"/></svg>'

# ---------------------------------------------------------------------------
# Frozen template fragments (CSS + JS) — copied verbatim from the original
# hand-built register so the rendering is byte-stable. Do not reformat.
# ---------------------------------------------------------------------------
PREPAINT_JS = (
    "(function(){try{var t=localStorage.getItem('mem-theme');"
    "document.documentElement.setAttribute('data-theme',t==='light'?'light':'dark');}"
    "catch(e){document.documentElement.setAttribute('data-theme','dark');}})();"
)

CSS = r"""
:root, [data-theme="dark"] {
  color-scheme:dark;
  --serif:"Iowan Old Style","Charter","Hoefler Text",Georgia,"Times New Roman",serif;
  --sans:-apple-system,BlinkMacSystemFont,"Helvetica Neue","Segoe UI",Arial,sans-serif;
  --mono:"JetBrains Mono","SF Mono",ui-monospace,Menlo,Consolas,monospace;
  --radius:8px; --max-w:1120px;
  --bg:#0F171B; --panel:#18242A; --panel-2:#1E2C33; --border:#2A3B43;
  --text:#E7EEF0; --dim:#8FA4AC; --faint:#5E727A;
  --ref:#3FB8B2; --fb:#E2A23E; --proj:#5BC477; --user:#9D8DEA; --note:#8499A4;
  --chip-on:#0E151A; --shadow:0 1px 0 rgba(0,0,0,.4); --search-bg:#101B20;
  --hero-bg:#0B1116; --hero-text:#EAF1F2; --hero-dim:#93A6AD; --hero-faint:#5A6D75; --hero-border:#21303A;
}
[data-theme="light"] {
  color-scheme:light;
  --bg:#EAEFEE; --panel:#FFFFFF; --panel-2:#F3F6F5; --border:#D8E0DE;
  --text:#16242B; --dim:#56676E; --faint:#8B9A95;
  --ref:#2C7C79; --fb:#A2701B; --proj:#2C8048; --user:#574AA0; --note:#566872;
  --chip-on:#FFFFFF; --shadow:0 1px 2px rgba(20,40,45,.08); --search-bg:#FFFFFF;
  --hero-bg:#F4F7F6; --hero-text:#16242B; --hero-dim:#56676E; --hero-faint:#8B9A95; --hero-border:#DDE4E2;
}
* { box-sizing:border-box; }
html { -webkit-text-size-adjust:100%; }
body { margin:0; background:var(--bg); color:var(--text); font-family:var(--sans);
       line-height:1.55; font-size:16px; transition:background .25s ease, color .25s ease; }
.page { max-width:var(--max-w); margin:0 auto; padding:40px 32px; }
a { color:var(--ref); text-decoration:none; }
a:hover { text-decoration:underline; }
code { font-family:var(--mono); font-size:.85em;
  background:color-mix(in srgb, var(--text) 8%, transparent); padding:1px 5px; border-radius:4px; }

/* type-hue carrier: any .t-* element exposes --hue, consumed by tags/stripes/chips */
.t-reference { --hue:var(--ref); }
.t-feedback  { --hue:var(--fb); }
.t-project   { --hue:var(--proj); }
.t-user      { --hue:var(--user); }
.t-note      { --hue:var(--note); }

/* ---- hero (always a deep ink band, both themes) ---- */
.hero { background:var(--hero-bg); color:var(--hero-text); border-bottom:1px solid var(--hero-border); }
.hero-inner { position:relative; padding-top:46px; padding-bottom:42px; }
.eyebrow { font-family:var(--mono); font-size:11.5px; letter-spacing:.16em; text-transform:uppercase; color:var(--hero-faint); }
.hero h1 { margin:.3em 0 0; font-family:var(--serif); font-weight:600; font-size:46px; line-height:1.02; letter-spacing:-.01em; }
.hero .sub { margin:14px 0 0; max-width:680px; color:var(--hero-dim); font-size:16.5px; }
.theme-toggle { position:absolute; top:20px; right:0; font-family:var(--mono); font-size:12px;
  color:var(--hero-dim); background:transparent; border:1px solid var(--hero-border);
  border-radius:20px; padding:6px 13px; cursor:pointer; transition:border-color .2s, color .2s; }
.theme-toggle:hover { color:var(--hero-text); border-color:var(--hero-dim); }

/* ---- recall ribbon (signature): accession timeline ---- */
.ribbon-wrap { margin:30px 0 6px; }
.ribbon { position:relative; height:56px; border-bottom:1px solid var(--hero-border); }
.tick { position:absolute; top:6px; bottom:1px; width:2px; transform:translateX(-1px); border-radius:1px;
  opacity:.55; mix-blend-mode:screen; transform-origin:bottom; animation:tickIn .5s ease-out both; }
@keyframes tickIn { from { transform:translateX(-1px) scaleY(0); opacity:0; }
                    to   { transform:translateX(-1px) scaleY(1); opacity:.55; } }
[data-theme="light"] .tick { mix-blend-mode:multiply; }
.ribbon-axis { position:relative; height:15px; margin-top:3px; }
.mo { position:absolute; font-family:var(--mono); font-size:10px; color:var(--hero-faint); white-space:nowrap; }

/* ---- hero stats + prompt ---- */
.stats { margin-top:20px; font-family:var(--mono); font-size:12.5px; line-height:1.85; color:var(--hero-dim); }
.stats .lbl { display:inline-block; min-width:62px; color:var(--hero-faint); }
details.prompt { margin-top:22px; max-width:760px; background:rgba(255,255,255,.05);
  border:1px solid var(--hero-border); border-radius:var(--radius); }
details.prompt summary { cursor:pointer; padding:10px 15px; font-family:var(--mono); font-size:12px; color:var(--hero-dim); user-select:none; }
details.prompt[open] summary { border-bottom:1px solid var(--hero-border); }
details.prompt .body { padding:13px 17px; color:var(--hero-dim); font-size:13px; line-height:1.7; white-space:pre-wrap; font-family:var(--mono); }

/* ---- toolbar ---- */
.toolbar { position:sticky; top:0; z-index:6; background:var(--bg); padding:14px 0 13px; transition:background .25s ease; }
.toolbar-row { display:flex; gap:10px; align-items:center; flex-wrap:wrap; }
.search { flex:1 1 240px; min-width:170px; font-family:var(--mono); font-size:13px; color:var(--text);
  background:var(--search-bg); border:1px solid var(--border); border-radius:20px; padding:8px 15px; outline:none; transition:border-color .2s; }
.search::placeholder { color:var(--faint); }
.search:focus { border-color:var(--ref); }
.btn { font-family:var(--mono); font-size:12.5px; padding:8px 14px; border-radius:20px; cursor:pointer;
  border:1px solid var(--ref); background:var(--ref); color:var(--chip-on); font-weight:600; }
.btn:hover { filter:brightness(1.08); }
.btn.ghost { background:transparent; color:var(--ref); }
.btn.ghost:hover { background:color-mix(in srgb, var(--ref) 12%, transparent); filter:none; }
.vis-count { font-family:var(--mono); font-size:12px; color:var(--dim); margin-left:auto; }
.filters { display:flex; flex-wrap:wrap; gap:7px; margin-top:11px; align-items:center; }
.filter-label { font-family:var(--mono); font-size:10.5px; text-transform:uppercase; letter-spacing:.08em; color:var(--faint); min-width:54px; }
.filter-bulk-group { display:inline-flex; align-items:center; gap:6px; margin-left:6px; }
.filter-bulk { display:inline-flex; align-items:center; gap:4px; font-family:var(--mono); font-size:10.5px;
  text-transform:uppercase; letter-spacing:.06em; color:var(--faint); background:transparent; border:0;
  cursor:pointer; padding:2px 3px; }
.filter-bulk svg { width:11px; height:11px; flex:none; }
.filter-bulk:hover { color:var(--ref); }
.filter-sep { color:var(--faint); opacity:.5; font-size:10px; user-select:none; }
.chip { font-family:var(--mono); font-size:12px; padding:4px 11px; border-radius:20px; cursor:pointer; user-select:none;
  border:1px solid var(--border); background:transparent; color:var(--dim); transition:background .15s, color .15s, border-color .15s; }
.chip-n { opacity:.7; }
.chip:not(.active) { text-decoration:line-through; opacity:.7; }
.chip-store.active { background:color-mix(in srgb, var(--text) 12%, transparent); color:var(--text); border-color:color-mix(in srgb, var(--text) 22%, transparent); }
.chip-type.active { background:var(--hue); border-color:var(--hue); color:var(--chip-on); }
.chip-type:not(.active) { color:var(--hue); border-color:color-mix(in srgb, var(--hue) 40%, transparent); }

/* ---- memory cards ---- */
#memlist { margin-top:18px; }
.mem { background:var(--panel); border:1px solid var(--border); border-left:3px solid var(--hue);
  border-radius:var(--radius); padding:15px 18px; margin:11px 0; box-shadow:var(--shadow); transition:border-color .15s; }
.mem:hover { border-color:color-mix(in srgb, var(--hue) 55%, var(--border)); }
.mem-head { display:flex; align-items:baseline; flex-wrap:wrap; gap:8px 12px; }
.mem-name { font-family:var(--mono); font-size:15px; font-weight:600; color:var(--text); flex:1 1 auto; word-break:break-word; }
.mem-meta { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.tag { font-family:var(--mono); font-size:10.5px; font-weight:600; padding:2px 9px; border-radius:20px; text-transform:lowercase;
  color:var(--hue); background:color-mix(in srgb, var(--hue) 15%, transparent); border:1px solid color-mix(in srgb, var(--hue) 38%, transparent); }
.store-chip { font-family:var(--mono); font-size:11px; color:var(--dim);
  background:color-mix(in srgb, var(--text) 7%, transparent); border:1px solid var(--border); border-radius:5px; padding:1px 8px; }
.mem-age { font-family:var(--mono); font-size:11px; color:var(--faint); }
.mem-desc { margin:9px 0 0; font-size:14.5px; color:var(--text); }
details.mem-body { margin-top:10px; }
details.mem-body summary { cursor:pointer; font-family:var(--mono); font-size:11.5px; color:var(--hue); user-select:none; width:max-content; }
details.mem-body summary:hover { text-decoration:underline; }
details.mem-body pre { white-space:pre-wrap; word-wrap:break-word; background:var(--panel-2); border:1px solid var(--border);
  border-radius:6px; padding:13px 15px; font-family:var(--mono);
  font-size:12.5px; line-height:1.6; color:var(--text); margin-top:10px; overflow-x:auto; }

/* ---- footer ---- */
footer { max-width:var(--max-w); margin:54px auto 0; padding:18px 32px 44px;
  border-top:1px solid var(--border); font-family:var(--mono); font-size:11.5px; color:var(--faint); }

/* ---- focus, motion, responsive ---- */
:focus-visible { outline:2px solid var(--ref); outline-offset:2px; }
@media (prefers-reduced-motion: reduce) { *, .tick { animation:none !important; transition:none !important; } }
@media (max-width:640px) {
  .page { padding:28px 18px; }
  .hero h1 { font-size:34px; }
  .hero-inner { padding-top:56px; }
  .vis-count { margin-left:0; width:100%; }
  footer { padding:18px 18px 34px; }
}
"""

MAIN_JS = r"""
(function () {
  var allOpen = false;
  var toggleBtn = document.getElementById('toggleAll');
  toggleBtn.addEventListener('click', function () {
    allOpen = !allOpen;
    document.querySelectorAll('details.mem-body').forEach(function (d) { d.open = allOpen; });
    toggleBtn.textContent = allOpen ? 'Collapse all' : 'Expand all';
  });

  var oldestFirst = true;
  var sortBtn = document.getElementById('sortBtn');
  var list = document.getElementById('memlist');
  function applySort() {
    var cards = Array.prototype.slice.call(list.querySelectorAll('.mem'));
    cards.sort(function (a, b) {
      var ta = +a.getAttribute('data-ts'), tb = +b.getAttribute('data-ts');
      if (ta !== tb) return oldestFirst ? ta - tb : tb - ta;
      return a.getAttribute('data-name').localeCompare(b.getAttribute('data-name'));
    });
    cards.forEach(function (c) { list.appendChild(c); });
    sortBtn.textContent = oldestFirst ? 'Oldest first ▼' : 'Newest first ▲';
  }
  sortBtn.addEventListener('click', function () { oldestFirst = !oldestFirst; applySort(); });
  applySort();

  var visEl = document.getElementById('visCount');
  var searchEl = document.getElementById('search');
  var active = { store: {}, type: {} };
  var query = '';
  function wire(sel, dim, attr) {
    document.querySelectorAll(sel).forEach(function (c) {
      active[dim][c.getAttribute(attr)] = true;
      c.addEventListener('click', function () {
        var k = c.getAttribute(attr);
        active[dim][k] = !active[dim][k];
        c.classList.toggle('active', active[dim][k]);
        refresh();
      });
    });
  }
  function txt(card) { if (!card._txt) { card._txt = card.textContent.toLowerCase(); } return card._txt; }
  function refresh() {
    var shown = 0, total = 0;
    list.querySelectorAll('.mem').forEach(function (card) {
      total++;
      var on = active.store[card.getAttribute('data-store')]
            && active.type[card.getAttribute('data-type')]
            && (query === '' || txt(card).indexOf(query) >= 0);
      card.style.display = on ? '' : 'none';
      if (on) shown++;
    });
    visEl.textContent = shown + ' of ' + total + ' shown';
  }
  wire('.chip-store', 'store', 'data-store');
  wire('.chip-type', 'type', 'data-type');
  var ATTR = { store: 'data-store', type: 'data-type' };
  document.querySelectorAll('.filter-bulk').forEach(function (b) {
    b.addEventListener('click', function () {
      var dim = b.getAttribute('data-dim'), on = b.getAttribute('data-act') === 'all';
      var sel = dim === 'store' ? '.chip-store' : '.chip-type';
      document.querySelectorAll(sel).forEach(function (c) {
        active[dim][c.getAttribute(ATTR[dim])] = on;
        c.classList.toggle('active', on);
      });
      refresh();
    });
  });
  if (searchEl) { searchEl.addEventListener('input', function () { query = this.value.trim().toLowerCase(); refresh(); }); }
  refresh();
})();

(function () {
  var btn = document.getElementById('themeBtn');
  function label() {
    var t = document.documentElement.getAttribute('data-theme');
    btn.textContent = t === 'dark' ? '☀ Light' : '☾ Dark';
    btn.setAttribute('aria-label', t === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
  }
  btn.addEventListener('click', function () {
    var t = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', t);
    try { localStorage.setItem('mem-theme', t); } catch (e) {}
    label();
  });
  label();
})();
"""

# Injected only in --serve mode: poll /rev and reload when the server rebuilds
# (data or template changed). A failed poll = server mid-restart; keep trying.
LIVE_JS = r"""
(function () {
  var rev = "__REV__";
  setInterval(function () {
    fetch('/rev', { cache: 'no-store' })
      .then(function (r) { return r.text(); })
      .then(function (t) { t = (t || '').trim(); if (t && t !== rev) location.reload(); })
      .catch(function () {});
  }, 1000);
})();
"""


# ---------------------------------------------------------------------------
# Data collection
# ---------------------------------------------------------------------------
def resolve_config_dir(override):
    """Locate the Claude config dir, honoring --config-dir then $CLAUDE_CONFIG_DIR."""
    if override:
        return Path(override).expanduser()
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    if env:
        # CLAUDE_CONFIG_DIR may list several dirs; the first is primary.
        return Path(env.split(os.pathsep)[0]).expanduser()
    return Path.home() / ".claude"


def decode_project_dir(name):
    """Invert Claude Code's project-dir encoding (path separators -> '-').

    Dashes are ambiguous (a real dir can contain '-'), so resolve greedily
    against the filesystem: descend whenever the prefix-so-far is a real dir,
    otherwise treat the next token as part of the same segment. Falls back to a
    plain decode when the original path no longer exists on disk.
    """
    toks = name.lstrip("-").split("-")
    if not toks:
        return name
    path = os.sep
    cur = toks[0]
    for tok in toks[1:]:
        if os.path.isdir(os.path.join(path, cur)):
            path = os.path.join(path, cur)
            cur = tok
        else:
            cur = cur + "-" + tok
    return os.path.join(path, cur)


def file_date(path):
    """(unix_ts, date) of a memory's creation. Birthtime where the OS exposes
    it (macOS/BSD, Linux on new-enough Python), else modification time."""
    st = path.stat()
    ts = getattr(st, "st_birthtime", None)
    if not ts or ts <= 0:
        ts = st.st_mtime
    return int(ts), datetime.date.fromtimestamp(ts)


def parse_memory(path):
    """Pull name / description / type / body out of a memory file.

    Handles both the frontmatter format (--- name/description/metadata.type ---)
    and bare legacy notes (no frontmatter: name from filename, description from
    the first line, type defaults to 'note'). No YAML dependency."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    name = desc = mtype = None
    body = raw
    if raw.lstrip().startswith("---"):
        start = raw.index("---")
        end = raw.find("\n---", start + 3)
        if end != -1:
            fm = raw[start + 3:end]
            body = raw[end + 4:].lstrip("\n")
            after = body.find("\n")  # the closing '---' line may have trailing chars
            if body.startswith("-") and after != -1:
                body = body[after + 1:]
            for line in fm.splitlines():
                s = line.strip()
                if name is None and s.startswith("name:"):
                    name = s[5:].strip()
                elif desc is None and s.startswith("description:"):
                    desc = s[12:].strip()
                elif mtype is None and s.startswith("type:"):
                    mtype = s[5:].strip()

    def unquote(v):
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        return v.strip()

    name = unquote(name) if name else path.stem
    mtype = (unquote(mtype).lower() if mtype else "note") or "note"
    if not desc:
        for line in body.splitlines():
            line = line.strip()
            if line:
                desc = line.lstrip("#").strip()
                break
    desc = unquote(desc) if desc else ""
    return {"name": name, "desc": desc, "type": mtype, "body": body.strip()}


def collect(config_dir):
    """Walk every projects/*/memory store. Returns (memories, store_counts,
    empty_store_names)."""
    home = str(Path.home())
    projects = config_dir / "projects"
    memories = []
    store_counts = {}
    empty = []
    used_names = {}

    if not projects.is_dir():
        return memories, store_counts, empty

    for proj in sorted(projects.iterdir()):
        memdir = proj / "memory"
        if not memdir.is_dir():
            continue
        real = decode_project_dir(proj.name)
        if os.path.normpath(real) == os.path.normpath(home):
            continue  # the bare home session is not a real project store
        store = os.path.basename(real.rstrip(os.sep)) or proj.name
        # disambiguate collisions (e.g. repos/core vs worktrees) by prefixing parent
        if store in used_names and used_names[store] != proj.name:
            parent = os.path.basename(os.path.dirname(real.rstrip(os.sep)))
            if parent:
                store = parent + "-" + store
        used_names[store] = proj.name

        files = [f for f in memdir.glob("*.md") if f.name != "MEMORY.md"]
        if not files:
            empty.append(store)
            continue
        for f in files:
            try:
                mem = parse_memory(f)
                ts, date = file_date(f)
            except OSError:
                continue
            mem.update(store=store, ts=ts, date=date)
            memories.append(mem)
            store_counts[store] = store_counts.get(store, 0) + 1

    return memories, store_counts, sorted(empty)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def esc(s):
    return html.escape(str(s), quote=True)


def hue_class(mtype):
    return mtype if mtype in TYPE_HEX else "note"


def month_axis(min_ts, max_ts):
    """Month labels positioned along the [min,max] span. The first label sits at
    0% carrying the start month; each subsequent 1st-of-month gets its true
    position."""
    min_dt = datetime.datetime.fromtimestamp(min_ts)
    max_dt = datetime.datetime.fromtimestamp(max_ts)
    span = max_ts - min_ts
    labels = [(0.0, MONTHS[min_dt.month - 1])]
    if span <= 0:
        return labels
    y, m = min_dt.year, min_dt.month
    while True:
        m += 1
        if m > 12:
            m, y = 1, y + 1
        first = datetime.datetime(y, m, 1)
        if first > max_dt:
            break
        pos = (first.timestamp() - min_ts) / span * 100.0
        labels.append((pos, MONTHS[m - 1]))
    return labels


def render(memories, store_counts, empty, gen_date, config_label, live_rev=None):
    total = len(memories)
    span_min = min((m["ts"] for m in memories), default=0)
    span_max = max((m["ts"] for m in memories), default=0)
    span = span_max - span_min

    # ordering: counts descending, stable tie-break by known order / name
    type_counts = {}
    for m in memories:
        type_counts[m["type"]] = type_counts.get(m["type"], 0) + 1

    def type_key(t):
        return (-type_counts[t], KNOWN_TYPES.index(t) if t in KNOWN_TYPES else 99, t)
    types_ordered = sorted(type_counts, key=type_key)
    stores_ordered = sorted(store_counts, key=lambda s: (-store_counts[s], s))

    def pos_of(ts):
        return 0.0 if span <= 0 else (ts - span_min) / span * 100.0

    # --- ribbon ticks (chronological) ---
    ticks = []
    for m in sorted(memories, key=lambda x: (x["ts"], x["name"])):
        left = pos_of(m["ts"])
        delay = round(left * 4.8)
        color = TYPE_HEX.get(m["type"], TYPE_HEX["note"])
        title = esc(m["name"] + " · " + m["date"].isoformat())
        ticks.append(
            f'<span class="tick" style="left:{left:.3f}%;background:{color};'
            f'animation-delay:{delay}ms" title="{title}"></span>'
        )
    axis = "".join(
        f'<span class="mo" style="left:{pos:.3f}%">{lab}</span>'
        for pos, lab in (month_axis(span_min, span_max) if total else [])
    )

    # --- stats block ---
    type_bits = " &middot; ".join(
        f'<span style="color:{TYPE_HEX.get(t, TYPE_HEX["note"])}">{type_counts[t]} {esc(t)}</span>'
        for t in types_ordered
    )
    store_bits = " &middot; ".join(f"{esc(s)} {store_counts[s]}" for s in stores_ordered)
    stats = (
        f'<span class="lbl">total</span> {total} memories'
        + (f" &middot; {type_bits}" if type_bits else "")
        + f'<br>\n        <span class="lbl">by store</span> {store_bits}'
    )
    if empty:
        stats += f'<br>\n        <span class="lbl">empty</span> ' + ", ".join(esc(s) for s in empty)

    # --- filter chips ---
    store_chips = "".join(
        f'<button class="chip chip-store active" type="button" data-store="{esc(s)}">'
        f'{esc(s)} <span class="chip-n">{store_counts[s]}</span></button>'
        for s in stores_ordered
    )
    type_chips = "".join(
        f'<button class="chip chip-type t-{hue_class(t)} active" type="button" data-type="{esc(t)}">'
        f'{esc(t)} <span class="chip-n">{type_counts[t]}</span></button>'
        for t in types_ordered
    )
    folders_bulk = (
        '<span class="filter-bulk-group">'
        f'<button class="filter-bulk" type="button" data-dim="store" data-act="all">{ICON_ALL}all</button>'
        '<span class="filter-sep">/</span>'
        f'<button class="filter-bulk" type="button" data-dim="store" data-act="none">{ICON_NONE}none</button>'
        '</span>'
    )

    # --- cards (oldest first in source; JS keeps it in sync) ---
    cards = []
    for m in sorted(memories, key=lambda x: (x["ts"], x["name"])):
        age = (gen_date - m["date"]).days
        age_txt = f"{age} day{'s' if age != 1 else ''} old"
        hc = hue_class(m["type"])
        cards.append(
            f'<article class="mem t-{hc}" data-ts="{m["ts"]}" data-name="{esc(m["name"])}"'
            f' data-store="{esc(m["store"])}" data-type="{esc(m["type"])}">'
            f'<header class="mem-head"><span class="mem-name">{esc(m["name"])}</span>'
            f'<span class="mem-meta"><span class="tag t-{hc}">{esc(m["type"])}</span>'
            f'<span class="store-chip">{esc(m["store"])}</span>'
            f'<time class="mem-age">{m["date"].isoformat()} &middot; {age_txt}</time></span></header>'
            f'<p class="mem-desc">{esc(m["desc"])}</p>'
            f'<details class="mem-body"><summary>Full memory</summary>'
            f'<pre>{esc(m["body"])}</pre></details></article>'
        )

    live_script = (
        "<script>" + LIVE_JS.replace("__REV__", esc(str(live_rev))) + "</script>"
        if live_rev is not None else ""
    )

    n_stores = len(stores_ordered)
    footer = (
        f"The memory register &middot; read live from {esc(config_label)}/projects/*/memory "
        f"&middot; {total} entries across {n_stores} store{'s' if n_stores != 1 else ''} "
        f"&middot; generated {gen_date.isoformat()}"
    )

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Memory register</title>
<script>
{PREPAINT_JS}
</script>
<style>
{CSS}
</style>
</head>
<body>
  <header class="hero">
    <div class="page hero-inner">
      <button class="theme-toggle" id="themeBtn" type="button"></button>
      <div class="eyebrow">Claude Code &middot; file-based memory</div>
      <h1>The memory register</h1>
      <p class="sub">Every fact Claude keeps on file — gathered from the memory store of every project living under your {esc(config_label)} home, read live from disk and laid out oldest first, the way it accumulated.</p>
      <div class="ribbon-wrap">
        <div class="ribbon">{''.join(ticks)}</div>
        <div class="ribbon-axis">{axis}</div>
      </div>
      <div class="stats">
        {stats}
      </div>
    </div>
  </header>
  <main class="page">
    <div class="toolbar">
      <div class="toolbar-row">
        <input class="search" id="search" type="search" placeholder="Search names, descriptions, bodies…" aria-label="Search memories">
        <button class="btn" id="sortBtn" type="button">Oldest first &#9660;</button>
        <button class="btn ghost" id="toggleAll" type="button">Expand all</button>
        <span class="vis-count" id="visCount"></span>
      </div>
      <div class="filters"><span class="filter-label">folders</span>{store_chips}{folders_bulk}</div>
      <div class="filters"><span class="filter-label">types</span>{type_chips}</div>
    </div>
    <div id="memlist">
    {''.join(cards)}
    </div>
  </main>
  <footer>{footer}</footer>
  <script>
{MAIN_JS}
  </script>
  {live_script}
</body>
</html>
"""


def config_label_for(config_dir):
    """Friendly config-dir label (~ for home)."""
    cd, home = str(config_dir), str(Path.home())
    return "~" + cd[len(home):] if cd.startswith(home) else cd


def build_page(config_dir, live_rev=None):
    """Collect + render in one call. Returns (html, memories, store_counts, empty)."""
    memories, store_counts, empty = collect(config_dir)
    html_doc = render(memories, store_counts, empty, datetime.date.today(),
                      config_label_for(config_dir), live_rev)
    return html_doc, memories, store_counts, empty


def _open_browser(target):
    try:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", target])
    except OSError:
        pass


def print_summary(memories, store_counts, empty):
    n_stores = len(store_counts)
    print(f"  {len(memories)} memories across {n_stores} store(s)"
          + (f"; {len(empty)} empty store(s)" if empty else ""))
    for s in sorted(store_counts, key=lambda x: (-store_counts[x], x)):
        print(f"    {store_counts[s]:>3}  {s}")


def detect_knowledge_bases(home=None):
    """Spot a personal knowledge base (Obsidian / Logseq / a notes-or-wiki dir)
    among home's immediate children. A cue for curation: durable human-facing
    notes usually belong in the KB, not in a memory (see references/curating-memories.md).
    Returns a list of (kind, Path), deduped. Cheap — only readdir's ~home."""
    home = Path(home or Path.home())
    found, seen = [], set()

    def add(kind, path):
        key = str(path)
        if key not in seen:
            seen.add(key)
            found.append((kind, path))

    if not home.is_dir():
        return found
    try:
        children = [c for c in home.iterdir() if c.is_dir()]
    except OSError:
        return found
    for d in children:
        if (d / ".obsidian").is_dir():
            add("Obsidian vault", d)
        elif (d / ".logseq").is_dir() or (d / "logseq" / "config.edn").exists():
            add("Logseq graph", d)
    # common vault-ish names that actually hold markdown
    for name in ("obsidian", "notes", "Notes", "vault", "wiki", "zettelkasten", "kb"):
        d = home / name
        if d.is_dir() and str(d) not in seen and next(d.rglob("*.md"), None):
            add("Markdown notes", d)
    return found


def print_knowledge_bases(home=None):
    home = Path(home or Path.home())
    kbs = detect_knowledge_bases(home)
    if not kbs:
        return
    print("  knowledge base detected (durable notes may belong here, not in memory):")
    for kind, p in kbs:
        s = str(p)
        label = "~" + s[len(str(home)):] if s.startswith(str(home)) else s
        print(f"    {kind}: {label}")


# ---------------------------------------------------------------------------
# Live-reload dev server
# ---------------------------------------------------------------------------
def data_signature(config_dir):
    """Fingerprint of every memory file's (path, mtime, size) — changes when a
    memory is added, removed, or edited."""
    parts = []
    projects = config_dir / "projects"
    if projects.is_dir():
        for memdir in sorted(projects.glob("*/memory")):
            for f in sorted(memdir.glob("*.md")):
                if f.name == "MEMORY.md":
                    continue
                try:
                    st = f.stat()
                    parts.append(f"{f}:{int(st.st_mtime)}:{st.st_size}")
                except OSError:
                    pass
    return hashlib.md5("\n".join(parts).encode()).hexdigest()


def serve(args):
    """Run a live dev server: serve the register and auto-reload the page when
    the memory data OR this script (style/template) changes."""
    config_dir = resolve_config_dir(args.config_dir)
    script = os.path.abspath(__file__)
    state = {"html": "", "rev": ""}
    lock = threading.Lock()

    def rebuild(reason):
        rev = str(int(time.time() * 1000))
        page, mems, stores, empty = build_page(config_dir, live_rev=rev)
        with lock:
            state["html"], state["rev"] = page, rev
        print(f"[memory-register] rebuilt ({reason}) — {len(mems)} memories", flush=True)

    rebuild("startup")

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass  # quiet

        def _send(self, body, ctype):
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/rev":
                with lock:
                    rev = state["rev"]
                self._send(rev, "text/plain; charset=utf-8")
            elif path in ("/", "/index.html"):
                with lock:
                    page = state["html"]
                self._send(page, "text/html; charset=utf-8")
            else:
                self.send_error(404)

    # bind (scan a few ports so a stale TIME_WAIT or a second instance still starts)
    srv = None
    port = args.port
    for p in range(args.port, args.port + 10):
        try:
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", p), Handler)
            port = p
            break
        except OSError:
            continue
    if srv is None:
        print(f"[memory-register] no free port near {args.port}", file=sys.stderr)
        sys.exit(1)
    url = f"http://127.0.0.1:{port}/"

    def watch():
        last_data = data_signature(config_dir)
        last_code = os.path.getmtime(script)
        while True:
            time.sleep(0.7)
            try:
                code_m = os.path.getmtime(script)
            except OSError:
                code_m = last_code
            if code_m != last_code:
                # template/style edit — re-exec so the new code is loaded fresh
                print("[memory-register] script changed — reloading…", flush=True)
                os.environ["MEMREG_REEXEC"] = "1"
                os.execv(sys.executable, [sys.executable, script] + sys.argv[1:])
            sig = data_signature(config_dir)
            if sig != last_data:
                last_data = sig
                rebuild("data changed")

    threading.Thread(target=watch, daemon=True).start()
    print(f"[memory-register] serving {url}  (live-reload on; Ctrl-C to stop)", flush=True)
    if os.environ.get("MEMREG_REEXEC") != "1":
        print_knowledge_bases()
    if os.environ.get("MEMREG_REEXEC") != "1" and not args.no_open:
        _open_browser(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[memory-register] stopped", flush=True)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description="Render the Claude Code memory register.")
    ap.add_argument("--serve", action="store_true",
                    help="run a live-reload dev server that rebuilds on data/template changes")
    ap.add_argument("--port", type=int, default=8765,
                    help="port for --serve (default: 8765)")
    ap.add_argument("--out", default=str(Path.home() / "memory-register.html"),
                    help="static output HTML path (default: ~/memory-register.html)")
    ap.add_argument("--config-dir", default=None,
                    help="Claude config dir (default: $CLAUDE_CONFIG_DIR or ~/.claude)")
    ap.add_argument("--no-open", action="store_true", help="do not open a browser")
    args = ap.parse_args(argv)

    if args.serve:
        serve(args)
        return

    config_dir = resolve_config_dir(args.config_dir)
    page, memories, store_counts, empty = build_page(config_dir)
    if not memories:
        print(f"No memories found under {config_dir}/projects/*/memory", file=sys.stderr)

    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")

    print(f"Wrote {out}")
    print_summary(memories, store_counts, empty)
    print_knowledge_bases()
    if not args.no_open:
        _open_browser(str(out))


if __name__ == "__main__":
    main()
