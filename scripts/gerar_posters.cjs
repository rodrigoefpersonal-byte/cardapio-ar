// Gera a foto de capa (img/<id>.webp) de cada prato 3D, renderizando o próprio modelo.
// Uso: com o site rodando em http://localhost:8080  ->  node scripts/gerar_posters.cjs
//      só um prato:  PRATO=<id> node scripts/gerar_posters.cjs
// Requer Playwright (npm i -D playwright && npx playwright install chromium).
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const RAIZ = path.resolve(__dirname, '..');
const BASE = process.env.SITE || 'http://localhost:8080';

(async () => {
  const dados = JSON.parse(fs.readFileSync(path.join(RAIZ, 'data/cardapio.json'), 'utf8'));
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const page = await browser.newPage({ viewport: { width: 640, height: 640 } });
  await page.goto(`${BASE}/admin.html`);

  const so = process.env.PRATO;
  for (const prato of dados.pratos.filter((p) => p.modelo && (!so || p.id === so))) {
    const dataUrl = await page.evaluate(async ({ src, orbita }) => {
      await customElements.whenDefined('model-viewer');
      customElements.get('model-viewer').minimumRenderScale = 1; // capa sempre em resolução cheia
      document.body.innerHTML = '';
      document.body.style.background = 'transparent';
      const mv = document.createElement('model-viewer');
      Object.assign(mv.style, { width: '640px', height: '640px', position: 'fixed', inset: '0' });
      mv.setAttribute('environment-image', 'neutral');
      mv.setAttribute('shadow-intensity', '1');
      mv.setAttribute('exposure', '1.05');
      mv.setAttribute('camera-orbit', orbita);
      mv.setAttribute('interaction-prompt', 'none');
      document.body.append(mv);
      await new Promise((ok, falha) => {
        mv.addEventListener('load', ok, { once: true });
        mv.addEventListener('error', falha, { once: true });
        mv.src = src;
      });
      await new Promise((r) => setTimeout(r, 800));
      const blob = await mv.toBlob({ mimeType: 'image/webp', qualityArgument: 0.86 });
      return await new Promise((r) => { const f = new FileReader(); f.onload = () => r(f.result); f.readAsDataURL(blob); });
    }, { src: `${BASE}/${prato.modelo}`, orbita: prato.capaCamera || '20deg 58deg auto' });

    const destino = path.join(RAIZ, prato.imagem || `img/${prato.id}.webp`);
    fs.mkdirSync(path.dirname(destino), { recursive: true });
    fs.writeFileSync(destino, Buffer.from(dataUrl.split(',')[1], 'base64'));
    console.log('capa gerada:', path.relative(RAIZ, destino));
  }
  await browser.close();
})();
