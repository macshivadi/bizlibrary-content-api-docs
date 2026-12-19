(function () {
  'use strict';
  var DATA = JSON.parse(document.getElementById('spec-data').textContent);
  var BASE = DATA.base;
  var OPS = {}; DATA.ops.forEach(function (o) { OPS[o.id] = o; });
  var state = {};
  var active = DATA.ops.find(function (o) { return o.id === 'get-billing-id-courses'; }) || DATA.ops[0];
  var lang = 'curl';
  var lockUntil = 0;
  function lockSpy(o, ms) { active = o; lockUntil = Date.now() + (ms || 1400); }

  function defaults(o) {
    var p = {};
    o.params.forEach(function (pr) { p[pr.name] = pr.in === 'path' ? (pr.example || '') : ''; });
    o.params.forEach(function (pr) { if (pr.in === 'query' && (pr.name === 'query' || pr.name === 'size')) p[pr.name] = pr.example || ''; });
    return { params: p, body: o.body ? JSON.stringify(o.body.example, null, 2) : '' };
  }
  DATA.ops.forEach(function (o) { state[o.id] = defaults(o); });

  function enc(v) { return encodeURIComponent(v).replace(/%2F/g, '/'); }
  function buildUrl(o) {
    var st = state[o.id], path = o.path, q = [];
    o.params.forEach(function (pr) {
      var v = (st.params[pr.name] || '').trim();
      if (pr.in === 'path') path = path.replace('{' + pr.name + '}', v ? enc(v) : '{' + pr.name + '}');
      else if (pr.in === 'query' && v) q.push(encodeURIComponent(pr.name) + '=' + encodeURIComponent(v));
    });
    return BASE + path + (q.length ? '?' + q.join('&') : '');
  }
  function prettyBody(o) { var b = state[o.id].body; try { return JSON.stringify(JSON.parse(b), null, 2); } catch (e) { return b; } }
  function oneLineBody(o) { var b = state[o.id].body; try { return JSON.stringify(JSON.parse(b)); } catch (e) { return b.replace(/\s+/g, ' '); } }
  function acceptOf(o) { return (o.responses[0] && o.responses[0].ct) || 'application/json'; }

  var gen = {
    curl: function (o) {
      var L = ['curl -X ' + o.method + ' "' + buildUrl(o) + '" \\'];
      if (o.auth) L.push('  -H "x-api-key: YOUR_API_KEY" \\');
      L.push('  -H "Accept: ' + acceptOf(o) + '"' + (o.body ? ' \\' : ''));
      if (o.body) {
        L.push('  -H "Content-Type: ' + o.body.contentType + '" \\');
        L.push("  -d '" + oneLineBody(o).replace(/'/g, "'\\''") + "'");
      }
      return L.join('\n');
    },
    csharp: function (o) {
      var mm = o.method.charAt(0) + o.method.slice(1).toLowerCase();
      var L = ['using System.Net.Http;', 'using System.Text;', '', 'var client = new HttpClient();',
        'var request = new HttpRequestMessage(HttpMethod.' + mm + ', "' + buildUrl(o) + '");'];
      if (o.auth) L.push('request.Headers.Add("x-api-key", "YOUR_API_KEY");');
      L.push('request.Headers.Add("Accept", "' + acceptOf(o) + '");');
      if (o.body) L.push('request.Content = new StringContent(' + csStr(prettyBody(o)) + ', Encoding.UTF8, "' + o.body.contentType + '");');
      L.push('', 'var response = await client.SendAsync(request);', 'var json = await response.Content.ReadAsStringAsync();', 'Console.WriteLine(json);');
      return L.join('\n');
    },
    node: function (o) {
      var L = ['const response = await fetch("' + buildUrl(o) + '", {', '  method: "' + o.method + '",', '  headers: {'];
      if (o.auth) L.push('    "x-api-key": "YOUR_API_KEY",');
      L.push('    "Accept": "' + acceptOf(o) + '"' + (o.body ? ',' : ''));
      if (o.body) L.push('    "Content-Type": "' + o.body.contentType + '"');
      L.push('  }' + (o.body ? ',' : ''));
      if (o.body) L.push('  body: JSON.stringify(' + prettyBody(o).replace(/\n/g, '\n  ') + ')');
      L.push('});', '', 'const data = await response.json();', 'console.log(data);');
      return L.join('\n');
    },
    python: function (o) {
      var L = ['import requests', '', 'url = "' + buildUrl(o) + '"', 'headers = {'];
      if (o.auth) L.push('    "x-api-key": "YOUR_API_KEY",');
      L.push('    "Accept": "' + acceptOf(o) + '"' + (o.body ? ',' : ''));
      if (o.body) L.push('    "Content-Type": "' + o.body.contentType + '"');
      L.push('}');
      if (o.body) { L.push('payload = ' + pyLit(prettyBody(o))); L.push('', 'response = requests.' + o.method.toLowerCase() + '(url, headers=headers, json=payload)'); }
      else L.push('', 'response = requests.' + o.method.toLowerCase() + '(url, headers=headers)');
      L.push('print(response.status_code)', 'print(response.json())');
      return L.join('\n');
    }
  };
  function csStr(s) { return '@"' + s.replace(/"/g, '""').replace(/\n/g, '\n    ') + '"'; }
  function pyLit(jsonStr) { try { return pyVal(JSON.parse(jsonStr), 0); } catch (e) { return jsonStr; } }
  function pyVal(v, d) {
    var pad = '    '.repeat(d + 1), end = '    '.repeat(d);
    if (v === null) return 'None';
    if (v === true) return 'True';
    if (v === false) return 'False';
    if (typeof v === 'number') return String(v);
    if (typeof v === 'string') return JSON.stringify(v);
    if (Array.isArray(v)) return v.length ? '[\n' + v.map(function (x) { return pad + pyVal(x, d + 1); }).join(',\n') + '\n' + end + ']' : '[]';
    var ks = Object.keys(v);
    return ks.length ? '{\n' + ks.map(function (k) { return pad + JSON.stringify(k) + ': ' + pyVal(v[k], d + 1); }).join(',\n') + '\n' + end + '}' : '{}';
  }
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
  function hlJson(obj) {
    var s = esc(JSON.stringify(obj, null, 2));
    s = s.replace(/"((?:[^"\\]|\\.)*)"(\s*:)/g, '<span class="k">"$1"</span>$2');
    s = s.replace(/:\s"((?:[^"\\]|\\.)*)"/g, ': <span class="s">"$1"</span>');
    s = s.replace(/:\s(-?\d+(?:\.\d+)?)/g, ': <span class="n">$1</span>');
    return s;
  }
  function hlCode(s) { return esc(s).replace(/YOUR_API_KEY/g, '<span class="s">YOUR_API_KEY</span>'); }

  document.querySelectorAll('.try').forEach(function (box) {
    var id = box.getAttribute('data-try'), o = OPS[id], grid = box.querySelector('[data-fields]');
    o.params.forEach(function (pr) {
      var f = document.createElement('div'); f.className = 'f';
      var lab = document.createElement('label');
      lab.innerHTML = esc(pr.name) + ' <em>' + esc(pr.in) + (pr.required ? ' · required' : ' · optional') + '</em>';
      var inp;
      if (pr.enum && pr.enum.length) {
        inp = document.createElement('select');
        if (pr.in !== 'path') { var blank = document.createElement('option'); blank.value = ''; blank.textContent = '(omit)'; inp.appendChild(blank); }
        pr.enum.forEach(function (v) { var op = document.createElement('option'); op.value = v; op.textContent = v; inp.appendChild(op); });
        if (pr.in === 'path') state[id].params[pr.name] = (pr.example && pr.enum.indexOf(pr.example) !== -1) ? pr.example : pr.enum[0];
      } else {
        inp = document.createElement('input');
        inp.type = (pr.type === 'integer' || pr.type === 'number') ? 'number' : 'text';
        inp.placeholder = pr.example ? pr.example : pr.name;
      }
      inp.value = state[id].params[pr.name] || '';
      inp.setAttribute('data-param', pr.name);
      inp.setAttribute('aria-label', pr.name);
      inp.addEventListener('input', function () { state[id].params[pr.name] = inp.value; lockSpy(o, 900); refresh(); });
      inp.addEventListener('change', function () { state[id].params[pr.name] = inp.value; lockSpy(o, 900); refresh(); });
      f.appendChild(lab); f.appendChild(inp); grid.appendChild(f);
    });
    if (o.body) {
      var fb = document.createElement('div'); fb.className = 'f'; fb.style.gridColumn = '1 / -1';
      fb.innerHTML = '<label>request body <em>' + esc(o.body.contentType) + '</em></label>';
      var ta = document.createElement('textarea'); ta.value = state[id].body; ta.setAttribute('data-body', ''); ta.setAttribute('aria-label', 'Request body JSON'); ta.spellcheck = false;
      ta.addEventListener('input', function () { state[id].body = ta.value; lockSpy(o, 900); refresh(); });
      fb.appendChild(ta); grid.appendChild(fb);
    }
    if (!o.params.length && !o.body) grid.innerHTML = '<small style="color:var(--muted)">This endpoint takes no parameters.</small>';
    box.querySelector('[data-reset]').addEventListener('click', function () {
      state[id] = defaults(o);
      box.querySelectorAll('[data-param]').forEach(function (i) { i.value = state[id].params[i.getAttribute('data-param')] || ''; });
      var t = box.querySelector('[data-body]'); if (t) t.value = state[id].body;
      active = o; refresh();
    });
    box.querySelector('[data-copy-url]').addEventListener('click', function (e) { copy(buildUrl(o), e.currentTarget); });
    box.querySelector('[data-open-console]').addEventListener('click', function () { active = o; refresh(); openConsole(); });
    box.addEventListener('focusin', function () { if (active !== o) { active = o; refresh(); } });
  });

  function refresh() {
    var o = active, url = buildUrl(o);
    document.querySelectorAll('.try').forEach(function (box) {
      box.querySelector('[data-url]').textContent = buildUrl(OPS[box.getAttribute('data-try')]);
    });
    document.getElementById('cTitle').textContent = 'REQUEST · ' + o.method + ' ' + o.path;
    var mm = document.getElementById('cMethod'); mm.textContent = o.method; mm.className = 'm m-' + o.method.toLowerCase();
    document.getElementById('cUrl').textContent = url;
    document.getElementById('cCode').innerHTML = hlCode(gen[lang](o));
    var r = o.responses[0] || {};
    document.getElementById('cStatus').textContent = r.code || '';
    document.getElementById('cCt').textContent = r.ct || '';
    var res = document.getElementById('cRes');
    if (r.hasSchema && r.example !== null && r.example !== undefined) res.innerHTML = hlJson(r.example);
    else if (!r.ct) res.textContent = '// No response body schema declared in the spec.';
    else res.textContent = '// The spec declares an object response without example values.';
    document.querySelectorAll('.ep').forEach(function (c) { c.classList.toggle('active', c.getAttribute('data-ep') === o.id); });
    document.querySelectorAll('.side a[data-ep]').forEach(function (a) { a.classList.toggle('active', a.getAttribute('data-ep') === o.id); });
  }

  document.querySelectorAll('#cTabs button').forEach(function (b) {
    b.addEventListener('click', function () {
      lang = b.getAttribute('data-lang');
      document.querySelectorAll('#cTabs button').forEach(function (x) { x.setAttribute('aria-selected', x === b ? 'true' : 'false'); });
      refresh();
    });
  });

  document.querySelectorAll('.ep').forEach(function (card) {
    card.querySelectorAll('[data-rtab]').forEach(function (b) {
      b.addEventListener('click', function () {
        var i = b.getAttribute('data-rtab');
        card.querySelectorAll('[data-rtab]').forEach(function (x) { x.setAttribute('aria-selected', x === b ? 'true' : 'false'); });
        card.querySelectorAll('[data-rpane]').forEach(function (p) { p.classList.toggle('on', p.getAttribute('data-rpane') === i); });
      });
    });
    card.querySelectorAll('[data-btab]').forEach(function (b) {
      b.addEventListener('click', function () {
        var i = b.getAttribute('data-btab');
        card.querySelectorAll('[data-btab]').forEach(function (x) { x.setAttribute('aria-selected', x === b ? 'true' : 'false'); });
        card.querySelectorAll('[data-bpane]').forEach(function (p) { p.hidden = p.getAttribute('data-bpane') !== i; });
      });
    });
    card.addEventListener('click', function () { var o = OPS[card.getAttribute('data-ep')]; if (active !== o) { active = o; refresh(); } });
  });

  document.querySelectorAll('.side a[data-ep]').forEach(function (a) {
    a.addEventListener('click', function () { lockSpy(OPS[a.getAttribute('data-ep')]); refresh(); closeDrawer(); });
  });
  document.querySelectorAll('.side a:not([data-ep])').forEach(function (a) { a.addEventListener('click', closeDrawer); });
  document.querySelectorAll('.grp > button').forEach(function (b) {
    b.addEventListener('click', function () { var g = b.parentElement; g.classList.toggle('closed'); b.setAttribute('aria-expanded', g.classList.contains('closed') ? 'false' : 'true'); });
  });

  var filter = document.getElementById('filter');
  filter.addEventListener('input', function () {
    var q = filter.value.trim().toLowerCase(), shown = 0;
    document.querySelectorAll('.grp li').forEach(function (li) {
      var ok = !q || li.getAttribute('data-s').indexOf(q) !== -1;
      li.classList.toggle('hidden', !ok); if (ok) shown++;
    });
    document.querySelectorAll('.grp').forEach(function (g) { g.style.display = g.querySelectorAll('li:not(.hidden)').length ? '' : 'none'; });
    document.querySelectorAll('.ep').forEach(function (c) { c.classList.toggle('hidden', !!q && c.getAttribute('data-s').indexOf(q) === -1); });
    document.getElementById('nores').style.display = shown ? 'none' : 'block';
  });

  var cards = Array.prototype.slice.call(document.querySelectorAll('.ep'));
  function spy() {
    if (Date.now() < lockUntil) return;
    if (document.activeElement && document.activeElement.closest && document.activeElement.closest('.try')) return;
    var line = 72 + 130, pick = null;
    for (var i = 0; i < cards.length; i++) {
      if (cards[i].classList.contains('hidden')) continue;
      var rc = cards[i].getBoundingClientRect();
      if (rc.top <= line) pick = cards[i]; else break;
    }
    if (!pick) return;
    var o = OPS[pick.getAttribute('data-ep')];
    if (o && o !== active) { active = o; refresh(); }
  }
  var ticking = false;
  window.addEventListener('scroll', function () {
    if (ticking) return; ticking = true;
    requestAnimationFrame(function () { ticking = false; spy(); });
  }, { passive: true });

  function copy(text, btn) {
    var done = function () { var t = btn.textContent; btn.textContent = 'Copied'; btn.classList.add('ok'); setTimeout(function () { btn.textContent = t; btn.classList.remove('ok'); }, 1400); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () { fallback(text); done(); });
    else { fallback(text); done(); }
  }
  function fallback(text) { var ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); } catch (e) {} document.body.removeChild(ta); }
  document.querySelectorAll('[data-copy]').forEach(function (b) { b.addEventListener('click', function () { copy(b.getAttribute('data-copy'), b); }); });
  document.getElementById('cCopy').addEventListener('click', function (e) { copy(gen[lang](active), e.currentTarget); });

  var side = document.getElementById('side'), bg = document.getElementById('drawerBg'), menuBtn = document.getElementById('menuBtn'), col = document.getElementById('consoleCol');
  menuBtn.addEventListener('click', function () { var open = side.classList.toggle('open'); bg.classList.toggle('on', open); menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false'); });
  function closeDrawer() { side.classList.remove('open'); if (!col.classList.contains('open')) bg.classList.remove('on'); menuBtn.setAttribute('aria-expanded', 'false'); }
  function openConsole() { if (window.innerWidth <= 1280) { col.classList.add('open'); bg.classList.add('on'); } }
  function closeConsole() { col.classList.remove('open'); if (!side.classList.contains('open')) bg.classList.remove('on'); }
  document.getElementById('cFab').addEventListener('click', openConsole);
  document.getElementById('cClose').addEventListener('click', closeConsole);
  bg.addEventListener('click', function () { closeDrawer(); closeConsole(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { closeDrawer(); closeConsole(); } });

  var h = location.hash.replace('#', '');
  if (OPS[h]) active = OPS[h];
  window.addEventListener('hashchange', function () { var id = location.hash.replace('#', ''); if (OPS[id]) { lockSpy(OPS[id]); refresh(); } });
  ['wheel', 'touchmove'].forEach(function (ev) { window.addEventListener(ev, function () { lockUntil = 0; }, { passive: true }); });
  refresh();
})();
