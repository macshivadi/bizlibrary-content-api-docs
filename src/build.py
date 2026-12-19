#!/usr/bin/env python3
"""Generate index.html for the BizLibrary Content API v1.1 docs from the live Swagger YAML.
Every endpoint, parameter, request body, response and schema on the page is read from content-api-latest-swagger.yml."""
import yaml, json, html, re, os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPEC = yaml.safe_load(open('content-api-latest-swagger.yml'))
C = SPEC['components']
BASE = SPEC['servers'][0]['url'].rstrip('/')
E = lambda s: html.escape(str(s), quote=True)
METHODS = ('get','post','put','patch','delete')

def resolve(o):
    n = 0
    while isinstance(o, dict) and '$ref' in o and n < 20:
        t = SPEC
        for p in o['$ref'].lstrip('#/').split('/'): t = t[p]
        o = t; n += 1
    return o

def refname(o):
    return o['$ref'].split('/')[-1] if isinstance(o, dict) and '$ref' in o else None

BT = chr(96)
def md(text):
    if not text: return ''
    t = html.escape(str(text).strip(), quote=False)
    t = re.sub(r'&lt;(/?(?:details|summary|code|br))&gt;', r'<\1>', t)
    t = re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', r'<a href="\2" target="_blank" rel="noopener">\1</a>', t)
    t = re.sub(BT + r'([^' + BT + r']+)' + BT, r'<code>\1</code>', t)
    t = re.sub(r'^\s*---\s*$', '<hr>', t, flags=re.M)
    out = []
    for p in [p.strip() for p in re.split(r'\n\s*\n', t) if p.strip()]:
        out.append(p if p.startswith('<') else '<p>' + p.replace('\n', '<br>') + '</p>')
    return '\n'.join(out)

def slug(m, p):
    s = re.sub(r'[^a-z0-9]+', '-', p.lower()).strip('-')
    return f'{m}-{s}' if s else m

def typ(s):
    rn = refname(s)
    if rn: return E(rn)
    s = resolve(s)
    if not isinstance(s, dict): return ''
    t = s.get('type', 'object' if 'properties' in s else '')
    if t == 'array':
        it = s.get('items', {})
        inner = typ(it) or 'object'
        t = f'array&lt;{inner}&gt;'
    if s.get('enum') and not t: t = 'string'
    if s.get('nullable'): t += ' · nullable'
    return E(t)

def example_of(schema, depth=0):
    s = resolve(schema)
    if depth > 8 or not isinstance(s, dict): return None
    if 'example' in s: return s['example']
    if 'enum' in s: return s['enum'][0]
    if 'properties' in s:
        return {k: example_of(v, depth+1) for k, v in s['properties'].items()}
    if s.get('type') == 'array':
        it = s.get('items', {})
        if isinstance(it, dict) and 'example' in it: return [it['example']]
        v = example_of(it, depth+1)
        return [v] if v is not None else []
    if 'default' in s: return s['default']
    return None

def schema_rows(schema, prefix='', depth=0, rows=None, seen=()):
    rows = rows if rows is not None else []
    name = refname(schema)
    s = resolve(schema)
    if not isinstance(s, dict): return rows
    if name and name in seen:
        rows.append((prefix, '→ ' + name, '', None, depth)); return rows
    seen2 = seen + ((name,) if name else ())
    if s.get('type') == 'array' or ('items' in s and 'properties' not in s):
        return schema_rows(s.get('items', {}), prefix + '[]', depth, rows, seen2)
    req = set(s.get('required', []) or [])
    for k, v in (s.get('properties') or {}).items():
        full = f'{prefix}.{k}' if prefix else k
        vr = resolve(v)
        rows.append((full, typ(v), k in req, vr, depth))
        if isinstance(vr, dict) and vr.get('type') == 'array':
            schema_rows(vr.get('items', {}), full + '[]', depth+1, rows, seen2)
        elif isinstance(vr, dict) and 'properties' in vr:
            schema_rows(v, full, depth+1, rows, seen2)
    return rows

