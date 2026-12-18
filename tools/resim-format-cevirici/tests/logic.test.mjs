import test from 'node:test';
import assert from 'node:assert/strict';
import { detectSupport, chooseOutputType, fitSize, convertImage, MAX_INPUT_DIM } from '../app/logic.js';

/** Sahte canvas ortamı; `encoders` kodlanabilen MIME türleri. */
function fakeEnv(encoders, log = { calls: [] }) {
  return {
    log,
    createCanvas(w, h) {
      return {
        width: w, height: h,
        getContext: () => ({ drawImage() {} }),
        toDataURL(type = 'image/png', q) {
          log.calls.push(['dataURL', type, q]);
          const t = encoders.includes(type) ? type : 'image/png';
          return `data:${t};base64,AAAA`;
        },
        toBlob(cb, type = 'image/png', q) {
          log.calls.push(['blob', type, q]);
          const t = encoders.includes(type) ? type : 'image/png';
          cb(new Blob(['x'], { type: t }));
        },
      };
    },
  };
}
const ALL = ['image/png', 'image/jpeg', 'image/webp'];
const NO_WEBP = ['image/png', 'image/jpeg'];
const src = (width, height) => ({ width, height, drawToCanvas() {} });

test('detectSupport: Safari benzeri ortamda webpEncode false', () => {
  const s = detectSupport(fakeEnv(NO_WEBP));
  assert.equal(s.webpEncode, false);
  assert.equal(s.png, true);
  assert.equal(s.jpeg, true);
  assert.equal(detectSupport(fakeEnv(ALL)).webpEncode, true);
});

test('WebP kodlama yoksa istek PNG ve image/png sonucu verir', async () => {
  assert.equal(chooseOutputType('webp', { webpEncode: false }), 'image/png');
  const r = await convertImage(src(10, 10), { format: 'webp', quality: 0.8 }, fakeEnv(NO_WEBP));
  assert.equal(r.type, 'image/png');
  assert.equal(r.blob.type, 'image/png');
});

test('tarayıcı sessizce başka tür üretirse PNG’ye düşer', async () => {
  const env = fakeEnv(ALL);
  const orig = env.createCanvas;
  env.createCanvas = (w, h) => {
    const c = orig(w, h);
    const tb = c.toBlob;
    c.toBlob = (cb, t, q) => tb((b) => cb(t === 'image/webp' ? new Blob(['x'], { type: 'image/png' }) : b), t, q);
    return c;
  };
  const r = await convertImage(src(10, 10), { format: 'webp' }, env);
  assert.equal(r.type, 'image/png');
});

test('kalite 0..1 aralığına sınırlanır', async () => {
  const env = fakeEnv(ALL);
  await convertImage(src(5, 5), { format: 'jpeg', quality: 5 }, env);
  await convertImage(src(5, 5), { format: 'jpeg', quality: -3 }, env);
  const qs = env.log.calls.filter((c) => c[0] === 'blob' && c[1] === 'image/jpeg').map((c) => c[2]);
  assert.deepEqual(qs, [1, 0]);
});

test('PNG’de kalite uygulanmaz ve tür değişmez', async () => {
  const env = fakeEnv(ALL);
  const a = await convertImage(src(5, 5), { format: 'png', quality: 0.1 }, env);
  const b = await convertImage(src(5, 5), { format: 'png', quality: 1 }, env);
  assert.equal(a.type, 'image/png');
  assert.equal(b.type, 'image/png');
  const pngBlobs = env.log.calls.filter((c) => c[0] === 'blob' && c[1] === 'image/png');
  assert.ok(pngBlobs.every((c) => c[2] === undefined));
});

test('fitSize en-boy oranını korur, sınırı aşmaz, büyütmez', () => {
  assert.deepEqual(fitSize(2000, 1000, 1000), { width: 1000, height: 500 });
  assert.deepEqual(fitSize(3000, 1500, 1000, 400), { width: 800, height: 400 });
  assert.deepEqual(fitSize(100, 100, 1000, 1000), { width: 100, height: 100 });
  assert.deepEqual(fitSize(100, 50), { width: 100, height: 50 });
  const r = fitSize(1234, 777, 300, 300);
  assert.ok(r.width <= 300 && r.height <= 300);
});

test('convertImage sonucu boyut sınırına uyar', async () => {
  const r = await convertImage(src(4000, 2000), { format: 'jpeg', maxWidth: 500, maxHeight: 200 }, fakeEnv(ALL));
  assert.ok(r.width <= 500 && r.height <= 200);
  assert.equal(r.width / r.height, 2);
});

test('giriş boyut sınırı çok büyük görselleri küçültür', async () => {
  const r = await convertImage(src(MAX_INPUT_DIM * 4, MAX_INPUT_DIM * 2), { format: 'png' }, fakeEnv(ALL));
  assert.ok(r.width <= MAX_INPUT_DIM && r.height <= MAX_INPUT_DIM);
});

test('dönüştürme Blob, MIME ve data URL üretir; ağ isteği yapılmaz', async () => {
  const realFetch = globalThis.fetch;
  let fetched = false;
  globalThis.fetch = () => { fetched = true; throw new Error('ağ yasak'); };
  try {
    const r = await convertImage(src(20, 10), { format: 'webp', quality: 0.7 }, fakeEnv(ALL));
    assert.ok(r.blob instanceof Blob);
    assert.equal(r.type, 'image/webp');
    assert.equal(r.blob.type, 'image/webp');
    assert.ok(r.dataUrl.startsWith('data:image/webp'));
    assert.deepEqual([r.width, r.height], [20, 10]);
    assert.equal(fetched, false);
  } finally {
    globalThis.fetch = realFetch;
  }
});
