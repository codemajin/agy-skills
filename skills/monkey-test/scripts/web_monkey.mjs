#!/usr/bin/env node
// Web UI smart monkey on Playwright: seeded random actions over visible interactive elements,
// with origin restriction, denylist, error oracles, action log, replay and ddmin shrinking.
//
//   node web_monkey.mjs --url http://localhost:3000 [--seed 42] [--steps 200] [--out DIR]
//        [--max-seconds 300] [--allow-origin URL]... [--deny REGEX]... [--ignore-error REGEX]...
//        [--weights JSON] [--stop-on-first] [--shrink] [--replay actions.jsonl] [--headed]
//        [--browser chromium|firefox|webkit] [--action-timeout 3000] [--invariant JS_EXPR]... [--shrink-budget 100]
//
// Exit code: 0 = no failures, 1 = failures found, 2 = script/setup error.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

// ---------- args ----------
function parseArgs(argv) {
  const multi = new Set(['allow-origin', 'deny', 'ignore-error', 'invariant']);
  const flags = new Set(['stop-on-first', 'shrink', 'headed', 'help']);
  const o = { 'allow-origin': [], deny: [], 'ignore-error': [], invariant: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith('--')) throw new Error(`unexpected argument: ${a}`);
    const k = a.slice(2);
    if (flags.has(k)) { o[k] = true; continue; }
    const v = argv[++i];
    if (v === undefined) throw new Error(`missing value for ${a}`);
    if (multi.has(k)) o[k].push(v); else o[k] = v;
  }
  return o;
}

let opts;
try { opts = parseArgs(process.argv.slice(2)); } catch (e) { console.error(String(e.message)); process.exit(2); }
if (opts.help || !opts.url) {
  console.error('usage: node web_monkey.mjs --url URL [--seed N] [--steps N] [--out DIR] [--shrink] [--replay FILE] ...');
  process.exit(opts.help ? 0 : 2);
}

async function loadPlaywright() {
  const tries = [() => import('playwright'), () => import('@playwright/test'),
    () => createRequire(path.join(process.cwd(), 'noop.js'))('playwright'),
    () => createRequire(path.join(process.cwd(), 'noop.js'))('@playwright/test')];
  for (const t of tries) { try { const m = await t(); return m.default ?? m; } catch { /* next */ } }
  console.error('playwright not found. Install it (npm i -D playwright && npx playwright install chromium) '
    + 'in the current directory, or run with NODE_PATH=<dir>/node_modules.');
  process.exit(2);
}

const SEED = opts.seed !== undefined ? Number(opts.seed) >>> 0 : (Math.floor(Math.random() * 2 ** 31) >>> 0);
const STEPS = Number(opts.steps ?? 200);
const MAX_MS = Number(opts['max-seconds'] ?? 300) * 1000;
const ACTION_TIMEOUT = Number(opts['action-timeout'] ?? 3000);
const START_URL = opts.url;
const ALLOWED = new Set([new URL(START_URL).origin, ...opts['allow-origin'].map(u => new URL(u).origin)]);
// Default denylist covering English and Japanese destructive/auth/payment UI labels
const DEFAULT_DENY = String.raw`log ?out|sign ?out|ログアウト|サインアウト|削除|delete|remove|destroy|購入|purchase|checkout|pay(ment)?\b|支払|決済|退会|unsubscribe|^mailto:|^tel:`;
const DENY = new RegExp([DEFAULT_DENY, ...opts.deny].join('|'), 'i');
const IGNORE = opts['ignore-error'].map(r => new RegExp(r, 'i'));
const INVARIANTS = opts.invariant; // JS expressions evaluated in the page after every step; falsy or throwing = violation
const SHRINK_BUDGET = Number(opts['shrink-budget'] ?? 100);
const WEIGHTS = { click: 45, type: 22, select: 6, key: 10, scroll: 7, rapid: 4, back: 3, reload: 3,
  ...(opts.weights ? JSON.parse(opts.weights) : {}) };