def field_table(schema, label='Schema fields'):
    rows = schema_rows(schema)
    if not rows: return ''
    name = refname(schema)
    trs = []
    for full, t, req, vr, depth in rows:
        d = ex = en = ''
        if isinstance(vr, dict):
            if vr.get('description'): d = md(vr['description'])
            if 'example' in vr:
                ev = vr['example']
                ex = f'<span class="ex">Example: {E(ev if isinstance(ev, str) else json.dumps(ev))}</span>'
            if 'enum' in vr: en += '<span class="en">Enum: ' + ', '.join(f'<code>{E(x)}</code>' for x in vr['enum']) + '</span>'
            if 'default' in vr: en += f'<span class="en">Default: <code>{E(vr["default"])}</code></span>'
        rq = '<span class="req">required</span>' if req is True else ''
        trs.append(f'<tr class="depth-{depth}"><td class="n">{E(full)}</td><td><span class="t">{t if isinstance(t,str) else ""}</span></td><td>{rq}</td><td class="d">{d}{en}{ex}</td></tr>')
    title = E(label) + (f'<span class="t">{E(name)}</span>' if name else '')
    return (f'<details class="schema"><summary>{title}</summary><div class="tbl-wrap"><table><thead><tr><th>Field</th><th>Type</th><th></th><th>Description</th></tr></thead><tbody>'
            + ''.join(trs) + '</tbody></table></div></details>')

def json_hl(obj):
    s = html.escape(json.dumps(obj, indent=2, ensure_ascii=False), quote=False)
    s = re.sub(r'"((?:[^"\\]|\\.)*)"(\s*:)', r'<span class="k">"\1"</span>\2', s)
    s = re.sub(r':\s"((?:[^"\\]|\\.)*)"', r': <span class="s">"\1"</span>', s)
    s = re.sub(r':\s(-?\d+(?:\.\d+)?)', r': <span class="n">\1</span>', s)
    s = re.sub(r':\s(true|false|null)', r': <span class="b">\1</span>', s)
    return s

ops = []
for p, item in SPEC['paths'].items():
    for m, o in item.items():
        if m not in METHODS: continue
        tag = (o.get('tags') or ['Other'])[0]
        params = [dict(resolve(pr)) for pr in (item.get('parameters', []) + o.get('parameters', []))]
        ops.append({'id': slug(m, p), 'method': m.upper(), 'path': p, 'tag': tag, 'op': o, 'params': params})

tag_order = [t['name'] for t in SPEC.get('tags', [])]
for o in ops:
    if o['tag'] not in tag_order: tag_order.append(o['tag'])
ops = sorted(ops, key=lambda x: tag_order.index(x['tag']))
secured = [o for o in ops if o['op'].get('security')]
statuses = sorted({s for o in ops for s in o['op']['responses'].keys()})
schemas = C.get('schemas', {})

def param_example(p):
    if 'example' in p:
        v = p['example']
        return json.dumps(v) if isinstance(v, (dict, list)) else str(v)
    sch = p.get('schema', {})
    if 'default' in sch: return str(sch['default'])
    if 'enum' in sch: return str(sch['enum'][0])
    return ''

def body_info(o):
    rb = o['op'].get('requestBody')
    if not rb: return None
    r = resolve(rb)
    for ct, c in r.get('content', {}).items():
        exs = {en: resolve(ex).get('value') for en, ex in (c.get('examples') or {}).items()}
        sch = c.get('schema')
        if not exs and sch is not None: exs['Example'] = example_of(sch)
        return {'contentType': ct, 'schema': sch, 'examples': exs, 'required': r.get('required', False)}
    return None

def resp_list(o):
    out = []
    for code, rr in o['op']['responses'].items():
        r = resolve(rr)
        content = r.get('content') or {}
        ct = next(iter(content), None)
        sch = content[ct].get('schema') if ct else None
        out.append({'code': code, 'desc': r.get('description', ''), 'ct': ct, 'schema': sch, 'headers': list((r.get('headers') or {}).keys())})
    return out

def search_text(o):
    return E((o['method'] + ' ' + o['path'] + ' ' + o['tag'] + ' ' + (o['op'].get('description') or '') + ' ' + ' '.join(p['name'] for p in o['params'])).lower())

side = ['<div class="search"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg><input id="filter" type="search" placeholder="Filter endpoints…" aria-label="Filter endpoints" autocomplete="off"></div>',
        '<div class="side-top"><a href="#overview">Overview</a><a href="#authentication">Authentication</a><a href="#quickstart">Quickstart</a></div>']
for t in tag_order:
    lis = ''.join(
        f'<li data-s="{search_text(o)}"><a href="#{o["id"]}" data-ep="{o["id"]}"><span class="m m-{o["method"].lower()}">{o["method"]}</span><span class="p">{E(o["path"])}</span></a></li>'
        for o in ops if o['tag'] == t)
    side.append(f'<div class="grp" data-grp><button type="button" aria-expanded="true"><span>{E(t)}</span><span class="chev">▾</span></button><ul>{lis}</ul></div>')
