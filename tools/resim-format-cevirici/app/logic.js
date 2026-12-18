// Saf ES modülü: destek algılama, boyut sınırlama ve Canvas ile dönüştürme.
// Tarayıcı bağımlılığı `env` ile enjekte edilir; testlerde sahte env kullanılır.
// Ağ isteği yapılmaz.

export const MAX_INPUT_DIM = 4096; // bellek taşmasına karşı en uzun kenar sınırı
const TYPES = { webp: 'image/webp', png: 'image/png', jpeg: 'image/jpeg' };

/** Tarayıcıdaki gerçek Canvas ortamı. */
export function browserEnv() {
  return {
    createCanvas(w, h) {
      const c = document.createElement('canvas');
      c.width = w; c.height = h;
      return c;
    },
    hasImageBitmap: typeof createImageBitmap === 'function',
  };
}

function encodes(canvas, type) {
  try { return canvas.toDataURL(type).startsWith('data:' + type); } catch { return false; }
}

/** Format kodlama/çözme desteğini algılar (Safari WebP'de PNG döndürür; önek kontrolü bunu yakalar). */
export function detectSupport(env = browserEnv()) {
  const c = env.createCanvas(1, 1);
  const webpEncode = encodes(c, 'image/webp');
  return {
    webpEncode,
    webpDecode: webpEncode || env.hasImageBitmap === true,
    png: encodes(c, 'image/png'),
    jpeg: encodes(c, 'image/jpeg'),
  };
}

/** İstenen formatı MIME türüne çevirir; WebP kodlanamıyorsa PNG'ye düşer. */
export function chooseOutputType(requested, support) {
  const mime = TYPES[requested] || 'image/png';
  if (mime === 'image/webp' && !support.webpEncode) return 'image/png';
  if (mime === 'image/jpeg' && support.jpeg === false) return 'image/png';
  return mime;
}

/** En-boy oranını koruyarak sınırlara sığdırır; büyütme yapmaz. */
export function fitSize(width, height, maxWidth, maxHeight) {
  let scale = 1;
  if (maxWidth > 0) scale = Math.min(scale, maxWidth / width);
  if (maxHeight > 0) scale = Math.min(scale, maxHeight / height);
  if (scale >= 1) return { width, height };
  return {
    width: Math.max(1, Math.floor(width * scale)),
    height: Math.max(1, Math.floor(height * scale)),
  };
}

/** Kaliteyi 0..1 aralığına sınırlar. */
export function clampQuality(q) {
  const n = Number(q);
  if (!Number.isFinite(n)) return 0.92;
  return Math.min(1, Math.max(0, n));
}

/** File nesnesini görsele çözer (yalnızca tarayıcı). */
export function loadImage(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('Görsel çözülemedi')); };
    img.src = url;
  });
}

function sourceSize(source) {
  return {
    width: source.naturalWidth || source.videoWidth || source.width || 0,
    height: source.naturalHeight || source.videoHeight || source.height || 0,
  };
}

/** Kaynağı hedef boyutta bir canvas'a çizer. Giriş boyut sınırı ve maxWidth/maxHeight uygulanır. */
export function prepareImage(source, options = {}, env = browserEnv()) {
  const { width: sw, height: sh } = sourceSize(source);
  if (!sw || !sh) throw new Error('Geçersiz görsel boyutu');
  const capped = fitSize(sw, sh, MAX_INPUT_DIM, MAX_INPUT_DIM);
  const { width, height } = fitSize(capped.width, capped.height, options.maxWidth, options.maxHeight);
  const canvas = env.createCanvas(width, height);
  const ctx = canvas.getContext('2d');
  if (typeof source.drawToCanvas === 'function') source.drawToCanvas(ctx, width, height);
  else ctx.drawImage(source, 0, 0, width, height);
  return { canvas, width, height };
}

function toBlob(canvas, type, quality) {
  return new Promise((resolve) => canvas.toBlob(resolve, type, quality));
}

/** Dönüştürür: { blob, type, width, height, dataUrl }. Kodlanamazsa PNG'ye düşer. */
export async function convertImage(source, options = {}, env = browserEnv()) {
  const support = detectSupport(env);
  let type = chooseOutputType(options.format, support);
  const quality = clampQuality(options.quality);
  const { canvas, width, height } = prepareImage(source, options, env);
  const encode = (t) => toBlob(canvas, t, t === 'image/png' ? undefined : quality);
  let blob = await encode(type);
  if (!blob || (blob.type && blob.type !== type)) { // tarayıcı sessizce başka tür üretti
    type = 'image/png';
    blob = await encode(type);
  }
  if (!blob) throw new Error('Kodlama başarısız');
  const dataUrl = canvas.toDataURL(type, type === 'image/png' ? undefined : quality);
  return { blob, type, width, height, dataUrl };
}
