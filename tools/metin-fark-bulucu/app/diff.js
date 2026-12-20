/**
 * diff.js - Satır bazlı LCS diff + kelime bazlı vurgulama.
 * Sıfır dış bağımlılık, tamamen istemci taraflı.
 */

(function(root, factory) {
  'use strict';
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.Diff = factory();
  }
}(typeof self !== 'undefined' ? self : this, function() {
  'use strict';

  var MAX_LINES = 5000;

  /**
   * İki dizi arasında LCS tabanlı diff hesaplar.
   * @returns {Array} [{aIdx, bIdx, type}] type: 'equal' | 'add' | 'delete'
   */
  function lcsDiff(a, b) {
    // Ortak baş ve son kısımları kırp: dp tablosu küçülür.
    var s = 0;
    while (s < a.length && s < b.length && a[s] === b[s]) s++;
    var ea = a.length, eb = b.length;
    while (ea > s && eb > s && a[ea - 1] === b[eb - 1]) { ea--; eb--; }

    var m = ea - s, n = eb - s, w = n + 1;
    var dp = new Uint32Array((m + 1) * w);
    var i, j, k;
    for (i = 1; i <= m; i++) {
      for (j = 1; j <= n; j++) {
        dp[i * w + j] = a[s + i - 1] === b[s + j - 1]
          ? dp[(i - 1) * w + j - 1] + 1
          : Math.max(dp[(i - 1) * w + j], dp[i * w + j - 1]);
      }
    }

    // Geri izleme (sondan başa), sonra ters çevir.
    var mid = [];
    i = m; j = n;
    while (i > 0 || j > 0) {
      if (i > 0 && j > 0 && a[s + i - 1] === b[s + j - 1]) {
        mid.push({ aIdx: s + i - 1, bIdx: s + j - 1, type: 'equal' });
        i--; j--;
      } else if (j > 0 && (i === 0 || dp[i * w + j - 1] >= dp[(i - 1) * w + j])) {
        mid.push({ aIdx: null, bIdx: s + j - 1, type: 'add' });
        j--;
      } else {
        mid.push({ aIdx: s + i - 1, bIdx: null, type: 'delete' });
        i--;
      }
    }
    mid.reverse();

    var result = [];
    for (k = 0; k < s; k++) result.push({ aIdx: k, bIdx: k, type: 'equal' });
    for (k = 0; k < mid.length; k++) result.push(mid[k]);
    for (k = 0; k < a.length - ea; k++) {
      result.push({ aIdx: ea + k, bIdx: eb + k, type: 'equal' });
    }
    return result;
  }

  /** Metni satırlara böler (CRLF normalize; boş metin = 0 satır). */
  function splitLines(text) {
    return text === '' ? [] : text.replace(/\r\n?/g, '\n').split('\n');
  }

  /**
   * İki metni satır bazlı karşılaştırır.
   * @returns {Array} [{type, lineA, lineB, idxA, idxB}]
   */
  function diffLines(textA, textB) {
    var linesA = splitLines(textA);
    var linesB = splitLines(textB);
    return lcsDiff(linesA, linesB).map(function(item) {
      return {
        type: item.type,
        lineA: item.aIdx !== null ? linesA[item.aIdx] : null,
        lineB: item.bIdx !== null ? linesB[item.bIdx] : null,
        idxA: item.aIdx,
        idxB: item.bIdx
      };
    });
  }

  /**
   * İki satır arasındaki kelime bazlı farkı bulur.
   * @returns {Array} [{text, type}]
   */
  function diffWords(lineA, lineB) {
    var wordsA = lineA.split(/(\s+)/);
    var wordsB = lineB.split(/(\s+)/);
    return lcsDiff(wordsA, wordsB).map(function(item) {
      return {
        text: item.aIdx !== null ? wordsA[item.aIdx] : wordsB[item.bIdx],
        type: item.type
      };
    });
  }

  /** Toplam satır sayısı sınırı aşıyor mu? */
  function tooLarge(textA, textB) {
    return splitLines(textA).length + splitLines(textB).length > MAX_LINES;
  }

  /**
   * Satır farkını gösterim satırlarına çevirir. Ardışık silinen+eklenen
   * bloklar çiftlenip 'change' olur ve kelime farkı (words) taşır.
   * @returns {Array} [{type, idxA, idxB, text?, words?}]
   */
  function diffRows(textA, textB) {
    if (tooLarge(textA, textB)) {
      throw new Error('Girdi çok büyük: toplam ' + MAX_LINES + ' satırı geçemez.');
    }
    var ops = diffLines(textA, textB);
    var rows = [];
    var k = 0, p;
    while (k < ops.length) {
      if (ops[k].type === 'equal') {
        rows.push({ type: 'equal', idxA: ops[k].idxA, idxB: ops[k].idxB, text: ops[k].lineA });
        k++;
        continue;
      }
      var dels = [], adds = [];
      while (k < ops.length && ops[k].type === 'delete') dels.push(ops[k++]);
      while (k < ops.length && ops[k].type === 'add') adds.push(ops[k++]);
      var pairs = Math.min(dels.length, adds.length);
      for (p = 0; p < pairs; p++) {
        rows.push({ type: 'change', idxA: dels[p].idxA, idxB: adds[p].idxB,
                    words: diffWords(dels[p].lineA, adds[p].lineB) });
      }
      for (p = pairs; p < dels.length; p++) {
        rows.push({ type: 'delete', idxA: dels[p].idxA, idxB: null, text: dels[p].lineA });
      }
      for (p = pairs; p < adds.length; p++) {
        rows.push({ type: 'add', idxA: null, idxB: adds[p].idxB, text: adds[p].lineB });
      }
    }
    return rows;
  }

  return {
    MAX_LINES: MAX_LINES,
    diffLines: diffLines,
    diffWords: diffWords,
    diffRows: diffRows,
    tooLarge: tooLarge
  };
}));