side.append('<div class="nores" id="nores">No endpoints match.</div>')
side.append('<div class="side-top" style="border-top:1px solid var(--line);margin-top:12px;padding-top:8px"><a href="#schemas">Data Models / Schemas</a></div>')

def path_html(p):
    return re.sub(r'\{([^}]+)\}', r'<span class="v">{\1}</span>', E(p))

cards, js_ops = [], []
for o in ops:
    op = o['op']; m = o['method']
    auth = bool(op.get('security'))
    desc = (op.get('description') or '').strip()
    title = op.get('summary') or re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', desc.split('\n')[0]).replace(BT, '').rstrip('.')
    h = [f'<article class="card ep" id="{o["id"]}" data-ep="{o["id"]}" data-s="{search_text(o)}">']
    h.append(f'<div class="ep-head"><span class="m m-lg m-{m.lower()}">{m}</span><span class="ep-path">{path_html(o["path"])}</span><a class="ep-anchor" href="#{o["id"]}" aria-label="Link to this endpoint">#</a></div>')
    h.append(f'<h3 class="ep-title">{E(title)}</h3>')
    h.append(f'<div class="ep-meta"><span class="tag">{E(o["tag"])}</span>' + ('<span class="tag auth">Requires x-api-key</span>' if auth else '<span class="tag">No security requirement declared in spec</span>') + '</div>')
    rest = desc
    if not op.get('summary'):
        rest = '\n'.join(desc.split('\n')[1:]).strip()
    if rest: h.append(f'<div class="desc">{md(rest)}</div>')
    if o['params']:
        rows = []
        for p in o['params']:
            sch = p.get('schema', {})
            extra = ''
            if 'enum' in sch: extra += '<span class="en">Enum: ' + ', '.join(f'<code>{E(x)}</code>' for x in sch['enum']) + '</span>'
            if 'default' in sch: extra += f'<span class="en">Default: <code>{E(sch["default"])}</code></span>'
            if 'minimum' in sch or 'maximum' in sch: extra += f'<span class="en">Range: <code>{E(sch.get("minimum","…"))}</code> – <code>{E(sch.get("maximum","…"))}</code></span>'
            ex = param_example(p)
            if ex: extra += f'<span class="ex">Example: {E(ex)}</span>'
            rq = '<span class="req">required</span>' if p.get('required') else '<span class="opt">optional</span>'
            rows.append(f'<tr><td class="n">{E(p["name"])}</td><td><span class="t">{E(p.get("in",""))}</span></td><td><span class="t">{typ(sch)}</span></td><td>{rq}</td><td class="d">{md(p.get("description",""))}{extra}</td></tr>')
        h.append('<h4 class="lbl">Parameters</h4><div class="tbl-wrap"><table><thead><tr><th>Name</th><th>In</th><th>Type</th><th></th><th>Description</th></tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>')
    bi = body_info(o)
    if bi:
        h.append(f'<h4 class="lbl">Request body <span style="text-transform:none;letter-spacing:0;font-weight:600">· <code>{E(bi["contentType"])}</code>{" · required" if bi["required"] else ""}</span></h4>')
        exnames = list(bi['examples'].keys())
        if len(exnames) > 1:
            h.append('<div class="tabs" role="tablist">' + ''.join(f'<button type="button" role="tab" aria-selected="{"true" if i==0 else "false"}" data-btab="{i}">{E(n)}</button>' for i, n in enumerate(exnames)) + '</div>')
        for i, n in enumerate(exnames):
            h.append(f'<pre class="json body-ex" data-bpane="{i}"{"" if i==0 else " hidden"}>{json_hl(bi["examples"][n])}</pre>')
        if bi['schema'] is not None: h.append(field_table(bi['schema'], 'Request body fields'))
    rl = resp_list(o)
    h.append('<h4 class="lbl">Responses</h4><div class="tabs" role="tablist">' + ''.join(f'<button type="button" role="tab" aria-selected="{"true" if i==0 else "false"}" data-rtab="{i}">{E(r["code"])}</button>' for i, r in enumerate(rl)) + '</div>')
    for i, r in enumerate(rl):
        pane = [f'<div class="resp-pane{" on" if i==0 else ""}" data-rpane="{i}"><div class="resp-desc"><b>{E(r["code"])}</b> · {E(r["desc"])}' + (f' <span class="resp-ct">· {E(r["ct"])}</span>' if r['ct'] else '') + '</div>']
        if r['schema'] is not None:
            rs = resolve(r['schema'])
            ex = example_of(r['schema'])
            if ex is not None and rs.get('properties'):
                pane.append(f'<pre class="json">{json_hl(ex)}</pre>')
            ft = field_table(r['schema'], 'Response schema')
            if ft: pane.append(ft)
            elif not rs.get('properties'):
                pane.append('<div class="resp-desc" style="margin-top:6px">The spec declares an object response without listing its fields.</div>')
        else:
            pane.append('<div class="resp-desc" style="margin-top:6px">No response body schema is declared in the spec.</div>')
        if r['headers']:
            pane.append('<div class="resp-desc" style="margin-top:6px">Headers: ' + ', '.join(f'<code>{E(x)}</code>' for x in r['headers']) + '</div>')
        pane.append('</div>')
        h.append(''.join(pane))
    h.append(f'<div class="try" data-try="{o["id"]}"><div class="try-h"><h4>Try Request Builder</h4><small>Client-side only — builds the request URL and code snippets; no call is sent to the API.</small></div><div class="try-grid" data-fields></div><div class="try-url"><span class="mm">{m}</span><code data-url></code><button type="button" class="copy" data-copy-url>Copy URL</button></div><div class="try-actions"><button type="button" class="mini" data-reset>Reset to spec examples</button><button type="button" class="mini" data-open-console>View code snippets →</button></div></div>')
    h.append('</article>')
    cards.append('\n'.join(h))
    js_ops.append({
        'id': o['id'], 'method': m, 'path': o['path'], 'auth': auth, 'tag': o['tag'], 'title': title,
        'params': [{'name': p['name'], 'in': p.get('in'), 'required': bool(p.get('required')), 'type': (p.get('schema') or {}).get('type', 'string'),
                    'enum': (p.get('schema') or {}).get('enum'), 'example': param_example(p)} for p in o['params']],
        'body': ({'contentType': bi['contentType'], 'example': next(iter(bi['examples'].values()), None)} if bi else None),
        'responses': [{'code': r['code'], 'ct': r['ct'], 'example': (example_of(r['schema']) if r['schema'] is not None else None), 'hasSchema': r['schema'] is not None and bool(resolve(r['schema']).get('properties'))} for r in rl],
    })

