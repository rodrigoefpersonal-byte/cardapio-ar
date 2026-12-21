// Cardápio digital com pratos 3D em realidade aumentada (tamanho real).
// URL: index.html?r=<restaurante>&mesa=<n>#prato=<id>
//   r     -> arquivo data/<r>.json (padrão: cardapio)
//   mesa  -> número da mesa (vem do QR Code)
//   prato -> abre um prato direto (QR de um prato específico)

const params = new URLSearchParams(location.search);
const slug = (params.get('r') || 'cardapio').replace(/[^a-z0-9-]/gi, '') || 'cardapio';
const mesa = (params.get('mesa') || '').replace(/[^\w-]/g, '').slice(0, 10);

const $ = (sel) => document.querySelector(sel);
let dados = null;
let pratoAberto = null;
let modelViewerPronto = null;

// O decodificador Draco (modelos comprimidos) fica no próprio site, sem depender de CDN externa.
// Precisa ser definido antes de o model-viewer carregar.
self.ModelViewerElement = { ...self.ModelViewerElement, dracoDecoderLocation: new URL('../vendor/draco/', import.meta.url).href };

function carregarModelViewer() {
  // O componente 3D (~1 MB) só é baixado quando o cliente abre o primeiro prato.
  modelViewerPronto ??= import('../vendor/model-viewer.min.js');
  return modelViewerPronto;
}

function registrarEvento(nome, detalhes = {}) {
  // Ponto único para métricas. Troque por Google Analytics, Plausible, Supabase etc.
  const evento = { nome, restaurante: slug, mesa: mesa || null, ...detalhes, em: new Date().toISOString() };
  (window.dataLayer ??= []).push(evento);
  console.debug('[evento]', evento);
}

function formatarPreco(valor) {
  if (valor == null) return ''; // prato ainda sem preço cadastrado
  return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: dados.restaurante.moeda || 'BRL' }).format(valor);
}

function el(tag, attrs = {}, ...filhos) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === 'class') n.className = v;
    else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? '' : v);
  }
  for (const f of filhos.flat()) if (f != null) n.append(f);
  return n;
}

function iniciais(nome) {
  return nome.split(/\s+/).filter((p) => p.length > 2).slice(0, 2).map((p) => p[0]).join('').toUpperCase();
}

function cartaoPrato(prato) {
  const midia = prato.imagem
    ? el('img', { src: prato.imagem, alt: '', loading: 'lazy', width: 160, height: 160 })
    : el('span', { class: 'sem-foto', 'aria-hidden': 'true' }, iniciais(prato.nome));

  return el('li', {},
    el('button', { class: 'prato', type: 'button', onclick: () => abrirPrato(prato.id) },
      el('div', { class: 'prato-midia' }, midia,
        prato.modelo ? el('span', { class: 'selo-3d' }, '3D') : null),
      el('div', { class: 'prato-texto' },
        el('h3', {}, prato.nome),
        el('p', { class: 'desc' }, prato.descricao),
        el('div', { class: 'prato-rodape' },
          el('span', { class: 'preco' }, formatarPreco(prato.preco)),
          ...(prato.tags || []).map((t) => el('span', { class: 'tag' }, t)),
          prato.modelo ? el('span', { class: 'ver-mesa' }, 'Ver na mesa →') : null)))
  );
}

function renderizar() {
  const { restaurante, categorias, pratos } = dados;
  document.title = `${restaurante.nome} · Cardápio`;
  $('#nome-restaurante').textContent = restaurante.nome;
  $('#slogan').textContent = restaurante.slogan || '';
  if (mesa) {
    $('#mesa').textContent = `Mesa ${mesa}`;
    $('#mesa').hidden = false;
  }

  const nav = $('#categorias');
  const main = $('#cardapio');
  nav.replaceChildren();
  main.replaceChildren();

  for (const cat of categorias) {
    const itens = pratos.filter((p) => p.categoria === cat.id);
    if (!itens.length) continue;
    nav.append(el('a', { href: `#cat-${cat.id}`, class: 'chip' }, cat.nome));
    main.append(el('section', { id: `cat-${cat.id}`, class: 'categoria' },
      el('h2', {}, cat.nome),
      el('ul', { class: 'lista' }, itens.map(cartaoPrato))));
  }
}