const OUT = opts.out ?? path.join('monkey-runs', `${new Date().toISOString().replace(/[-:]/g, '').replace(/\..+/, '').replace('T', '-')}-seed${SEED}`);
fs.mkdirSync(OUT, { recursive: true });

// ---------- rng ----------
function mulberry32(a) {
  return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const pick = (rng, arr) => arr[Math.floor(rng() * arr.length)];
function weighted(rng, w) {
  const entries = Object.entries(w).filter(([, v]) => v > 0);
  let r = rng() * entries.reduce((s, [, v]) => s + v, 0);
  for (const [k, v] of entries) { if ((r -= v) < 0) return k; }
  return entries[entries.length - 1][0];
}
// Fuzz input corpus including Unicode/i18n (emoji, combining marks, RTL, CJK), injection strings, and numeric/date edges
const TEXTS = ['', ' ', 'a', 'monkey', 'A'.repeat(5000), '😀👨‍👩‍👧', 'é', 'שלום', '漢字テスト', '<script>alert(1)</script>',
  "' OR 1=1 --", '%00', '\\', '-1', '0', '2147483648', '1e309', 'NaN', '3.14', '2024-02-30', '../../etc/passwd',
  'test@example.com', '@', 'null', 'undefined', '{"a":1}'];
const KEYS = ['Enter', 'Escape', 'Tab', 'Shift+Tab', 'ArrowDown', 'ArrowUp', 'ArrowLeft', 'ArrowRight', 'Backspace', 'Space', 'PageDown'];
function randText(rng) {
  if (rng() < 0.7) return pick(rng, TEXTS);
  const n = Math.floor(rng() * 40); let s = '';
  for (let i = 0; i < n; i++) s += String.fromCharCode(32 + Math.floor(rng() * 95));
  return s;
}

// ---------- page helpers ----------
const ENUMERATE = () => {
  const SEL = 'a[href],button,input,select,textarea,summary,[role=button],[role=link],[role=tab],[role=checkbox],'
    + '[role=menuitem],[onclick],[contenteditable=""],[contenteditable=true],label[for]';
  const cssPath = (el) => {
    const parts = [];
    while (el && el.nodeType === 1 && el !== document.documentElement) {
      if (el.id && document.querySelectorAll('#' + CSS.escape(el.id)).length === 1) { parts.unshift('#' + CSS.escape(el.id)); break; }
      let i = 1, s = el; while ((s = s.previousElementSibling)) if (s.tagName === el.tagName) i++;
      parts.unshift(`${el.tagName.toLowerCase()}:nth-of-type(${i})`);
      el = el.parentElement;
    }
    return parts.join(' > ');
  };
  const out = [];
  for (const el of document.querySelectorAll(SEL)) {
    if (el.closest('[data-monkey-skip]')) continue;
    const r = el.getBoundingClientRect(); const st = getComputedStyle(el);
    if (r.width < 1 || r.height < 1 || st.visibility === 'hidden' || st.display === 'none' || el.disabled) continue;
    const tag = el.tagName.toLowerCase(); const type = (el.getAttribute('type') || '').toLowerCase();
    if (type === 'file' || el.hasAttribute('download')) continue;
    out.push({
      selector: cssPath(el), tag, type,
      text: (el.innerText || el.value || '').trim().slice(0, 80),
      label: [el.getAttribute('aria-label'), el.getAttribute('title'), el.getAttribute('name'), el.id].filter(Boolean).join(' ').slice(0, 80),
      href: el.getAttribute('href') || '',
      formAction: el.form?.getAttribute('action') || '',
      options: tag === 'select' ? [...el.options].map(o => o.value) : undefined,
      typeable: (tag === 'input' && !['checkbox', 'radio', 'submit', 'button', 'reset', 'image', 'range', 'color', 'hidden'].includes(type))
        || tag === 'textarea' || el.isContentEditable,
    });
  }
  return out;
};

const isDenied = (c) => DENY.test(c.text) || DENY.test(c.label) || DENY.test(c.href) || DENY.test(c.formAction)
  || (/^https?:/i.test(c.href) && !ALLOWED.has(new URL(c.href).origin));

const normalize = (s) => String(s).replace(/https?:\/\/[^\s)]+/g, '<URL>').replace(/0x[0-9a-f]+/gi, '<ADDR>')
  .replace(/\d+/g, '<N>').replace(/\s+/g, ' ').trim().slice(0, 200);