usage = {k: [] for k in schemas}
def walk_refs(x, found):
    if isinstance(x, dict):
        if '$ref' in x: found.add(x['$ref'].split('/')[-1])
        for v in x.values(): walk_refs(v, found)
    elif isinstance(x, list):
        for v in x: walk_refs(v, found)
for o in ops:
    f = set(); walk_refs(o['op'], f)
    for comp in ('responses', 'requestBodies'):
        for n in list(f):
            if n in C.get(comp, {}): walk_refs(C[comp][n], f)
    for n in f:
        if n in usage: usage[n].append(f'{o["method"]} {o["path"]}')
for k, v in schemas.items():
    f = set(); walk_refs(v, f)
    for n in f:
        if n in usage and n != k: usage[n].append(f'schema {k}')
    # array items refs
    for kk, vv in (v.get('properties') or {}).items():
        pass

sch_cards = []
for k, v in schemas.items():
    used = ', '.join(dict.fromkeys(usage[k])) or '—'
    ft = field_table(v, k).replace('<details class="schema">', '<details class="schema" open>', 1)
    if not ft:
        ft = f'<details class="schema" open><summary>{E(k)}</summary></details>'
    ex = example_of(v)
    exhtml = f'<details class="schema"><summary>Example value<span class="t">from spec examples</span></summary><pre class="json" style="margin:10px 0 0">{json_hl(ex)}</pre></details>' if ex is not None and v.get('properties') else ''
    sch_cards.append(f'<div class="card schema-card" id="schema-{E(k)}">{ft}<div class="used">Title: {E(v.get("title", k))} · Used by: {E(used)}</div>{exhtml}</div>')

status_rows = ''
for s in statuses:
    used = [o for o in ops if s in o['op']['responses']]
    descs = sorted({resolve(o['op']['responses'][s]).get('description', '') for o in used})
    status_rows += f'<tr><td class="n">{E(s)}</td><td class="d">{E("; ".join(descs))}</td><td class="d">{len(used)} endpoint{"s" if len(used)!=1 else ""}</td></tr>'

