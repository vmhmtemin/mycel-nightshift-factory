/* Karusel kodu üreticisi: DOM kullanmayan saf fonksiyonlar. */
(function (root) {
  'use strict';

  const MAX_SLIDES = 10;
  const DEFAULT_COLOR = '#336699';

  const CSS = `.mk-carousel{position:relative;max-width:800px;margin:0 auto;font-family:system-ui,sans-serif}
.mk-slide{position:relative;height:360px}
.mk-slide[hidden]{display:none}
.mk-slide img{width:100%;height:100%;object-fit:cover;display:block}
.mk-caption{position:absolute;left:16px;bottom:16px;right:16px;padding:8px 12px;background:rgba(0,0,0,.6);color:#fff;border-radius:4px}
.mk-arrow{position:absolute;top:180px;transform:translateY(-50%);border:0;padding:10px 14px;background:rgba(0,0,0,.6);color:#fff;cursor:pointer}
.mk-prev{left:8px}
.mk-next{right:8px}
.mk-dots{display:flex;justify-content:center;gap:8px;padding:10px}
.mk-dot{width:12px;height:12px;padding:0;border:0;border-radius:50%;background:#bbb;cursor:pointer}
.mk-dot[aria-current="true"]{background:#333}`;

  /** HTML metin ve öznitelik değerleri için özel karakterleri kaçışlar. */
  function escapeHtml(text) {
    const map = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
    return String(text).replace(/[&<>"']/g, (c) => map[c]);
  }

  /** Yalnızca http/https adresleri ve göreli yolları kabul eder. */
  function isSafeUrl(url) {
    const value = String(url || '').trim();
    // Boşluk, kontrol karakteri ve ters bölü, tarayıcının adresi farklı okumasına yol açabilir.
    if (!value || /[\u0000-\u0020\\]/.test(value)) return false;
    if (/^https?:\/\/[^/?#]/i.test(value)) return true;
    if (value.startsWith('//') || value.startsWith('#')) return false;
    return !/^[^/?#]*:/.test(value); // ilk parçada ':' varsa bu bir şemadır
  }

  /** Slaytın kullanılabilir olup olmadığını söyler (renk ya da güvenli görsel adresi). */
  function isValidSlide(slide) {
    if (slide.type === 'color') return /^#[0-9a-f]{6}$/i.test(slide.color || DEFAULT_COLOR);
    return isSafeUrl(slide.url);
  }

  /** Tek slaytın HTML'ini üretir. */
  function slideHtml(slide, index) {
    const title = String(slide.title || '').trim();
    const hidden = index ? ' hidden' : '';
    const style = slide.type === 'color' ? ` style="background:${slide.color || DEFAULT_COLOR}"` : '';
    const image = slide.type === 'color' ? ''
      : `<img src="${escapeHtml(slide.url.trim())}" alt="${escapeHtml(title)}">`;
    const caption = title ? `<div class="mk-caption">${escapeHtml(title)}</div>` : '';
    return `  <div class="mk-slide"${style}${hidden}>${image}${caption}</div>`;
  }

  /** Yapıştırılan karuseli çalıştıran betiği üretir. */
  function scriptText(seconds) {
    return `(function () {
  var root = document.currentScript.previousElementSibling;
  var slides = root.querySelectorAll('.mk-slide');
  var dots = root.querySelectorAll('.mk-dot');
  var current = 0, timer = null;
  function show(i) {
    current = (i + slides.length) % slides.length;
    slides.forEach(function (s, n) { s.hidden = n !== current; });
    dots.forEach(function (d, n) { d.setAttribute('aria-current', n === current); });
  }
  function restart() {
    clearInterval(timer);
    if (${seconds}) timer = setInterval(function () { show(current + 1); }, ${seconds * 1000});
  }
  function bind(el, target) {
    el.addEventListener('click', function () { show(target()); restart(); });
  }
  root.querySelectorAll('.mk-prev').forEach(function (b) { bind(b, function () { return current - 1; }); });
  root.querySelectorAll('.mk-next').forEach(function (b) { bind(b, function () { return current + 1; }); });
  dots.forEach(function (d, n) { bind(d, function () { return n; }); });
  restart();
})();`;
  }

  /**
   * Slaytlar ve ayarlardan yapıştırılabilir HTML/CSS/JS bloğu üretir.
   * Geçersiz slaytlar atlanır; geçerli slayt yoksa boş dize döner.
   */
  function buildCarousel(slides, options = {}) {
    const { autoplay = false, seconds = 5, arrows = true, dots = true } = options;
    const valid = (slides || []).filter(isValidSlide).slice(0, MAX_SLIDES);
    if (!valid.length) return '';

    const many = valid.length > 1;
    const delay = autoplay && many ? Math.min(60, Math.max(1, Math.round(Number(seconds)) || 5)) : 0;
    const parts = valid.map(slideHtml);
    if (arrows && many) {
      parts.push('  <button type="button" class="mk-arrow mk-prev" aria-label="Önceki slayt">&#10094;</button>');
      parts.push('  <button type="button" class="mk-arrow mk-next" aria-label="Sonraki slayt">&#10095;</button>');
    }
    if (dots && many) {
      const buttons = valid.map((_, i) =>
        `<button type="button" class="mk-dot" aria-label="Slayt ${i + 1}" aria-current="${i === 0}"></button>`);
      parts.push(`  <div class="mk-dots">${buttons.join('')}</div>`);
    }

    return `<style>\n${CSS}\n</style>\n<div class="mk-carousel">\n${parts.join('\n')}\n</div>\n`
      + `<script>\n${scriptText(delay)}\n</script>\n`;
  }

  const api = { MAX_SLIDES, escapeHtml, isSafeUrl, isValidSlide, buildCarousel };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Karusel = api;
})(this);