function chooseAction(rng, cands) {
  const safe = cands.filter(c => !isDenied(c));
  for (let attempt = 0; attempt < 5; attempt++) {
    const kind = weighted(rng, WEIGHTS);
    if (kind === 'click' || kind === 'rapid') {
      if (!safe.length) continue;
      const c = pick(rng, safe);
      return { action: kind, selector: c.selector, desc: `${c.tag} "${c.text || c.label}"` };
    }
    if (kind === 'type') {
      const t = safe.filter(c => c.typeable);
      if (!t.length) continue;
      const c = pick(rng, t);
      return { action: 'type', selector: c.selector, value: randText(rng), submit: rng() < 0.3, desc: `${c.tag}[${c.type}] "${c.label}"` };
    }
    if (kind === 'select') {
      const s = safe.filter(c => c.options?.length);
      if (!s.length) continue;
      const c = pick(rng, s);
      return { action: 'select', selector: c.selector, value: pick(rng, c.options), desc: `select "${c.label}"` };
    }
    if (kind === 'key') return { action: 'key', key: pick(rng, KEYS) };
    if (kind === 'scroll') return { action: 'scroll', dx: 0, dy: Math.floor(rng() * 1600) - 600 };
    if (kind === 'back') return { action: 'back' };
    if (kind === 'reload') return { action: 'reload' };
  }
  return { action: 'scroll', dx: 0, dy: 300 };
}

async function perform(page, a) {
  const o = { timeout: ACTION_TIMEOUT };
  switch (a.action) {
    case 'click': await page.locator(a.selector).first().click(o); break;
    case 'rapid': { const l = page.locator(a.selector).first(); for (let i = 0; i < 3; i++) await l.click({ ...o, delay: 0 }); break; }
    case 'type': { const l = page.locator(a.selector).first(); await l.fill(a.value, o); if (a.submit) await l.press('Enter', o); break; }
    case 'select': await page.locator(a.selector).first().selectOption(a.value, o); break;
    case 'key': await page.keyboard.press(a.key); break;
    case 'scroll': await page.mouse.wheel(a.dx, a.dy); break;
    case 'back': await page.goBack({ timeout: ACTION_TIMEOUT }).catch(() => {}); break;
    case 'reload': await page.reload({ timeout: ACTION_TIMEOUT * 3 }); break;
  }
}