data = {'base': BASE, 'ops': js_ops}
spec_json = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
V3 = 'https://macshivadi.github.io/bizlibrary-redesign-v3/'
info_desc = SPEC['info'].get('description', '').strip().split('. To enable')[0].rstrip('.')

page = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BizLibrary Content API v1.1 · Developer Docs</title>
<meta name="description" content="Interactive developer documentation for the BizLibrary Content API v1.1, generated from the live production OpenAPI spec.">
<link rel="icon" href="assets/mark.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Catamaran:wght@600;700;800&family=JetBrains+Mono:wght@400;500;600&family=Open+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/docs.css">
</head>
<body>
<header class="hdr">
  <div class="hdr-in">
    <a class="brand" href="#overview" aria-label="BizLibrary Content API docs home"><img src="assets/bzl-wordmark.svg" alt="BizLibrary"><span class="pill-ver">Content API v1.1</span></a>
    <nav class="hdr-nav" aria-label="Sections"><a href="#overview">Overview</a><a href="#authentication">Authentication</a><a href="#endpoints">Endpoints</a><a href="#schemas">Schemas</a></nav>
    <div class="hdr-right">
      <a class="link" href="https://macshivadi.github.io/bizlibrary-scim-api-docs/">SCIM API v1.2 →</a>
      <a class="link" href="{V3}developers/">V3 Developers Hub</a>
      <a class="btn btn-green btn-sm" href="{V3}demo.html">Request API Access</a>
    </div>
    <button class="menu-btn" type="button" id="menuBtn" aria-controls="side" aria-expanded="false">☰ Reference</button>
  </div>
</header>

<section class="hero" id="overview">
  <div class="hero-in">
    <span class="eyebrow"><i></i>OpenAPI · Live Production Spec</span>
    <h1>BizLibrary <em>Content API</em> v1.1</h1>
    <p class="lead">{E(info_desc)}. Reference for every endpoint, parameter, request body, response and data model in the published OpenAPI {E(SPEC.get("openapi",""))} document.</p>
    <div class="hero-row">
      <span class="base"><b>Base URL</b><span>{E(BASE)}</span><button type="button" class="copy" data-copy="{E(BASE)}">Copy</button></span>
      <span class="badge">Auth · <b>x-api-key</b> header</span>
      <span class="badge"><b>{len(ops)}</b> endpoints</span>
      <span class="badge"><b>{len(schemas)}</b> schemas</span>
      <span class="badge">Format · <b>JSON:API</b></span>
    </div>
    <div class="hero-links">
      <a class="btn btn-green" href="https://content-api.bizlibrary.com/latest/document/index.html" target="_blank" rel="noopener">Open Live Swagger UI ↗</a>
      <a class="btn btn-ghost" href="content-api-latest-swagger.yml" download>Download OpenAPI YAML</a>
      <a class="btn btn-ghost" href="#quickstart">Quickstart ↓</a>
    </div>
  </div>
</section>

