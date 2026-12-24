#!/usr/bin/env python3
# 🛡️ زپ کا چوکیدار (PBT، 30 نومبر 2026 — مالک کا حکم)
# زپ کھلنے کے بعد، کمٹ سے پہلے چلتا ہے:
#  1) ہر بدلی ہوئی فائل کے لیے دیکھتا ہے کہ زپ کس پرانے ورژن سے بنی تھی (تاریخ میں سب سے ملتی جلتی نقل)؛
#     اگر اس کے بعد main میں نیا کام آ چکا ہو تو وہ کام مٹنے نہیں دیتا — تینوں کو جوڑتا ہے (git merge-file)،
#     ٹکراؤ ہو تو زپ والی بات مانی جاتی ہے، باقی main کا نیا کام بچ جاتا ہے۔
#  2) جانچ: HTML کے اندر کے اسکرپٹ اور .js فائلیں node سے (غلطی تو نہیں)، sw.js / index.html خالی یا آدھی تو نہیں۔
#  3) 🔢 7b (25 دسمبر 2026): ورژن main سے آگے، sw.js / app.js / index.html میں ایک جیسا، UPDATE_NOTE بدلا ہوا۔
#  4) 🧪 7a (25 دسمبر 2026): اصل براؤزر میں ایپ کھول کر — نئی JS خرابی، خالی صفحہ، دائیں بائیں ہلنا (360 / 412 / 1366)۔
#     جانچ میں ناکامی پر زپ کی کوئی فائل نہیں لگتی (سب واپس HEAD)، اور ❌ کے ساتھ وجہ لکھی جاتی ہے۔
# یہی فائل سب ایپس کے ریپو میں ایک جیسی ہے (اصل: pbtcodelabs-pbt.github.io) — بدلیں تو سب جگہ۔
# استعمال: python3 .github/zipguard.py   (ریپو کی جڑ سے؛ checkout میں fetch-depth: 0 ہو)
import json, os, re, subprocess, sys, tempfile

MAX_BASES = 40
TEXT_EXT = ('.html', '.htm', '.js', '.mjs', '.css', '.json', '.md', '.txt', '.webmanifest', '.svg', '.xml', '.py', '.yml')
SKIP_TYPES = re.compile(r'^(application/(ld\+)?json|importmap|text/(template|x-template|html|plain|markdown|x-[a-z-]*template.*)|speculationrules)$', re.I)


def git(*a, check=True, text=True):
    r = subprocess.run(['git', *a], capture_output=True, text=text)
    if check and r.returncode:
        raise RuntimeError('git ' + ' '.join(a) + ': ' + (r.stderr if text else r.stderr.decode('utf-8', 'replace')))
    return r.stdout


def changed_files():
    out = git('status', '--porcelain', '-uall', '-z')
    files, items, i = [], out.split('\0'), 0
    while i < len(items):
        it = items[i]
        if not it:
            i += 1; continue
        st, path = it[:2], it[3:]
        if st[0] == 'R':
            i += 1
        if not path.lower().endswith('.zip') and not path.startswith('.github/'):
            files.append((st, path))
        i += 1
    return files


