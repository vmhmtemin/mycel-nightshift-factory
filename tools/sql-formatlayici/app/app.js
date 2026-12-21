/* SQL Biçimlendirici — saf JS, bağımlılıksız. Tam ayrıştırıcı değildir. */
'use strict';

const CLAUSES = ['SELECT', 'FROM', 'WHERE', 'GROUP BY', 'ORDER BY', 'HAVING', 'LIMIT', 'OFFSET',
  'INSERT INTO', 'VALUES', 'UPDATE', 'SET', 'DELETE FROM', 'UNION', 'UNION ALL', 'EXCEPT', 'INTERSECT'];
const LIST_CLAUSES = ['SELECT', 'GROUP BY', 'ORDER BY', 'SET'];
const JOINS = ['JOIN', 'LEFT JOIN', 'RIGHT JOIN', 'INNER JOIN', 'FULL JOIN', 'CROSS JOIN',
  'LEFT OUTER JOIN', 'RIGHT OUTER JOIN', 'FULL OUTER JOIN'];
const WORDS = ['AND', 'OR', 'NOT', 'IN', 'LIKE', 'BETWEEN', 'IS', 'NULL', 'AS', 'ON', 'USING', 'CASE',
  'WHEN', 'THEN', 'ELSE', 'END', 'DISTINCT', 'ASC', 'DESC', 'EXISTS', 'INTO', 'TABLE', 'CREATE', 'DROP',
  'ALTER', 'ALL', 'ANY', 'TRUE', 'FALSE'];
// Çok sözcüklü anahtar kelimeler; uzun olan önce eşleşir.
const MULTI = [...CLAUSES, ...JOINS].filter(k => k.includes(' '))
  .sort((a, b) => b.split(' ').length - a.split(' ').length);