async function abrirPrato(id) {
  const prato = dados.pratos.find((p) => p.id === id);
  if (!prato) return;
  pratoAberto = prato;
  history.replaceState(null, '', `${location.pathname}${location.search}#prato=${encodeURIComponent(id)}`);
  registrarEvento('abriu_prato', { prato: id });

  $('#detalhe-nome').textContent = prato.nome;
  $('#detalhe-preco').textContent = formatarPreco(prato.preco);
  $('#detalhe-desc').textContent = prato.descricao;
  $('#detalhe-tamanho').hidden = true;

  const visor = $('#visor');
  const acao = $('#detalhe-acao');
  visor.replaceChildren();
  acao.replaceChildren();

  const dialogo = $('#detalhe');
  if (!dialogo.open) dialogo.showModal();

  if (!prato.modelo) {
    visor.classList.add('sem-modelo');
    visor.append(prato.imagem
      ? el('img', { src: prato.imagem, alt: prato.nome })
      : el('span', { class: 'sem-foto grande', 'aria-hidden': 'true' }, iniciais(prato.nome)));
    acao.append(el('p', { class: 'aviso' }, 'Este prato ainda não tem versão 3D.'));
    return;
  }

  visor.classList.remove('sem-modelo');
  await carregarModelViewer();
  if (pratoAberto !== prato) return; // o cliente trocou de prato enquanto carregava

  const mv = $('#tpl-visor').content.firstElementChild.cloneNode(true);
  mv.setAttribute('alt', `Modelo 3D de ${prato.nome}`);
  if (prato.imagem) mv.setAttribute('poster', prato.imagem);
  if (prato.modeloIos) mv.setAttribute('ios-src', prato.modeloIos);
  if (prato.camera) mv.setAttribute('camera-orbit', prato.camera); // ângulo inicial próprio do prato
  // Sem modeloIos, o model-viewer gera o USDZ do iPhone automaticamente a partir do GLB.
  mv.setAttribute('src', prato.modelo);
  visor.append(mv);

  mv.addEventListener('progress', (e) => {
    if (e.detail.totalProgress >= 1) mv.querySelector('.progresso')?.classList.add('oculto');
  });

  mv.addEventListener('load', () => {
    const d = mv.getDimensions(); // em metros, porque o modelo está em escala real
    const cm = (m) => Math.round(m * 100);
    const t = $('#detalhe-tamanho');
    t.textContent = `Tamanho real: ${cm(d.x)} × ${cm(d.z)} cm · ${cm(d.y)} cm de altura`;
    t.hidden = false;
    mostrarAcaoAR(mv, prato, acao);
  }, { once: true });

  mv.addEventListener('ar-status', (e) => {
    if (e.detail.status === 'session-started') registrarEvento('abriu_ar', { prato: prato.id, modo: 'webxr' });
    if (e.detail.status === 'failed') {
      acao.replaceChildren(el('p', { class: 'aviso' },
        'Não foi possível abrir a câmera. Verifique a permissão de câmera do navegador e tente de novo.'));
    }
  });
  // Quick Look (iPhone) e Scene Viewer (Android) abrem fora da página; o clique já conta como uso.
  mv.querySelector('[slot="ar-button"]').addEventListener('click', () =>
    registrarEvento('clicou_ar', { prato: prato.id }));
}

function mostrarAcaoAR(mv, prato, acao) {
  if (mv.canActivateAR) {
    acao.replaceChildren(el('p', { class: 'dica' },
      'Toque em “Ver na minha mesa”, aponte a câmera para a mesa e mova o celular devagar até o prato aparecer.'));
    return;
  }
  // Computador ou celular sem AR: oferece o QR Code para abrir este prato no celular.
  const link = location.href;
  const bloco = el('div', { class: 'abrir-no-celular' },
    el('p', {}, 'Gire o prato com o mouse ou o dedo. Para vê-lo na sua mesa em tamanho real, abra no celular:'));
  if (window.qrcode) {
    const qr = window.qrcode(0, 'M');
    qr.addData(link);
    qr.make();
    const caixa = el('div', { class: 'qr-mini', role: 'img', 'aria-label': 'QR Code para abrir este prato no celular' });
    caixa.innerHTML = qr.createSvgTag({ cellSize: 4, margin: 2, scalable: true });
    bloco.append(caixa);
  }
  acao.replaceChildren(bloco);
}

function fecharPrato() {
  pratoAberto = null;
  const dialogo = $('#detalhe');
  if (dialogo.open) dialogo.close();
  $('#visor').replaceChildren(); // libera a memória do modelo 3D
  history.replaceState(null, '', `${location.pathname}${location.search}`);
}

function abrirPeloLink() {
  const m = location.hash.match(/^#prato=([\w-]+)/);
  if (m) abrirPrato(decodeURIComponent(m[1]));
}

async function iniciar() {
  try {
    const resp = await fetch(`data/${slug}.json`, { cache: 'no-cache' });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    dados = await resp.json();
  } catch (erro) {
    $('#cardapio').replaceChildren(el('p', { class: 'aviso' },
      'Não foi possível carregar o cardápio. Confira sua conexão e tente de novo.'));
    console.error(erro);
    return;
  }
  renderizar();
  registrarEvento('abriu_cardapio');

  const dialogo = $('#detalhe');
  dialogo.querySelector('.fechar').addEventListener('click', fecharPrato);
  dialogo.addEventListener('cancel', (e) => { e.preventDefault(); fecharPrato(); });
  dialogo.addEventListener('click', (e) => { if (e.target === dialogo) fecharPrato(); });
  window.addEventListener('hashchange', abrirPeloLink);
  abrirPeloLink();

  // Adianta o download do componente 3D quando o navegador estiver ocioso.
  if (dados.pratos.some((p) => p.modelo)) {
    (window.requestIdleCallback || ((f) => setTimeout(f, 1500)))(() => carregarModelViewer());
  }
}

iniciar();