// ---------- one session ----------
async function session(browser, { actions = null, rng = null, steps = STEPS, stopOnFirst = false, stopOnSignature = null, record = null, shots = false }) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: 'ja-JP', timezoneId: 'Asia/Tokyo' });
  const failures = []; const done = []; let step = -1; let skipped = 0;
  const t0 = Date.now();
  const add = (type, message, extra = '') => {
    if (IGNORE.some(r => r.test(message))) return;
    failures.push({ step, type, message: String(message).slice(0, 2000), signature: `${type}|${normalize(message)}${extra ? '|' + extra : ''}` });
  };
  await context.route('**/*', (route) => {
    const u = route.request().url();
    if (/^(data|blob|about):/.test(u)) return route.continue();
    let origin; try { origin = new URL(u).origin; } catch { return route.abort(); }
    return ALLOWED.has(origin) || u.startsWith('file:') ? route.continue() : route.abort('blockedbyclient');
  });
  let page = null;
  context.on('page', p => { if (page && p !== page) p.close().catch(() => {}); });
  page = await context.newPage();
  page.on('dialog', d => d.dismiss().catch(() => {}));
  page.on('pageerror', e => add('pageerror', `${e.name}: ${e.message}`, normalize((e.stack || '').split('\n')[1] || '')));
  page.on('console', m => { if (m.type() === 'error' && !/net::ERR_BLOCKED_BY_CLIENT|ERR_FAILED/.test(m.text())) add('console.error', m.text()); });
  page.on('response', r => { if (r.status() >= 500) add('http5xx', `${r.request().method()} ${new URL(r.url()).pathname} ${r.status()}`); });
  page.on('crash', () => add('crash', 'page crashed'));

  let stopped = false;
  try {
    await page.goto(START_URL, { timeout: 30000 });
    const total = actions ? actions.length : steps;
    for (step = 0; step < total; step++) {
      if (!actions && Date.now() - t0 > MAX_MS) { console.error('[web_monkey] time budget reached'); break; }
      // recover if we left the allowed origins
      let cur; try { cur = new URL(page.url()); } catch { cur = null; }
      if (!cur || (!ALLOWED.has(cur.origin) && cur.protocol !== 'file:')) await page.goto(START_URL, { timeout: 30000 }).catch(() => {});
      let a;
      if (actions) a = actions[step];
      else a = chooseAction(rng, await page.evaluate(ENUMERATE).catch(() => []));
      const before = failures.length;
      let note = 'ok';
      try { await perform(page, a); } catch (e) { skipped++; note = 'skipped: ' + String(e.message).split('\n')[0].slice(0, 120); }
      await page.waitForTimeout(30);
      const alive = await Promise.race([page.evaluate(() => 1).then(() => true).catch(() => true),
        new Promise(r => setTimeout(() => r(false), 5000))]);
      if (!alive) add('hang', 'page did not respond within 5s');
      else for (const expr of INVARIANTS) {
        const ok = await page.evaluate(`(() => { try { return !!(${expr}); } catch (e) { return 'throw: ' + e.message; } })()`).catch(() => true);
        if (ok !== true) add('invariant', `invariant violated: ${expr}${typeof ok === 'string' ? ' (' + ok + ')' : ''}`);
      }
      const rec = { step, ...a, result: note, url: page.url() };
      done.push(a);
      if (record) record.write(JSON.stringify(rec) + '\n');
      if (failures.length > before) {
        if (shots) await page.screenshot({ path: path.join(OUT, `failure-step${step}.png`) }).catch(() => {});
        if (stopOnFirst || !alive || failures.some(f => f.type === 'crash')
          || (stopOnSignature && failures.some(f => f.signature === stopOnSignature))) { stopped = true; break; }
      }
    }
  } finally {
    await context.close().catch(() => {});
  }
  return { failures, actions: done, stopped, skipped };
}

// ---------- ddmin ----------
async function ddmin(items, test, budget) {
  let used = 0, n = 2;
  while (items.length >= 2 && used < budget) {
    const chunk = Math.max(1, Math.floor(items.length / n));
    const subsets = []; for (let i = 0; i < items.length; i += chunk) subsets.push(items.slice(i, i + chunk));
    let reduced = false;
    for (let i = 0; i < subsets.length && used < budget; i++) {
      used++; if (await test(subsets[i])) { items = subsets[i]; n = 2; reduced = true; break; }
      if (subsets.length > 2) { const comp = subsets.filter((_, j) => j !== i).flat(); used++;
        if (await test(comp)) { items = comp; n = Math.max(n - 1, 2); reduced = true; break; } }
    }
    if (!reduced) { if (n >= items.length) break; n = Math.min(n * 2, items.length); }
  }
  return { items, used };
}

// ---------- main ----------
const pw = await loadPlaywright();
const browserType = pw[opts.browser ?? 'chromium'];
let browser;
try { browser = await browserType.launch({ headless: !opts.headed }); }
catch (e) { console.error(`failed to launch browser: ${e.message.split('\n')[0]}\nTry: npx playwright install ${opts.browser ?? 'chromium'}`); process.exit(2); }