def head_blob(path):
    r = subprocess.run(['git', 'show', 'HEAD:' + path], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def diff_size(a_path, b_path):
    r = subprocess.run(['git', 'diff', '--no-index', '--numstat', '--', a_path, b_path], capture_output=True, text=True)
    tot = 0
    for ln in r.stdout.splitlines():
        p = ln.split('\t')
        if len(p) >= 2 and p[0].isdigit() and p[1].isdigit():
            tot += int(p[0]) + int(p[1])
    return tot


def merge_file(path, tmp):
    """زپ کی فائل (ورکنگ ٹری) + main (HEAD) + زپ کی بنیاد (تاریخ میں سب سے قریب) → جوڑ"""
    head = head_blob(path)
    if head is None:
        return None  # نئی فائل
    new = open(path, 'rb').read()
    if new == head:
        return None
    try:
        new.decode('utf-8'); head.decode('utf-8')
    except UnicodeDecodeError:
        return None  # بائنری — ویسی
    shas = git('log', '--format=%H', '-n', str(MAX_BASES), 'HEAD', '--', path).split()
    if not shas:
        return None
    newp = os.path.join(tmp, 'new'); open(newp, 'wb').write(new)
    best, best_sha, best_p = None, None, None
    for k, sha in enumerate(shas):
        r = subprocess.run(['git', 'show', f'{sha}:{path}'], capture_output=True)
        if r.returncode:
            continue
        bp = os.path.join(tmp, f'b{k}'); open(bp, 'wb').write(r.stdout)
        d = diff_size(bp, newp)
        if best is None or d < best:
            best, best_sha, best_p = d, sha, bp
    if best_sha is None or best_sha == shas[0]:
        return None  # زپ تازہ ترین main سے بنی — کچھ جوڑنے کی ضرورت نہیں
    later = git('log', '--format=%h %s', f'{best_sha}..HEAD', '--', path).strip().splitlines()
    headp = os.path.join(tmp, 'head'); open(headp, 'wb').write(head)
    r = subprocess.run(['git', 'merge-file', '-p', '--theirs', '-L', 'main', '-L', 'base', '-L', 'zip', headp, best_p, newp], capture_output=True)
    if r.returncode < 0 or not r.stdout:
        return None
    merged = r.stdout
    if merged == new:
        return None
    open(path, 'wb').write(merged)
    return {'file': path, 'base': best_sha[:7], 'kept': later}


def js_ok(code, name, tmp, module=False):
    p = os.path.join(tmp, 'chk.mjs' if module else 'chk.js')
    open(p, 'w', encoding='utf-8').write(code)
    r = subprocess.run(['node', '--check', p], capture_output=True, text=True)
    if r.returncode == 0:
        return None
    msg = (r.stderr or '').strip().splitlines()
    msg = [m for m in msg if m.strip() and 'chk.' not in m[:6]][:3]
    return f'{name}: ' + ' | '.join(msg)[:300]


SCRIPT_RX = re.compile(r'<script\b([^>]*)>(.*?)</script\s*>', re.S | re.I)


def check_html(path, tmp):
    errs = []
    s = open(path, encoding='utf-8', errors='replace').read()
    for n, m in enumerate(SCRIPT_RX.finditer(s), 1):
        attrs, body = m.group(1), m.group(2)
        if re.search(r'\bsrc\s*=', attrs, re.I) or not body.strip():
            continue
        t = re.search(r'\btype\s*=\s*["\']?([^"\'\s>]+)', attrs, re.I)
        t = t.group(1) if t else ''
        if t and SKIP_TYPES.match(t):
            continue
        is_mod = t.lower() == 'module'
        if t and not is_mod and not re.match(r'^(text/(javascript|fm-boot)|application/javascript)$', t, re.I):
            # کوئی اور اپنی قسم (مثلاً text/fm-boot جیسا) — JS سمجھ کر جانچیں، مگر غلطی صرف تنبیہ
            e = js_ok(body, f'{path} اسکرپٹ #{n} ({t})', tmp)
            if e:
                print('::warning::' + e)
            continue
        line = s.count('\n', 0, m.start()) + 1
        e = js_ok(body, f'{path} لائن {line} کا اسکرپٹ', tmp, module=is_mod)
        if e:
            errs.append(e)
    return errs


def run_checks(files, tmp):
    errs = []
    for st, path in files:
        if not os.path.isfile(path):
            continue
        low = path.lower()
        head = head_blob(path)
        size = os.path.getsize(path)
        if head is not None and len(head) > 2000 and size < len(head) * 0.5 and (low.endswith('.html') or low.endswith('.js')):
            errs.append(f'{path}: فائل آدھی سے بھی کم رہ گئی ({len(head)} → {size} بائٹ) — شاید خالی / کٹی ہوئی')
        if os.path.basename(low) == 'sw.js' and size < 200:
            errs.append(f'{path}: sw.js خالی یا بہت چھوٹی ({size} بائٹ)')
        if low.endswith('.html') or low.endswith('.htm'):
            errs += check_html(path, tmp)
        elif low.endswith('.js') or low.endswith('.mjs'):
            try:
                code = open(path, encoding='utf-8').read()
            except UnicodeDecodeError:
                continue
            e = js_ok(code, path, tmp, module=low.endswith('.mjs'))
            if e:
                # کچھ .js فائلیں ES module ہوتی ہیں (import / export) — ان کو module کے طور پر بھی دیکھیں
                if re.search(r'^\s*(import|export)\b', code, re.M) and not js_ok(code, path, tmp, module=True):
                    e = None
            if e:
                errs.append(e)
    return errs


# --- 🔢 7b: ورژن اور اپڈیٹ نوٹ (PBT-PLAN 7b، مالک کی منظوری) ---
CODE_EXT = ('.html', '.htm', '.js', '.mjs', '.css')
VTOK = r'(?<![A-Za-z])[A-Za-z]{2,6}(?:#\d{3,4}|\d{3,4}[A-Za-z]{2}\d{3,4})'
VKEY = r'(?:VERSION|CACHE_NAME|CACHE|VER)\s*=\s*[\'"`]'
VER_LINE = re.compile(VKEY + r'[^\'"`\n]*?(' + VTOK + r')[^\'"`\n]*[\'"`]')
NOTE_RX = re.compile(r'(?:\b(?:const|let|var)\s+|\bwindow\.)UPDATE_NOTES?\s*=\s*(?=[\'"`\[{])')


def text_at(path, head):
    if head:
        b = head_blob(path)
    else:
        b = open(path, 'rb').read() if os.path.isfile(path) else None
    return None if b is None else b.decode('utf-8', 'replace')


def ver_of(text):
    m = VER_LINE.search(text or '')
    return m.group(1) if m else ''


def serial(v):
    m = re.search(r'(\d{3,4})$', v)
    return int(m.group(1)) if m else -1


def prefix(v):
    return re.match(r'[A-Za-z]+', v).group(0).upper() if v else ''


def note_of(text):
    """UPDATE_NOTE(S) کا متن — صرف یہ دیکھنے کو کہ بدلا یا نہیں"""
    m = NOTE_RX.search(text or '')
    if not m:
        return ''
    body = text[m.end():m.end() + 60000]
    if body[0] in '{[':                    # پوری فہرست
        e = re.search(r'\n\s*[}\]];', body); body = body[:e.start()] if e else body[:3000]
    else:
        e = re.match(r'([\'"`])((?:\\.|(?!\1).)*)\1', body, re.S); body = e.group(2) if e else body[:400]
    return re.sub(r'\s+', ' ', body)


def app_dirs(files):
    """جس فولڈر کی ایپ بدلی (قریب ترین index.html والا فولڈر)"""
    out = []
    for st, path in files:
        if not path.lower().endswith(CODE_EXT) or path.startswith(('cloudflare-worker/', 'server/', 'functions/', '.github/', 'help/tools/')):
            continue                       # سرور / آلات ایپ نہیں — ان پر ایپ کا نیا ورژن نہیں
        d = os.path.dirname(path)
        while d and not (os.path.isfile(os.path.join(d, 'index.html')) or head_blob(d + '/index.html') is not None):
            d = os.path.dirname(d)
        if d not in out:
            out.append(d)
    return out


def code_names(d):
    """اس فولڈر کی کوڈ فائلیں (اندر کے فولڈر نہیں) — main پر"""
    out = git('ls-tree', '--name-only', '-z', 'HEAD', *(['--', d + '/'] if d else []))
    return [p for p in out.split('\0') if p.lower().endswith(('.html', '.js')) and os.path.dirname(p) == d]


def main_ver(d):
    """(فائل، ورژن) main پر — sw.js، پھر app.js، پھر index.html"""
    for n in ('sw.js', 'app.js', 'index.html'):
        p = (d + '/' + n) if d else n
        v = ver_of(text_at(p, True))
        if v:
            return p, v
    return '', ''


def check_versions(files):
    errs, dirs = [], []
    root_pre = prefix(main_ver('')[1])
    for d in app_dirs(files):
        if d and prefix(main_ver(d)[1]) in ('', root_pre):
            d = ''                         # diary/ جیسا حصہ — ورژن بڑی ایپ والا
        if d not in dirs:
            dirs.append(d)
    for d in dirs:
        vf, old = main_ver(d)
        if not vf:
            continue
        new = ver_of(text_at(vf, False))
        if not new:
            errs.append(f'{vf}: ورژن نہیں ملا (main پر {old} ہے)'); continue
        if prefix(new) != prefix(old):
            errs.append(f'{vf}: ورژن کا حرف بدل گیا ({old} → {new})'); continue
        if serial(new) <= serial(old):
            errs.append(f'{vf}: زپ کا ورژن {new} نیا نہیں — main پر {old} ہے؛ {prefix(old)}#{serial(old) + 1:03d} یا آگے کا نمبر لگائیں'); continue
        stale = re.compile(r'(?:(?:VERSION|CACHE_NAME|CACHE|VER|\bV|\bversion)\s*[=:]\s*[\'"`][^\'"`\n]*?|\bdata-ver\s*=\s*["\']|["\']>\s*)' + re.escape(old) + r'(?!\d)')
        noted = False
        for p in code_names(d):
            w = text_at(p, False)
            if w is None:
                continue
            m = stale.search(w)
            if m:
                errs.append(f'{p} لائن {w.count(chr(10), 0, m.start()) + 1}: ابھی پرانا ورژن {old} لکھا ہے — {new} کریں')
            o = note_of(text_at(p, True))
            if o and not noted and o == note_of(w):
                noted = True
                errs.append(f'{p}: اپڈیٹ نوٹ (UPDATE_NOTE) نہیں بدلا — اس میں {new} کی نئی بات لکھیں')
    return errs


# --- 🧪 7a: اصل براؤزر میں کھول کر جانچ (PBT-PLAN 7a، مالک کی منظوری) ---
# main والی اور زپ والی ایپ دونوں کھولتا ہے؛ صرف وہ خرابی رد کرتی ہے جو main میں پہلے سے نہ ہو اور دو بار آئے۔ باہر کی ہر درخواست بند۔
SMOKE_JS = r'''
const http = require('http'), fs = require('fs'), path = require('path'), { chromium } = (() => { try { return require('playwright-core'); } catch (e) { return require('playwright'); } })();
const [oldRoot, newRoot, dirsJ] = process.argv.slice(2), dirs = JSON.parse(dirsJ), W = [[360, 740], [412, 860], [1366, 768]];
const T = { html: 'text/html; charset=utf-8', js: 'text/javascript', mjs: 'text/javascript', css: 'text/css', json: 'application/json', svg: 'image/svg+xml', png: 'image/png', jpg: 'image/jpeg', woff2: 'font/woff2', webp: 'image/webp' };
const serve = root => new Promise(r => { const s = http.createServer((q, a) => { let p; try { p = path.join(root, decodeURIComponent(q.url.split('?')[0])); } catch (e) { p = root; } if (p.endsWith('/')) p += 'index.html'; if (!p.startsWith(root)) p = '';
  fs.readFile(p, (e, d) => { a.writeHead(e ? 404 : 200, { 'Content-Type': T[p.split('.').pop()] || 'application/octet-stream' }); a.end(e ? '' : d); }); }).listen(0, '127.0.0.1', () => r(s)); });
const norm = m => String(m).split('\n')[0].replace(/https?:\/\/\S+/g, 'URL').replace(/\d+/g, 'N').slice(0, 160);
async function look(b, port, dir, w, h) {
  const c = await b.newContext({ viewport: { width: w, height: h }, serviceWorkers: 'block', isMobile: w < 800, hasTouch: w < 800 }), o = { err: [], raw: {}, blank: 0, over: 0 };
  try {
    await c.route('**/*', r => new URL(r.request().url()).host === '127.0.0.1:' + port ? r.continue() : r.abort());
    const p = await c.newPage(); p.on('pageerror', e => { const k = norm(e.message || e); if (!o.err.includes(k)) o.err.push(k); o.raw[k] = String(e.message || e).split('\n')[0].slice(0, 200); }); p.on('dialog', d => d.dismiss().catch(() => {}));
    await p.goto(`http://127.0.0.1:${port}/${dir ? dir + '/' : ''}index.html`, { waitUntil: 'load', timeout: 45000 }); await p.waitForTimeout(3500);
    const m = await p.evaluate(w => { const s = getComputedStyle(document.body), D = document.documentElement;   /* چھپے body کا innerText بھی پورا متن دیتا ہے، اس لیے الگ دیکھیں؛ فون پر clientWidth خود پھیل جاتا ہے، اس لیے اصل چوڑائی w */
      return { t: s.display === 'none' || s.visibility === 'hidden' || +s.opacity === 0 ? 0 : (document.body.innerText || '').trim().length, x: D.scrollWidth - Math.min(w, D.clientWidth) }; }, w);
    o.blank = m.t < 5 ? 1 : 0; o.over = m.x > 3 ? m.x : 0;
  } catch (e) { o.blank = 2; o.why = String(e.message || e).split('\n')[0].slice(0, 160); }
  await c.close().catch(() => {}); return o;
}
function diff(a, b, dir, w) {
  const L = [], n = (dir || 'ایپ') + ' (' + w + 'px)';
  if (b.blank && !a.blank) L.push(['blank', `${n}: ایپ نہیں کھلی — صفحہ ${b.blank === 2 ? 'لوڈ نہیں ہوا: ' + b.why : 'خالی ہے'}`]);
  if (b.over && !a.over) L.push(['over', `${n}: صفحہ دائیں بائیں ہلتا ہے (${b.over}px چوڑا)`]);
  b.err.filter(e => !a.err.includes(e)).forEach(e => L.push(['e' + e, `${n}: JS خرابی — ${b.raw[e]}`]));
  return L;
}
(async () => {
  const s0 = await serve(oldRoot), s1 = await serve(newRoot), p0 = s0.address().port, p1 = s1.address().port, out = [], seen = new Set();
  const b = await chromium.launch(process.env.ZG_CHROME ? { executablePath: process.env.ZG_CHROME } : { channel: 'chrome' });
  for (const d of dirs) await Promise.all(W.map(async ([w, h]) => {
    const [x, y] = await Promise.all([look(b, p0, d, w, h), look(b, p1, d, w, h)]); let L = diff(x, y, d, w); if (!L.length) return;
    const [x2, y2] = await Promise.all([look(b, p0, d, w, h), look(b, p1, d, w, h)]), k = new Set(diff(x2, y2, d, w).map(z => z[0]));   /* دوبارہ: اتفاقی بات پر زپ نہ رکے */
    const inOld = new Set([...x.err, ...x2.err].map(e => 'e' + e)); L = L.filter(z => k.has(z[0]) && !inOld.has(z[0]));
    L.forEach(z => { const id = d + z[0] + (z[0][0] === 'e' ? '' : w); if (!seen.has(id)) { seen.add(id); out.push(z[1]); } });
  }));
  await b.close(); s0.close(); s1.close(); console.log('ZGRESULT ' + JSON.stringify(out)); process.exit(0);
})().catch(e => { console.log('ZGINFRA ' + String(e && e.message || e).split('\n')[0]); process.exit(0); });
'''


def smoke(files, tmp):
    """(خرابیاں، تنبیہ) — براؤزر ہی نہ چلے تو زپ نہیں رکتی، صرف تنبیہ"""
    dirs = [d for d in app_dirs(files) if os.path.isfile(os.path.join(d, 'index.html') if d else 'index.html') and head_blob((d + '/' if d else '') + 'index.html') is not None][:3]
    if not dirs:
        return [], 'none'
    try:
        old = os.path.join(tmp, 'old'); os.makedirs(old)
        tar = subprocess.run('git archive HEAD | tar -x -C "$ZG_OLD"', shell=True, env=dict(os.environ, ZG_OLD=old), capture_output=True, text=True)
        if tar.returncode:
            return [], 'git archive: ' + tar.stderr[:200]
        pw = os.path.join(tmp, 'pw'); os.makedirs(pw); env = dict(os.environ)
        if not env.get('ZG_CHROME'):
            r = subprocess.run(['npm', 'i', '--silent', '--no-audit', '--no-fund', '--prefix', pw, 'playwright-core@1.56.1'], capture_output=True, text=True, timeout=120)
            if r.returncode:
                return [], 'npm: ' + (r.stderr or r.stdout)[-200:]
        js = os.path.join(pw, 'smoke.cjs'); open(js, 'w', encoding='utf-8').write(SMOKE_JS)
        r = subprocess.run(['node', js, old, os.path.abspath('.'), json.dumps(dirs)], capture_output=True, text=True, timeout=300, env=env)
        m = re.search(r'^ZGRESULT (.*)$', r.stdout, re.M)
        if not m:
            return [], ((re.search(r'^ZGINFRA (.*)$', r.stdout, re.M) or [None, ''])[1] or r.stderr[-200:] or 'نتیجہ نہیں ملا')
        return json.loads(m.group(1)), ''
    except (subprocess.TimeoutExpired, OSError, ValueError) as e:
        return [], str(e)[:200]


def summary(text):
    f = os.environ.get('GITHUB_STEP_SUMMARY')
    if f:
        open(f, 'a', encoding='utf-8').write(text + '\n')


def main():
    files = changed_files()
    if not files:
        print('🛡️ زپ کا چوکیدار: کوئی بدلی فائل نہیں'); return 0
    with tempfile.TemporaryDirectory() as tmp:
        merged = []
        for st, path in files:
            if os.path.isfile(path):
                try:
                    r = merge_file(path, tmp)
                except Exception as e:
                    print(f'::warning::{path}: جوڑ نہیں ہو سکا ({e}) — زپ والی فائل ویسی')
                    r = None
                if r:
                    merged.append(r)
        for m in merged:
            msg = f"🛡️ {m['file']}: زپ پرانے ورژن ({m['base']}) سے بنی تھی — main کا بعد والا کام بچا لیا: " + '؛ '.join(m['kept'][:8])
            print('::notice::' + msg); summary('- ' + msg)
        errs = run_checks(files, tmp) + check_versions(files)
        if not errs:                       # کوڈ اور ورژن ٹھیک ہوں تب ہی براؤزر چلے (وقت بچے)
            errs, warn = smoke(files, tmp)
            if warn == 'none':
                pass                       # کوئی کھلنے والا صفحہ نہیں بدلا (صرف تصویر / متن)
            elif warn:
                print('::warning::🧪 براؤزر والی جانچ نہیں چل سکی (' + warn.replace('\n', ' ') + ') — باقی جانچ ٹھیک، زپ لگا دی')
            elif not errs:
                print('🧪 براؤزر: ایپ کھلی، نئی JS خرابی نہیں، فون (360 / 412) اور کمپیوٹر (1366) پر چوڑائی ٹھیک')
    if errs:
        for e in errs:
            print('::error::❌ ' + e); summary('- ❌ ' + e)
        # کچھ نہ لگے: سب فائلیں واپس main جیسی (زپ خود ورک فلو ہٹاتا ہے)
        tracked = [p for st, p in files if head_blob(p) is not None]
        new_files = [p for st, p in files if head_blob(p) is None]
        if tracked:
            git('checkout', 'HEAD', '--', *tracked)
        for p in new_files:
            git('rm', '-q', '--cached', '--ignore-unmatch', '--', p, check=False)
            try:
                os.remove(p)
            except OSError:
                pass
        print('::error::❌ زپ کی جانچ ناکام — کوئی فائل نہیں بدلی گئی؛ درست زپ دوبارہ اپلوڈ کریں۔')
        return 1
    print(f'🛡️ زپ کا چوکیدار: {len(files)} فائلیں جانچی گئیں، سب ٹھیک' + (f'؛ {len(merged)} فائلوں میں main کا نیا کام بچایا' if merged else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