const SINGLE = new Set([...CLAUSES, ...JOINS, ...WORDS]);
const WORD_CH = /[\p{L}\p{N}_$@#]/u;

/** SQL metnini token listesine böler (boşluklar atılır; tırnak/yorum aynen korunur). */
function tokenize(sql) {
  const t = [];
  let i = 0;
  while (i < sql.length) {
    const ch = sql[i], nx = sql[i + 1];
    if (/\s/.test(ch)) { i++; continue; }
    if (ch === '-' && nx === '-') {
      let j = i;
      while (j < sql.length && sql[j] !== '\n') j++;
      t.push({ type: 'comment', value: sql.slice(i, j).replace(/\s+$/, ''), line: true });
      i = j;
    } else if (ch === '/' && nx === '*') {
      const e = sql.indexOf('*/', i + 2);
      const j = e < 0 ? sql.length : e + 2;
      t.push({ type: 'comment', value: sql.slice(i, j) });
      i = j;
    } else if (ch === "'" || ch === '"' || ch === '`') {
      let j = i + 1;
      while (j < sql.length) {
        if (sql[j] === ch) {
          if (sql[j + 1] === ch) { j += 2; continue; }
          j++; break;
        }
        j++;
      }
      t.push({ type: 'string', value: sql.slice(i, j) });
      i = j;
    } else if (WORD_CH.test(ch) || (ch === ':' && nx && WORD_CH.test(nx))) {
      let j = i + 1;
      while (j < sql.length && WORD_CH.test(sql[j])) j++;
      t.push({ type: 'word', value: sql.slice(i, j) });
      i = j;
    } else if (ch === '(' || ch === ')') { t.push({ type: ch, value: ch }); i++; }
    else if (ch === ',') { t.push({ type: 'comma', value: ch }); i++; }
    else if (ch === ';') { t.push({ type: 'semi', value: ch }); i++; }
    else if (ch === '.') { t.push({ type: 'dot', value: ch }); i++; }
    else {
      const two = sql.slice(i, i + 2);
      if (['<=', '>=', '<>', '!=', '||', '==', '::'].includes(two)) { t.push({ type: 'op', value: two }); i += 2; }
      else { t.push({ type: 'op', value: ch }); i++; }
    }
  }
  return mergeKeywords(t);
}

/** Ardışık sözcükleri (GROUP BY, LEFT JOIN...) tek anahtar kelime tokenında birleştirir. */
function mergeKeywords(tokens) {
  const out = [];
  for (let i = 0; i < tokens.length; i++) {
    const tk = tokens[i];
    if (tk.type !== 'word') { out.push(tk); continue; }
    let merged = false;
    for (const kw of MULTI) {
      const parts = kw.split(' ');
      const ok = parts.every((p, k) => tokens[i + k] && tokens[i + k].type === 'word'
        && tokens[i + k].value.toUpperCase() === p);
      if (ok) { const raw = tokens.slice(i, i + parts.length).map(x => x.value).join(' ');
        out.push({ type: 'kw', value: kw, raw }); i += parts.length - 1; merged = true; break; }
    }
    if (!merged) out.push(SINGLE.has(tk.value.toUpperCase()) ? { type: 'kw', value: tk.value.toUpperCase(), raw: tk.value } : tk);
  }
  return out;
}

function applyCase(tk, mode) {
  return mode === 'lower' ? tk.value.toLowerCase() : mode === 'preserve' ? tk.raw : tk.value;
}

/** İki token arasında boşluk gerekir mi? */
function needsSpace(prev, cur, prev2) {
  if (!prev) return false;
  if (prev.type === '(' || cur.type === ')' || cur.type === 'comma' || cur.type === 'semi') return false;
  if (prev.type === 'dot' || cur.type === 'dot') return false;
  if (prev.value === '::' || cur.value === '::') return false;
  if (cur.type === '(' && prev.type === 'word') {
    // fonksiyon çağrısı: boşluksuz; INSERT INTO t (a) gibi tablo adından sonra: boşluklu
    return !!(prev2 && prev2.type === 'kw' && ['INTO', 'INSERT INTO', 'TABLE', 'UPDATE', 'JOIN'].includes(prev2.value));
  }
  return true;
}

/**
 * SQL'i biçimlendirir.
 * options: { caseMode: 'upper'|'lower'|'preserve', indent: 2|4, minify: bool }
 */
function formatSQL(sql, options = {}) {
  const mode = options.caseMode || 'upper';
  const unit = ' '.repeat(options.indent === 4 ? 4 : 2);
  const minify = !!options.minify;
  const tokens = tokenize(String(sql));
  let out = '';
  let level = 0;           // alt sorgu derinliği
  let listClause = false;  // SELECT/GROUP BY/ORDER BY/SET listesi içinde miyiz
  const stack = [];        // açık parantezler: { sub, list }
  let prev = null, prev2 = null, atLineStart = true;

  const newline = (lvl) => {
    if (minify) return;
    out = out.replace(/ +$/, '') + '\n' + unit.repeat(lvl);
    atLineStart = true; prev = null;
  };
  const emit = (text, tk) => {
    if (!atLineStart && needsSpace(prev, tk, prev2)) out += ' ';
    out += text; atLineStart = false; prev2 = prev; prev = tk;
  };

  for (let i = 0; i < tokens.length; i++) {
    const tk = tokens[i];
    const next = tokens[i + 1];
    if (tk.type === 'kw') {
      const text = applyCase(tk, mode);
      if (CLAUSES.includes(tk.value) || JOINS.includes(tk.value)) {
        if (out && !atLineStart) newline(level);
        emit(text, tk);
        listClause = LIST_CLAUSES.includes(tk.value);
        if (listClause) newline(level + 1);
      } else if ((tk.value === 'AND' || tk.value === 'OR') && !stack.length && !listClause) {
        newline(level + 1);
        emit(text, tk);
      } else {
        emit(text, tk);
      }
    } else if (tk.type === '(') {
      const sub = !!(next && next.type === 'kw' && next.value === 'SELECT');
      emit('(', tk);
      stack.push({ sub, list: listClause });
      if (sub) { level++; listClause = false; }
    } else if (tk.type === ')') {
      const top = stack.pop() || { sub: false, list: false };
      if (top.sub) { level = Math.max(0, level - 1); newline(level); }
      emit(')', tk);
      listClause = top.list;
    } else if (tk.type === 'comma') {
      emit(',', tk);
      // virgülde satır sonu: yalnızca liste ifadesinde ve parantez dışında (ya da alt sorgu gövdesinde)
      const inner = stack[stack.length - 1];
      if (listClause && (!inner || inner.sub)) newline(level + 1);
    } else if (tk.type === 'semi') {
      emit(';', tk);
      listClause = false; level = 0;
      if (next) { newline(0); if (!minify) out += '\n'; }
    } else if (tk.type === 'comment') {
      emit(tk.value, tk);
      if (tk.line) {
        out += '\n' + (minify ? '' : unit.repeat(level + (listClause ? 1 : 0)));
        atLineStart = true; prev = null;
      }
    } else {
      emit(tk.value, tk);
    }
  }
  return out.trim();
}

/** Tek satıra sıkıştırır (-- yorumlarından sonra satır sonu korunur, yoksa sorgu bozulur). */
function minifySQL(sql) { return formatSQL(sql, { minify: true, caseMode: 'preserve' }); }

/** Parantez ve tırnak dengesini denetler: { ok, message }. */
function checkBalance(sql) {
  let depth = 0, quote = null, i = 0;
  while (i < sql.length) {
    const ch = sql[i], nx = sql[i + 1];
    if (quote) {
      if (ch === quote) {
        if (nx === quote) { i += 2; continue; }
        quote = null;
      }
    } else if (ch === '-' && nx === '-') {
      while (i < sql.length && sql[i] !== '\n') i++;
      continue;
    } else if (ch === '/' && nx === '*') {
      const e = sql.indexOf('*/', i + 2);
      if (e < 0) return { ok: false, message: 'Kapanmamış /* yorum' };
      i = e + 2; continue;
    } else if (ch === "'" || ch === '"' || ch === '`') quote = ch;
    else if (ch === '(') depth++;
    else if (ch === ')') {
      depth--;
      if (depth < 0) return { ok: false, message: 'Fazladan kapatan parantez ")"' };
    }
    i++;
  }
  if (quote) return { ok: false, message: 'Kapanmamış tırnak ' + quote };
  if (depth > 0) return { ok: false, message: depth + ' parantez kapatılmamış' };
  return { ok: true, message: 'Parantez ve tırnaklar dengeli' };
}

const api = { tokenize, formatSQL, minifySQL, checkBalance };
if (typeof module !== 'undefined' && module.exports) module.exports = api;

if (typeof document !== 'undefined') {
  const $ = (id) => document.getElementById(id);
  const run = () => {
    const src = $('inputSql').value;
    $('outputSql').value = formatSQL(src, {
      caseMode: $('caseSelect').value === 'upper' ? 'upper' : $('caseSelect').value === 'lower' ? 'lower' : 'preserve',
      indent: Number($('indentSelect').value),
      minify: $('formatSelect').value === 'minify',
    });
    const r = checkBalance(src);
    const m = $('balanceMsg');
    m.textContent = r.message;
    m.className = 'balance-msg ' + (r.ok ? 'ok' : 'error');
  };
  $('formatBtn').addEventListener('click', run);
  ['formatSelect', 'indentSelect', 'caseSelect'].forEach(id => $(id).addEventListener('change', run));
  $('pasteBtn').addEventListener('click', async () => {
    try { $('inputSql').value = await navigator.clipboard.readText(); run(); }
    catch (e) {
      $('balanceMsg').textContent = 'Pano okunamadı; elle yapıştırın.';
      $('balanceMsg').className = 'balance-msg error';
    }
  });
  $('copyBtn').addEventListener('click', async () => {
    const o = $('outputSql');
    o.select();
    try { await navigator.clipboard.writeText(o.value); $('copyBtn').textContent = 'Kopyalandı ✓'; }
    catch (e) { document.execCommand('copy'); }
    setTimeout(() => { $('copyBtn').textContent = 'Kopyala'; }, 1200);
  });
  $('clearBtn').addEventListener('click', () => {
    $('inputSql').value = ''; $('outputSql').value = ''; $('balanceMsg').textContent = '';
  });
}