<div class="drawer-bg" id="drawerBg"></div>
<div class="layout">
  <aside class="side" id="side" aria-label="Endpoint navigation">
    {''.join(side)}
  </aside>

  <main class="main">
    <section class="sec" id="authentication">
      <h2>Authentication</h2>
      <p>The spec defines one security scheme, <code>api_key</code>: an API key sent in the <code>x-api-key</code> request header. It is applied to {len(secured)} of the {len(ops)} endpoints (all <code>/{{billing_id}}/…</code> routes). The <code>/about…</code> routes declare no security requirement in the spec.</p>
      <div class="info-grid">
        <div class="card info"><div class="k">Scheme</div><div class="v">{E(C["securitySchemes"]["api_key"]["type"])} · {E(C["securitySchemes"]["api_key"]["in"])}</div></div>
        <div class="card info"><div class="k">Header name</div><div class="v">{E(C["securitySchemes"]["api_key"]["name"])}</div></div>
        <div class="card info"><div class="k">Secured endpoints</div><div class="v">{len(secured)} / {len(ops)}</div></div>
      </div>
      <pre class="inline">curl -X GET "{E(BASE)}/abcxyz/courses?size=10" \\
  -H "x-api-key: YOUR_API_KEY"</pre>
      <div class="note">Need a key? Use <a href="{V3}demo.html">Request API Access</a>. In the live Swagger UI, "Try it Out" requires clicking <b>Authorize</b> and entering your API key.</div>
      <h4 class="lbl">Response status codes documented in the spec</h4>
      <div class="tbl-wrap"><table><thead><tr><th>Status</th><th>Description in spec</th><th>Used by</th></tr></thead><tbody>{status_rows}</tbody></table></div>
      <p style="font-size:13px;color:var(--muted);margin-top:8px">Only status codes present in the published spec are listed; the spec does not document error responses.</p>
    </section>

    <section class="sec" id="quickstart">
      <h2>Quickstart</h2>
      <ol class="steps">
        <li>Get your API key and send it as the <code>x-api-key</code> header on every secured request.</li>
        <li>Call <a href="#get-billing-id-courses"><code>GET /{{billing_id}}/courses</code></a> with your <code>billing_id</code> to list courses; narrow results with the CloudSearch-style query parameters.</li>
        <li>Fetch one course with <a href="#get-billing-id-courses-code"><code>GET /{{billing_id}}/courses/{{code}}</code></a>, then its launch link, poster or poster URL.</li>
        <li>Track learners with the Content Tracking routes: register, launch, and read registrations and sessions.</li>
      </ol>
    </section>

    <section class="sec" id="endpoints">
      <h2>Endpoints</h2>
      <p>{len(ops)} operations across {len(tag_order)} groups, parsed directly from the live spec. Select any endpoint to sync the code console on the right.</p>
      {''.join(cards)}
    </section>

    <section class="sec" id="schemas">
      <h2>Data Models / Schemas</h2>
      <p>{len(schemas)} model definitions from <code>components.schemas</code> in the live spec.</p>
      {''.join(sch_cards)}
    </section>
  </main>

  <div class="console-col" id="consoleCol">
    <div class="console" aria-label="Code console">
      <div class="c-top"><span class="ttl" id="cTitle">REQUEST</span><button type="button" class="copy" id="cCopy">Copy</button><button type="button" class="copy console-close" id="cClose" aria-label="Close code console">✕</button></div>
      <div class="c-tabs" role="tablist" id="cTabs">
        <button type="button" role="tab" aria-selected="true" data-lang="curl">cURL</button>
        <button type="button" role="tab" aria-selected="false" data-lang="csharp">C#</button>
        <button type="button" role="tab" aria-selected="false" data-lang="node">Node.js</button>
        <button type="button" role="tab" aria-selected="false" data-lang="python">Python</button>
      </div>
      <div class="c-req"><span class="m" id="cMethod">GET</span><code id="cUrl"></code></div>
      <pre class="c-code" id="cCode"></pre>
      <div class="c-res-h"><span>RESPONSE</span><span class="st" id="cStatus"></span><span id="cCt" style="margin-left:auto"></span></div>
      <pre class="c-res" id="cRes"></pre>
      <div class="c-foot">Sample response built only from example values declared in the spec. Snippets are generated client-side.</div>
    </div>
  </div>
</div>

<button type="button" class="btn btn-green console-fab" id="cFab">&lt;/&gt; Code</button>

<footer class="footer">
  <div class="footer-in">
    <div><div class="fb"><img src="assets/bzl-wordmark.svg" alt="BizLibrary"></div><p>Content API v1.1 developer reference, generated from the live production OpenAPI spec and styled to match the V3 Interactive Daylight Enterprise preview.</p></div>
    <div><h4>Developer Docs</h4><a href="#overview">Overview</a><a href="#authentication">Authentication</a><a href="#endpoints">Endpoints</a><a href="#schemas">Data Models / Schemas</a><a href="https://macshivadi.github.io/bizlibrary-scim-api-docs/">SCIM API v1.2 Docs</a></div>
    <div><h4>BizLibrary</h4><a href="{V3}">V3 Website Preview</a><a href="{V3}developers/">V3 Developers Hub</a><a href="https://content-api.bizlibrary.com/latest/document/index.html" target="_blank" rel="noopener">Live Swagger UI</a><a href="content-api-latest-swagger.yml" download>OpenAPI YAML</a><a href="{V3}demo.html">Request API Access</a></div>
  </div>
  <div class="footer-bottom"><div>© 2026 BizLibrary · All rights reserved.</div><div>Preview documentation · Content API v{E(SPEC["info"]["version"])}</div></div>
</footer>

<script id="spec-data" type="application/json">{spec_json}</script>
<script src="assets/docs.js"></script>
</body>
</html>
'''
open('index.html', 'w').write(page)
print('endpoints', len(ops), 'schemas', len(schemas), 'secured', len(secured), 'statuses', statuses)
print('tags', tag_order)
