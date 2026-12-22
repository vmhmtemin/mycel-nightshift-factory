/* Arayüz: formu okur, generator.js ile kodu üretir, kodu ve önizlemeyi günceller. */
(function () {
  'use strict';

  const byId = (id) => document.getElementById(id);
  const list = byId('slides');
  const code = byId('code');

  /** Formdaki slaytları sırasıyla nesneye çevirir. */
  function readSlides() {
    return [...list.children].map((item) => ({
      type: item.querySelector('.slide-type').value,
      url: item.querySelector('.slide-url').value,
      color: item.querySelector('.slide-color').value,
      title: item.querySelector('.slide-title').value,
    }));
  }

  /** Numaraları, alan görünürlüğünü, kodu ve önizlemeyi yeniler. */
  function update() {
    [...list.children].forEach((item, i) => {
      const isColor = item.querySelector('.slide-type').value === 'color';
      item.querySelector('legend').textContent = 'Slayt ' + (i + 1);
      item.querySelector('.url-field').hidden = isColor;
      item.querySelector('.color-field').hidden = !isColor;
      item.querySelector('.up').disabled = i === 0;
      item.querySelector('.down').disabled = i === list.children.length - 1;
    });
    byId('add-slide').disabled = list.children.length >= Karusel.MAX_SLIDES;

    const slides = readSlides();
    const output = Karusel.buildCarousel(slides, {
      autoplay: byId('autoplay').checked,
      seconds: byId('seconds').value,
      arrows: byId('arrows').checked,
      dots: byId('dots').checked,
    });
    const skipped = slides
      .map((s, i) => (Karusel.isValidSlide(s) ? 0 : i + 1))
      .filter(Boolean);

    code.value = output;
    byId('preview').srcdoc = output;
    byId('copy').disabled = !output;
    byId('copy-message').textContent = '';
    byId('status').textContent = skipped.length
      ? 'Koda eklenmeyen slayt: ' + skipped.join(', ') + ' (http/https ya da göreli yol girin).'
      : (output ? '' : 'Kod üretmek için slayt ekleyin.');
  }

  /** Listeye boş bir slayt ekler. */
  function addSlide() {
    if (list.children.length >= Karusel.MAX_SLIDES) return;
    list.appendChild(byId('slide-template').content.firstElementChild.cloneNode(true));
    update();
  }

  byId('add-slide').addEventListener('click', addSlide);

  list.addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (!button) return;
    const item = button.closest('.slide-item');
    if (button.classList.contains('delete')) item.remove();
    if (button.classList.contains('up') && item.previousElementSibling) item.previousElementSibling.before(item);
    if (button.classList.contains('down') && item.nextElementSibling) item.nextElementSibling.after(item);
    update();
  });

  // Olay devri: sonradan eklenen slaytların alanları da dinlenir.
  list.addEventListener('input', update);
  byId('settings').addEventListener('input', update);

  byId('copy').addEventListener('click', async () => {
    let copied = true;
    try {
      await navigator.clipboard.writeText(code.value);
    } catch {
      code.select();
      copied = document.execCommand('copy');
    }
    byId('copy-message').textContent = copied ? 'Kopyalandı!' : 'Kopyalanamadı; kodu elle seçip kopyalayın.';
  });

  addSlide();
})();