let exitCode = 0;
try {
  console.error(`[web_monkey] seed=${SEED} url=${START_URL} out=${OUT}`);
  const t0 = Date.now();
  let res;
  if (opts.replay) {
    const acts = fs.readFileSync(opts.replay, 'utf8').trim().split('\n').filter(Boolean).map(l => JSON.parse(l))
      .map(({ step, result, url, ...a }) => a);
    const rec = fs.createWriteStream(path.join(OUT, 'replay-actions.jsonl'));
    res = await session(browser, { actions: acts, record: rec, shots: true });
    rec.end();
  } else {
    const rec = fs.createWriteStream(path.join(OUT, 'actions.jsonl'));
    res = await session(browser, { rng: mulberry32(SEED), stopOnFirst: !!opts['stop-on-first'], record: rec, shots: true });
    rec.end();
  }

  // group by signature
  const groups = new Map();
  for (const f of res.failures) {
    const g = groups.get(f.signature) ?? { signature: f.signature, type: f.type, message: f.message, count: 0, first_step: f.step };
    g.count++; groups.set(f.signature, g);
  }
  const grouped = [...groups.values()];

  if (opts.shrink) {
    // shrink every distinct signature independently (each from the prefix ending at its first occurrence)
    for (const [gi, target] of grouped.entries()) {
      const prefix = res.actions.slice(0, target.first_step + 1);
      const reproduces = async (acts) => {
        if (!acts.length) return false;
        const r = await session(browser, { actions: acts, stopOnSignature: target.signature });
        return r.failures.some(f => f.signature === target.signature);
      };
      const rate = [];
      for (let i = 0; i < 3; i++) rate.push(await reproduces(prefix));
      target.reproduce_rate = `${rate.filter(Boolean).length}/3`;
      if (!rate.some(Boolean)) continue;
      let { items, used } = await ddmin(prefix, reproduces, SHRINK_BUDGET);
      // simplify typed values: binary-search the shortest prefix of each long value that still fails
      for (const a of items) {
        if (typeof a.value !== 'string' || a.value.length <= 8) continue;
        let lo = 1, hi = a.value.length; const orig = a.value;
        while (lo < hi && used < SHRINK_BUDGET * 2) {
          const mid = Math.floor((lo + hi) / 2); a.value = orig.slice(0, mid); used++;
          if (await reproduces(items)) hi = mid; else lo = mid + 1;
        }
        a.value = orig.slice(0, hi);
      }
      const file = path.join(OUT, `minimal-${gi + 1}.jsonl`);
      fs.writeFileSync(file, items.map(a => JSON.stringify(a)).join('\n') + '\n');
      Object.assign(target, { minimal_actions: items.length, shrink_tests: used, original_actions: prefix.length,
        minimal_file: file, budget_exhausted: used >= SHRINK_BUDGET });
    }
  }

  const summary = { seed: SEED, url: START_URL, mode: opts.replay ? 'replay' : 'random', steps_executed: res.actions.length,
    seconds: Math.round((Date.now() - t0) / 100) / 10, failures: grouped.length,
    skipped_actions: res.skipped, out: OUT };
  fs.writeFileSync(path.join(OUT, 'failures.json'), JSON.stringify({ seed: SEED, failures: grouped }, null, 2));
  fs.writeFileSync(path.join(OUT, 'summary.json'), JSON.stringify(summary, null, 2));
  console.log(JSON.stringify(summary, null, 2));
  for (const g of grouped) {
    console.log(`\n[${g.type}] x${g.count} first at step ${g.first_step}: ${g.message.split('\n')[0]}`
      + (g.minimal_actions !== undefined ? `\n  shrunk ${g.original_actions} -> ${g.minimal_actions} actions (${g.minimal_file}), reproduce ${g.reproduce_rate}` : '')
      + (g.reproduce_rate && g.minimal_actions === undefined ? `\n  reproduce ${g.reproduce_rate}` : ''));
  }
  exitCode = grouped.length ? 1 : 0;
} catch (e) {
  console.error(`[web_monkey] error: ${e.stack || e}`);
  exitCode = 2;
} finally {
  await browser.close().catch(() => {});
}
process.exit(exitCode);
