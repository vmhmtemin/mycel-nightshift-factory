/**
 * app.js - Arayüz mantığı. Tüm işlemler istemci taraflı, ağ isteği yok.
 * Metinler yalnızca textContent ile yazılır (HTML enjeksiyonu yok).
 */
(function() {
  'use strict';

  var $ = function(id) { return document.getElementById(id); };
  var textareas = { A: $('textareaA'), B: $('textareaB') };
  var warning = $('warning');
  var diffOutput = $('diffOutput');
  var diffSummary = $('diffSummary');
  var btnCopy = $('btnCopy');
  var lastSummary = '';

  ['A', 'B'].forEach(function(side) {
    $('btnPaste' + side).addEventListener('click', function() {
      navigator.clipboard.readText().then(function(t) {
        textareas[side].value = t;
      }).catch(function() {
        textareas[side].focus(); // Erişim yoksa kullanıcı Ctrl+V ile yapıştırır.
      });
    });
    $('btnLoad' + side).addEventListener('click', function() { $('fileInput' + side).click(); });
    $('fileInput' + side).addEventListener('change', function(e) {
      var file = e.target.files[0];
      if (!file) return;
      var reader = new FileReader();
      reader.onload = function() { textareas[side].value = String(reader.result); };
      reader.readAsText(file);
      e.target.value = '';
    });
  });

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }

  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }

  function rowContent(row) {
    var c = el('div', 'diff-content');
    if (row.type === 'change') {
      row.words.forEach(function(w) {
        if (w.type === 'equal') c.appendChild(document.createTextNode(w.text));
        else c.appendChild(el('span', w.type === 'add' ? 'word-add' : 'word-delete', w.text));
      });
    } else {
      c.textContent = row.text;
    }
    return c;
  }

  function plainRow(row) {
    if (row.type === 'equal') return '  ' + row.text;
    if (row.type === 'add') return '+ ' + row.text;
    if (row.type === 'delete') return '- ' + row.text;
    var a = '', b = '';
    row.words.forEach(function(w) {
      if (w.type !== 'add') a += w.text;
      if (w.type !== 'delete') b += w.text;
    });
    return '- ' + a + '\n+ ' + b;
  }

  function compare() {
    var a = textareas.A.value, b = textareas.B.value;
    clear(diffOutput);
    clear(diffSummary);
    lastSummary = '';
    if (Diff.tooLarge(a, b)) {
      warning.textContent = '⚠️ Girdi çok büyük (toplam ' + Diff.MAX_LINES +
        ' satırdan fazla). Karşılaştırma reddedildi.';
      warning.classList.remove('hidden');
      return;
    }
    warning.classList.add('hidden');

    var rows = Diff.diffRows(a, b);
    var counts = { equal: 0, add: 0, delete: 0, change: 0 };
    var frag = document.createDocumentFragment();
    rows.forEach(function(row) {
      counts[row.type]++;
      var line = el('div', 'diff-line diff-' + row.type);
      line.appendChild(el('div', 'diff-idx', row.idxA === null ? '' : String(row.idxA + 1)));
      line.appendChild(el('div', 'diff-idx', row.idxB === null ? '' : String(row.idxB + 1)));
      line.appendChild(rowContent(row));
      frag.appendChild(line);
    });
    diffOutput.appendChild(frag);

    var stats = [
      ['Eşleşen satır', counts.equal], ['Değişen satır', counts.change],
      ['Eklenen satır', counts.add], ['Silinen satır', counts.delete]
    ];
    stats.forEach(function(s) {
      var d = el('div');
      d.appendChild(el('strong', null, s[0] + ': '));
      d.appendChild(document.createTextNode(String(s[1])));
      diffSummary.appendChild(d);
    });

    var header = stats.map(function(s) { return s[0] + ': ' + s[1]; }).join(', ');
    lastSummary = header + '\n\n' + rows.filter(function(r) { return r.type !== 'equal'; })
      .map(plainRow).join('\n');
  }

  $('btnCompare').addEventListener('click', compare);

  btnCopy.addEventListener('click', function() {
    if (!lastSummary) return;
    navigator.clipboard.writeText(lastSummary).then(function() {
      btnCopy.textContent = 'Kopyalandı!';
      setTimeout(function() { btnCopy.textContent = 'Fark Özetini Kopyala'; }, 2000);
    }).catch(function() {
      btnCopy.textContent = 'Kopyalanamadı';
      setTimeout(function() { btnCopy.textContent = 'Fark Özetini Kopyala'; }, 2000);
    });
  });
})();
