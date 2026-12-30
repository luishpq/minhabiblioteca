'use strict';
const $ = s => document.querySelector(s);
const NS = 'http://www.w3.org/2000/svg';
const D = {titulos: [], estante: [], pastas: [], estado: {}, versao: -1, lendo: true, capasNovas: 0, capasFaltam: 0};
let porChave = new Map(), porArquivo = new Map(), carregou = false;
const lembrar = (k, v) => localStorage.setItem('bib.' + k, v), lembrado = (k, p) => localStorage.getItem('bib.' + k) ?? p;
const V = {ordem: lembrado('ordem', 't'), formato: '', situacao: '', fechados: new Set(), vista: '', limite: 0};
const PASSO = 120;

/* ---------- utilidades ---------- */
function h(tag, a = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(a)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'style') e.style.cssText = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...filhos.flat().filter(f => f != null && f !== false));
  return e;
}
function ic(nome, classe = '') {
  const s = document.createElementNS(NS, 'svg'), u = document.createElementNS(NS, 'use');
  s.setAttribute('class', 'ic ' + classe); s.setAttribute('aria-hidden', 'true');
  u.setAttribute('href', '#i-' + nome); s.append(u);
  return s;
}
/* botão só com ícone: o nome aparece na dica e para leitores de tela */
const bi = (icone, nome, clique, a = {}) => h('button', {type: 'button', class: 'bi', 'aria-label': nome, 'data-dica': nome, onclick: clique, ...a}, ic(icone, icone === 'fav' ? 'cheio' : ''));
const norm = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const tamanho = n => n < 1e6 ? Math.max(1, Math.round(n / 1e3)) + '\u00a0KB' : (n / 1e6).toLocaleString('pt-BR', {maximumFractionDigits: n < 1e7 ? 1 : 0}) + '\u00a0MB';
const est = t => D.estado[t.k] || {};
let tAviso;
function avisar(texto) { $('#aviso').textContent = texto; clearTimeout(tAviso); tAviso = setTimeout(() => $('#aviso').textContent = '', 5000); }
async function api(caminho, corpo) {
  let r;
  try {
    r = await fetch(caminho, corpo && {method: 'POST', headers: {'X-Biblioteca': '1'}, body: JSON.stringify(corpo), keepalive: true});
  } catch { throw new Error('O programa foi encerrado. Abra a Minha Biblioteca de novo.'); }
  const d = await r.json();
  if (!r.ok) throw new Error(d.erro);
  return d;
}
const tentar = f => f().catch(e => avisar(e.message));

/* ---------- dica dos ícones ---------- */
const dica = h('div', {id: 'dica', popover: 'manual', 'aria-hidden': 'true'});
document.body.append(dica);
history.scrollRestoration = 'manual';
let tDica;
function mostrarDica(e) {
  const b = e.target.closest?.('[data-dica]');
  clearTimeout(tDica);
  if (dica.matches(':popover-open')) dica.hidePopover();
  if (!b || b.getAttribute('aria-expanded') === 'true') return;
  tDica = setTimeout(() => {
    if (!b.isConnected) return;
    dica.textContent = b.dataset.dica; dica.showPopover();
    const r = b.getBoundingClientRect(), d = dica.getBoundingClientRect();
    const lado = b.closest('#trilho') && innerWidth > 700;
    let x = lado ? r.right + 8 : r.left + r.width / 2 - d.width / 2, y = lado ? r.top + r.height / 2 - d.height / 2 : r.bottom + 6;
    if (y + d.height > innerHeight - 4) y = r.top - d.height - 6;
    dica.style.left = Math.min(Math.max(6, x), innerWidth - d.width - 6) + 'px'; dica.style.top = y + 'px';
  }, 350);
}
document.addEventListener('mouseover', mostrarDica);
document.addEventListener('focusin', e => e.target.matches?.(':focus-visible') && mostrarDica(e));
document.addEventListener('pointerdown', () => { clearTimeout(tDica); if (dica.matches(':popover-open')) dica.hidePopover(); });

/* ---------- menus ---------- */
let aberto = null;
function menu(botao, conteudo, classe = '') {
  if (aberto?.botao === botao) return aberto.m.hidePopover();
  aberto?.m.hidePopover();
  const painel = classe.includes('painel') || classe.includes('ajuste');
  const m = h('div', {class: 'menu ' + classe, popover: 'auto', role: painel ? 'dialog' : 'menu', 'aria-label': botao.getAttribute('aria-label')}, conteudo);
  document.body.append(m);
  const eu = aberto = {m, botao};
  botao.setAttribute('aria-expanded', 'true');
  m.showPopover({source: botao});
  const r = botao.getBoundingClientRect(), d = m.getBoundingClientRect();
  const lado = botao.closest('#trilho') && innerWidth > 700;
  let x = lado ? r.right + 10 : r.right - d.width, y = lado ? r.top : r.bottom + 6;
  if (x < 12) x = Math.max(12, r.left);
  if (y + d.height > innerHeight - 12) y = lado ? innerHeight - d.height - 12 : Math.max(12, r.top - d.height - 6);
  m.style.left = Math.max(12, Math.min(x, innerWidth - d.width - 12)) + 'px'; m.style.top = Math.max(12, y) + 'px';
  (m.querySelector('[aria-checked=true]') || m.querySelector('button,input'))?.focus({preventScroll: true, focusVisible: false});
  m.addEventListener('toggle', e => {
    if (e.newState !== 'closed') return;
    if (aberto === eu) aberto = null;
    botao.removeAttribute('aria-expanded'); m.remove();
  });
  if (!painel) m.addEventListener('keydown', e => {
    const passo = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (!passo && e.key !== 'Home' && e.key !== 'End') return;
    e.preventDefault();
    const b = [...m.querySelectorAll('button')], n = b.indexOf(document.activeElement);
    b[e.key === 'Home' ? 0 : e.key === 'End' ? b.length - 1 : (n + passo + b.length) % b.length].focus();
  });
}
function fecharMenu() {      // solta o botão já, porque o evento de fechar chega depois
  const a = aberto; aberto = null;
  a?.botao.removeAttribute('aria-expanded'); a?.m.hidePopover();
}
function op(icone, texto, acao, {lado, marcado} = {}) {
  return h('button', {type: 'button', class: 'op', role: marcado == null ? 'menuitem' : 'menuitemradio', 'aria-checked': marcado == null ? null : String(marcado),
    onclick: () => { fecharMenu(); acao(); }}, ic(icone), h('span', {}, texto), lado && h('small', {}, lado));
}

/* ---------- categorias ---------- */
const ICONES = [[/audio|ingles|english|idioma|lingua/, 'conversa'], [/quadrinho|manga|\bhq/, 'quadrinho'], [/revista|jorna|periodic/, 'jornal'], [/program|comput|tecnolog|informat|software|\bdados/, 'codigo'],
  [/financ|invest|dinheiro|contab/, 'moeda'], [/econom|estatist|matemat/, 'grafico'], [/negocio|business|consult|admin|gestao|empreend|market|carreira/, 'maleta'], [/filosof|humanas|dominio publico|histor|politic|direito|sociolog|geograf/, 'colunas'],
  [/autoajuda|auto desenv|desenvolv|produtiv|psicolog/, 'ideia'], [/biograf|memoria/, 'pessoa'], [/saude|medic|nutri|esport/, 'saude'], [/arte|design|musica|fotograf|cinema/, 'paleta'],
  [/artigo|academ|didat|estud|concurso|curso|cfa|gmat|certific/, 'capelo'], [/planilha|tabela|excel/, 'tabela'], [/romance|escrita|storytel|ficc|liter|poesia|conto|fantasia/, 'pena']];
const iconeDe = c => (ICONES.find(([r]) => r.test(norm(c))) || [0, 'livro'])[1];
const categorias = () => {
  const m = new Map();
  for (const t of D.titulos) m.set(t.c, (m.get(t.c) || 0) + 1);
  return [...m].sort((a, b) => a[0].localeCompare(b[0], 'pt-BR'));
};

/* ---------- filtros ---------- */
const ORDENS = {t: ['letra', 'Título'], a: ['pessoa', 'Autor'], m: ['atualizar', 'Mais recentes']};
const SITUACOES = {lendo: ['livro', 'Lendo'], novo: ['certo', 'Não lidos'], lido: ['lido', 'Lidos'], papel: ['estante', 'Em papel']};
const comparar = {
  t: (a, b) => a.t.localeCompare(b.t, 'pt-BR', {numeric: true}),
  a: (a, b) => !a.a - !b.a || a.a.localeCompare(b.a, 'pt-BR') || comparar.t(a, b),
  m: (a, b) => b.m - a.m || comparar.t(a, b)};
const lendo = t => est(t).prog > 0 && !est(t).lido;
function filtrar(l) {
  const termos = norm($('#q').value).split(/\s+/).filter(Boolean);
  return l.filter(t => (!V.formato || t.f.some(f => f.e === V.formato))
    && (!V.situacao || (V.situacao === 'papel' ? t.p : V.situacao === 'lido' ? est(t).lido : V.situacao === 'lendo' ? lendo(t) : !est(t).lido))
    && termos.every(p => t.n.includes(p))).sort(comparar[V.ordem]);
}

/* ---------- livro ---------- */
const PREFERE = ['EPUB', 'CBZ', 'CBR', 'MOBI', 'PDF', 'AZW3', 'AZW'];
const arquivoDe = t => t.f.find(f => f.i === est(t).i) || [...t.f].sort((a, b) => PREFERE.indexOf(a.e) - PREFERE.indexOf(b.e))[0];
const idDe = t => arquivoDe(t)?.i || t.k;      // livro que só existe em papel não tem arquivo
const ler = (t, f = arquivoDe(t)) => { if (!f) return; voltarPara = true; guardarLugar(); location.hash = '#/ler/' + f.i; };
async function marcar(t, d) {
  await api('/api/estado', {k: t.k, ...d});
  const e = {...est(t), ...d};
  if (d.zerar) for (const n of ['prog', 'pos', 'i', 'em', 'zerar']) delete e[n];
  if ('prog' in d) e.em = Date.now() / 1000;
  D.estado[t.k] = e;
}
const mudar = (t, d) => tentar(async () => { await marcar(t, d); desenhar(); });
const favoritar = t => mudar(t, {fav: !est(t).fav});
function menuLivro(t, botao) {
  const e = est(t), f = arquivoDe(t), so = t.f.length === 1;
  menu(botao, [
    ...t.f.map(x => op('livro', so ? 'Ler' : 'Ler em ' + x.e, () => ler(t, x), {lado: (so ? x.e + ' · ' : '') + tamanho(x.n)})),
    f && h('hr'),
    op('lido', e.lido ? 'Marcar como não lido' : 'Marcar como lido', () => mudar(t, {lido: !e.lido})),
    e.prog > 0 && op('zerar', f.e === 'PDF' ? 'Tirar de Continuar lendo' : 'Recomeçar do início', () => mudar(t, {zerar: true})),
    h('hr'),
    t.p ? op('fechar', 'Tirar da estante', () => mudarEstante({tirar: t.p}, 'Tirado da estante.')) : op('estante', 'Tenho em papel', () => mudarEstante({t: t.t, a: t.a, c: t.c, k: t.k}, 'Agora está na sua estante.')),
    f && op('externo', 'Abrir em outro programa', () => tentar(() => api('/api/abrir', {i: f.i}))),
    f && op(t.f.some(x => x.x) ? 'som' : 'pasta', t.f.some(x => x.x) ? 'Mostrar na pasta, com os áudios' : 'Mostrar na pasta', () => tentar(() => api('/api/mostrar', {i: f.i})))].filter(Boolean));
}
const mudarEstante = (d, texto) => tentar(async () => { await api('/api/estante', d); await carregar(); avisar(texto); });
function matiz(s) { let n = 0; for (const c of s) n = (n * 31 + c.charCodeAt(0)) >>> 0; return n % 360; }
function arteDe(t) {
  const sem = () => h('span', {class: 'sem'}, h('span', {}, t.t), h('small', {}, t.a));
  return t.capa ? h('img', {src: '/capa/' + t.capa, alt: '', loading: 'lazy', decoding: 'async', onerror() { this.replaceWith(sem()); }}) : sem();
}
function livro(t, atual) {
  const e = est(t), f = arquivoDe(t);
  const pct = Math.round((e.prog || 0) * 100), acompanha = f && f.e !== 'PDF' && lendo(t) && pct > 0;
  const opcoes = (classe, tabindex) => bi('opcoes', 'Opções de ' + t.t, function (ev) { ev.stopPropagation(); menuLivro(t, this); }, {'data-dica': 'Mais opções', class: 'bi ' + classe, 'aria-haspopup': 'menu', tabindex});
  // no teclado, Tab passa por um livro de cada vez; a tecla de menu (ou Shift+F10) e o botão direito abrem as opções
  const direito = ev => { ev.preventDefault(); menuLivro(t, ev.currentTarget.querySelector('.capa')); };
  return h('article', {class: 'livro' + (atual ? ' atual' : ''), 'data-k': t.k},
    h('div', {class: 'obj', style: '--h:' + matiz(t.c + t.t) + (t.cor ? `;--cor:${t.cor};--letra:${t.letra}` : ''), oncontextmenu: direito},
      h('button', {type: 'button', class: 'capa', 'aria-label': t.t + (t.a ? ', de ' + t.a : '') + (t.p ? ', em papel' : ''), 'aria-current': atual ? 'true' : null, onclick() { verLivro(t, this); }}, arteDe(t),
        e.lido ? h('span', {class: 'selo lido'}, ic('certo')) : e.fav && h('span', {class: 'selo'}, ic('fav')),
        t.p && h('span', {class: 'selo papel'}, ic('estante')),
        acompanha && h('span', {class: 'barra'}, h('i', {style: `width:${Math.max(3, pct)}%`}))),
      h('div', {class: 'acoes'},
        f && bi('livro', lendo(t) ? 'Continuar lendo' : 'Ler agora', () => ler(t), {tabindex: -1, class: 'bi forte'}),
        bi('fav', e.fav ? 'Tirar dos favoritos' : 'Favoritar', () => favoritar(t), {'aria-pressed': String(!!e.fav), tabindex: -1}),
        opcoes('', -1))),
    h('div', {class: 'leg-caixa'}, h('div', {class: 'leg'}, h('b', {}, t.t), h('span', {}, t.a || '\u00a0')), opcoes('toque')));
}

/* ---------- telas ---------- */
const irCategoria = c => { location.hash = '#/c/' + encodeURIComponent(c); };
function prateleira(titulo, icone, lista, href, atual) {
  const fila = h('div', {class: 'fila'}, lista.slice(0, atual ? 150 : 18).map(t => livro(t, t === atual)));
  const rolar = s => () => fila.scrollBy({left: s * fila.clientWidth * .8, behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth'});
  const nome = [ic(icone), h('h2', {}, titulo)];
  return h('section', {'aria-label': titulo},
    h('div', {class: 'cab'}, href ? h('a', {href}, nome, !/^Mais em /.test(titulo) && h('small', {}, lista.length), ic('dir', 'vai')) : nome,
      lista.length > 4 && h('div', {class: 'setas'}, bi('esq', 'Anteriores', rolar(-1)), bi('dir', 'Próximos', rolar(1)))), fila);
}
function grupos(pares) {
  return pares.map(([nome, icone, lista]) => {
    const id = V.vista + '|' + nome, corpo = h('div', {class: 'grade'});
    let feito = false;
    const encher = () => { if (!feito) { feito = true; corpo.append(...lista.map(t => livro(t))); } };
    const d = h('details', {class: 'grupo', open: !V.fechados.has(id), ontoggle() { this.open ? V.fechados.delete(id) : V.fechados.add(id); if (this.open) encher(); }},
      h('summary', {class: 'cab'}, ic('dir', 'vai'), icone && ic(icone), h('h2', {}, nome), h('small', {}, lista.length)), corpo);
    if (d.open) encher();
    return d;
  });
}
function agrupar(lista, campo) {
  const m = new Map();
  for (const t of lista) m.has(t[campo]) ? m.get(t[campo]).push(t) : m.set(t[campo], [t]);
  return [...m].sort((a, b) => a[0].localeCompare(b[0], 'pt-BR', {numeric: true}));
}
const vigia = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) { V.limite += PASSO; desenhar(); } }, {rootMargin: '800px'});
function grade(lista) {
  const g = h('div', {class: 'grade'}, lista.slice(0, V.limite).map(t => livro(t)));
  if (lista.length <= V.limite) return [g];
  const fim = h('div'); vigia.observe(fim);
  return [g, fim];
}
/* ---------- página do livro ---------- */
const VAZIAS = new Set('para como com que uma dos das nos nas por mais sobre the and for with from into your sem seu sua seus suas entre edicao completa completo completos volume vol livro livros book books edition guia introducao'.split(' '));
const palavras = t => new Set(norm(t.t).split(/[^a-z0-9]+/).filter(p => p.length > 2 && !VAZIAS.has(p) && !/^\d+$/.test(p)));
/* parecidos: palavras em comum no título (as raras valem mais) ou a mesma pasta; sem isso, só "mais da categoria" */
function parecidos(t, fora) {
  const freq = new Map(), pal = new Map();
  for (const x of D.titulos) { const p = palavras(x); pal.set(x, p); for (const w of p) freq.set(w, (freq.get(w) || 0) + 1); }
  const minhas = pal.get(t), vistos = new Set([norm(t.t)]), fortes = [], resto = [];
  for (const x of D.titulos) {
    if (fora.has(x)) continue;
    let n = t.s && x.c === t.c && x.s === t.s ? 3 : 0;
    for (const w of pal.get(x)) if (minhas.has(w)) n += Math.max(0, 5 - Math.log2(freq.get(w)));
    const extra = (x.c === t.c ? 2 : 0) + (x.capa ? .5 : 0) + matiz(t.t + x.t) / 720;      // o desempate varia de livro para livro, mas não muda a cada visita
    if (n >= 1) fortes.push([n + extra, x]); else if (x.c === t.c) resto.push([extra, x]);
  }
  const melhores = l => l.sort((a, b) => b[0] - a[0]).map(([, x]) => x).filter(x => { const k = norm(x.t); return !vistos.has(k) && vistos.add(k); }).slice(0, 18);
  const f = melhores(fortes);
  return [f, f.length < 6 ? melhores(resto) : []];
}
function paginaLivro(t) {
  const e = est(t), f = arquivoDe(t), pct = Math.round((e.prog || 0) * 100);
  const serie = t.g ? D.titulos.filter(x => x.g === t.g && x.c === t.c).sort(comparar.t) : [];
  const autor = t.a ? D.titulos.filter(x => x.a === t.a && !serie.includes(x) && x !== t).sort(comparar.t) : [];
  const [outros, daCategoria] = parecidos(t, new Set([t, ...serie, ...autor]));
  const situacao = e.lido ? 'Lido' : lendo(t) ? (!f || f.e === 'PDF' || !pct ? 'Lendo' : pct + '% lido') : '';
  const grande = livro(t); grande.querySelector('.leg-caixa').remove(); grande.querySelector('.acoes').remove();
  grande.querySelector('.capa').replaceWith((() => { const c = grande.querySelector('.capa'), d = h('div', {class: 'capa'}); d.append(...c.childNodes); if (f) d.onclick = () => ler(t); else d.style.cursor = 'default'; return d; })());
  return [h('section', {class: 'ficha', 'aria-label': t.t},
      bi('voltar', 'Voltar', () => indice > 0 ? history.back() : (location.hash = '#/'), {class: 'bi volta-ficha'}),
      grande,
      h('div', {class: 'dados'}, h('h1', {}, t.t),
        t.a && h('a', {class: 'autor', href: '#/autor/' + encodeURIComponent(t.a)}, t.a),
        h('div', {class: 'fatos'},
          h('a', {href: '#/c/' + encodeURIComponent(t.c)}, ic(iconeDe(t.c)), t.c),
          t.p && h('a', {href: '#/estante'}, ic('estante'), f ? 'Também em papel' : 'Só em papel'),
          f && h('span', {}, ic('jornal'), [...new Set(t.f.map(x => x.e))].join(', ') + ' · ' + tamanho(f.n)),
          situacao && h('span', {}, ic(e.lido ? 'lido' : 'livro'), situacao)),
        h('div', {class: 'comandos'},
          f && h('button', {type: 'button', class: 'b', onclick: () => ler(t)}, ic('livro'), lendo(t) ? 'Continuar' : 'Ler'),
          bi('fav', e.fav ? 'Tirar dos favoritos' : 'Favoritar', () => favoritar(t), {'aria-pressed': String(!!e.fav)}),
          bi('lido', e.lido ? 'Marcar como não lido' : 'Marcar como lido', () => mudar(t, {lido: !e.lido}), {'aria-pressed': String(!!e.lido)}),
          bi('opcoes', 'Mais opções', function () { menuLivro(t, this); }, {'aria-haspopup': 'menu'})))),
    serie.length > 1 && prateleira((t.gn ? 'Série ' : '') + t.g, 'grupos', serie, null, t),
    autor.length && prateleira('Mais de ' + t.a, 'pessoa', autor, '#/autor/' + encodeURIComponent(t.a)),
    outros.length && prateleira('Parecidos com este', 'ideia', outros),
    daCategoria.length && prateleira('Mais em ' + t.c, iconeDe(t.c), daCategoria, '#/c/' + encodeURIComponent(t.c))].filter(Boolean);
}

/* ---------- estante: os livros em papel, em 3D e de lombada para fora ---------- */
const semMovimento = () => matchMedia('(prefers-reduced-motion:reduce)').matches;
// as mesmas funções, na mesma ordem, em todas as poses (e no estilo.css): é o que faz o giro sair limpo
const pose = (x, y, s, z, rx, ry) => ({transform: `translate(${x}px,${y}px) perspective(2600px) scale3d(${s},${s},${s}) translateZ(${z}px) rotateX(${rx}deg) rotateY(${ry}deg)`});
const GUARDADO = pose(0, 0, 1, 0, -12, 0), PUXADO = pose(0, -8, 1, 80, -12, -34), FORA = pose(0, -26, 1.08, 260, -8, -42);
let voo = null, ultima = '';
function lombada(e) {
  const t = porChave.get(e.k), m = matiz(e.t), digital = t.f.length > 0;
  // sem foto nem medidas, o tamanho varia um pouco de livro para livro, como numa estante de verdade
  const cores = e.cor ? `--cor:${e.cor};--letra:${e.letra}` : `--cor:hsl(${m} 32% 32%);--letra:#fff`;
  return h('button', {type: 'button', class: 'lombada', 'data-k': t.k, 'data-id': e.id, 'data-dica': e.t + (e.a ? ' · ' + e.a : '') + (digital ? ' · também em digital' : ''),
    'aria-label': e.t + (e.a ? ', de ' + e.a : '') + (digital ? ', também em digital' : ''),
    style: `${cores};--l:${e.r ? `calc(var(--a)*${e.r})` : (34 + m % 16) + 'px'};--alt:${e.alt || 84 + m % 13}`, onclick() { tirarDaEstante(t, this); }},
    h('span', {class: 'tomo'},
      h('span', {class: 'frente'}, h('b', {}, e.t), h('i', {}, e.a), e.r && h('img', {src: '/lombada/' + e.id, alt: '', loading: 'lazy', decoding: 'async', onerror() { this.remove(); }})),
      h('span', {class: 'lado'}, h('span', {class: 'capa'}, arteDe(t))),
      h('span', {class: 'topo'})),
    digital && ic('tela'));
}
/* uma cópia solta do livro, que voa por cima da página; quem fica na estante some e deixa o vão */
function soltar(l) {
  const r = l.getBoundingClientRect(), v = h('div', {class: 'voando', 'aria-hidden': 'true'}, l.querySelector('.tomo').cloneNode(true));
  v.style.cssText = l.style.cssText + `;--a:${r.height}px;left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px`;
  v.r = r; l.style.visibility = 'hidden'; document.body.append(v);
  return v;
}
const voar = (v, poses, duration) => v.firstChild.animate(poses, {duration, easing: 'cubic-bezier(.3,.1,.15,1)', fill: 'both'}).finished.catch(() => {});
// de frente, a capa do livro cobre exatamente a capa da página
const deFrente = (r, c) => pose(c.left - r.left - r.width / 2, c.bottom - r.bottom, c.height / r.height, -r.width / 2, 0, -90);
async function tirarDaEstante(t, l) {
  if (voo) return;
  ultima = l.dataset.id;
  if (!semMovimento()) {
    const inicio = l.matches(':hover,:focus-visible') ? PUXADO : GUARDADO;
    voo = soltar(l);
    await voar(voo, [inicio, FORA], 300);
  }
  verLivro(t, l);
}
async function pousarNaPagina(v) {
  const c = document.querySelector('.ficha .obj');
  if (c) {
    c.style.visibility = 'hidden';
    $('#conteudo').animate([{opacity: 0}, {opacity: 1}], 450);
    await voar(v, [FORA, deFrente(v.r, c.getBoundingClientRect())], 700);
    await c.querySelector('img')?.decode().catch(() => {});
    c.style.visibility = '';
  }
  v.remove();
}
async function devolver(l, capa) {
  const v = soltar(l);
  $('#conteudo').animate([{opacity: 0}, {opacity: 1}], 450);
  await voar(v, [deFrente(v.r, capa), {...FORA, offset: .65}, GUARDADO], 850);
  l.style.visibility = ''; v.remove();
  if (document.activeElement === document.body) l.focus({preventScroll: true, focusVisible: false});
}
function novoNaEstante(b) {
  const campo = (nome, extra) => h('input', {type: 'text', name: nome, placeholder: nome, 'aria-label': nome, spellcheck: 'false', ...extra});
  const titulo = campo('Título', {required: true}), autor = campo('Autor');
  menu(b, [h('h2', {}, 'Novo livro em papel'), h('form', {onsubmit(e) {
    e.preventDefault(); const d = {t: titulo.value, a: autor.value}; fecharMenu(); mudarEstante(d, 'Agora está na sua estante.'); }},
    h('div', {class: 'campo'}, titulo), h('div', {class: 'campo'}, autor), h('button', {class: 'b'}, ic('mais'), 'Pôr na estante'))], 'painel');
}
function paginaEstante() {
  const mais = bi('mais', 'Pôr um livro na estante', function () { novoNaEstante(this); }, {'aria-haspopup': 'dialog'}), n = D.estante.length, dig = D.estante.filter(e => porChave.get(e.k).f.length).length;
  const topo = h('div', {class: 'cab'}, ic('estante'), h('h1', {}, 'Minha estante'), h('small', {}, `${n} ${n === 1 ? 'livro' : 'livros'}`, dig > 0 && h('span', {}, ' · ', ic('tela'), ` ${dig} em digital`)), h('div', {class: 'setas estantear'}, mais));
  return [topo, n ? h('div', {class: 'estante'}, D.estante.map(lombada)) : vazio('estante', 'Sua estante está vazia', 'Ponha aqui os livros que você tem em papel, pelo botão de mais ou pelas opções de qualquer livro.')];
}

const cabecalho = (icone, nome, n) => h('div', {class: 'cab'}, ic(icone), h('h1', {}, nome), h('small', {}, `${n} ${n === 1 ? 'livro' : 'livros'}`));
const vazio = (icone, titulo, texto, ...acoes) => h('div', {class: 'vazio'}, ic(icone), h('h1', {}, titulo), h('p', {}, texto), ...acoes);
const limpar = () => { $('#q').value = ''; V.formato = V.situacao = ''; desenhar(); };

function conteudo(rota) {
  if (!carregou || (D.lendo && !D.titulos.length)) return [cabecalho('livro', 'Lendo suas pastas', 0).firstChild && h('div', {class: 'cab'}, ic('livro'), h('h1', {}, 'Lendo suas pastas')), h('div', {class: 'grade'}, Array.from({length: 18}, () => h('div', {class: 'osso'})))];
  if (!D.pastas.length) return [vazio('livro', 'Onde estão seus livros?', 'Escolha uma pasta. As subpastas viram categorias e nenhum arquivo é alterado.', ...controlesPasta())];
  if (!D.titulos.length) return [vazio('pasta', 'Nenhum livro nessas pastas', 'Procurei PDF, EPUB, MOBI, AZW, CBR e CBZ. Tente escolher outra pasta.', ...controlesPasta())];
  const busca = $('#q').value.trim(), filtrando = busca || V.formato || V.situacao;      // a busca vale para a biblioteca toda
  const nada = () => vazio('busca', 'Nenhum livro encontrado', 'Confira a busca ou tire os filtros.', h('button', {type: 'button', class: 'b', onclick: limpar}, 'Limpar busca e filtros'));
  if (!busca && rota[0] === 'livro') {
    const t = porArquivo.get(rota[1]);
    return t ? paginaLivro(t) : [vazio('busca', 'Livro não encontrado', 'Ele pode ter sido movido ou renomeado.')];
  }
  if (!filtrando && rota[0] === 'estante') return paginaEstante();
  if (!busca && ['c', 'fav', 'autor'].includes(rota[0])) {
    const cat = rota[0] === 'c', aut = rota[0] === 'autor', l = filtrar(D.titulos.filter(t => cat ? t.c === rota[1] : aut ? t.a === rota[1] : est(t).fav));
    if (!l.length) return [filtrando ? nada() : cat || aut ? vazio('pasta', 'Nada por aqui', 'Ela pode ter sido movida ou renomeada.') : vazio('fav', 'Nenhum favorito ainda', 'Passe o mouse sobre um livro e clique no coração.')];
    const g = agrupar(l, cat ? 's' : 'c'), topo = cat ? cabecalho(iconeDe(rota[1]), rota[1], l.length) : aut ? cabecalho('pessoa', rota[1], l.length) : cabecalho('fav', 'Favoritos', l.length);
    if (g.length < 2) return [topo, ...grade(l)];
    return [topo, ...grupos(g.map(([n, x]) => cat ? [n || 'Geral', null, x] : [n, iconeDe(n), x]))];
  }
  if (rota[0] === 'todos' || filtrando) {
    const l = filtrar(D.titulos);
    if (!l.length) return [nada()];
    const topo = cabecalho('livro', filtrando ? 'Resultados' : 'Todos os livros', l.length);
    return filtrando && l.length <= 400 ? [topo, ...grupos(agrupar(l, 'c').map(([n, x]) => [n, iconeDe(n), x]))] : [topo, ...grade(l)];
  }
  const cont = D.titulos.filter(lendo).sort((a, b) => est(b).em - est(a).em), ordenados = [...D.titulos].sort(comparar[V.ordem]);
  return [cont.length && prateleira('Continuar lendo', 'livro', cont),
    D.estante.length && prateleira('Minha estante', 'estante', [...new Set(D.estante.map(e => porChave.get(e.k)))], '#/estante'),
    prateleira('Adicionados recentemente', 'atualizar', D.titulos.filter(t => t.f.length).sort(comparar.m).slice(0, 18)),
    ...agrupar(ordenados, 'c').map(([n, l]) => prateleira(n, iconeDe(n), l, '#/c/' + encodeURIComponent(n)))].filter(Boolean);
}
const rotaAtual = () => location.hash.slice(2).split('/').map(decodeURIComponent);
let rota = [''];
function desenhar(lugar) {
  const vista = rota.join('/') + '|' + $('#q').value + V.formato + V.situacao + V.ordem, mesma = vista === V.vista, y = scrollY;
  const foco = document.activeElement?.closest('.livro,.lombada')?.dataset.k, rotulo = document.activeElement?.dataset.dica;
  const comando = [...document.querySelectorAll('.ficha .comandos button')].indexOf(document.activeElement);
  if (!mesma) { V.limite = lugar?.limite || PASSO; V.vista = vista; }
  const filas = lugar ? lugar.filas : mesma ? [...document.querySelectorAll('.fila')].map(f => f.scrollLeft) : [];
  vigia.disconnect();
  $('#conteudo').replaceChildren(...conteudo(rota));
  [...document.querySelectorAll('.fila')].forEach((f, n) => { if (filas[n]) f.scrollLeft = filas[n]; });
  if (!mesma && !lugar) document.querySelectorAll('.fila .atual').forEach(c => { const f = c.parentElement; f.scrollLeft = c.offsetLeft - f.offsetLeft - (f.clientWidth - c.offsetWidth) / 2; });
  scrollTo(0, lugar ? lugar.y : mesma ? y : 0);
  if (comando >= 0 && mesma) document.querySelectorAll('.ficha .comandos button')[comando]?.focus({preventScroll: true, focusVisible: false});
  else if (foco) {
    const c = document.querySelector(`:is(.livro,.lombada)[data-k="${CSS.escape(foco)}"]`);
    (c?.matches('.lombada') ? c : [...c?.querySelectorAll('.acoes button') || []].find(b => b.dataset.dica === rotulo) || c?.querySelector('.capa'))?.focus({preventScroll: true, focusVisible: false});
  }
  barras();
}
function barras() {
  const atual = n => rota[0] === n && !$('#q').value.trim() ? 'page' : null, escuro = document.documentElement.dataset.tema === 'escuro';
  const ir = r => () => { $('#q').value = ''; location.hash === r ? desenhar() : location.hash = r; };
  if (!aberto?.botao.closest('#trilho')) $('#trilho').replaceChildren(...[
    bi('inicio', 'Início', ir('#/'), {'aria-current': atual('')}),
    bi('grupos', 'Categorias', function () { menuCategorias(this); }, {'aria-haspopup': 'menu', 'aria-current': atual('c')}),
    bi('livro', 'Todos os livros', ir('#/todos'), {'aria-current': atual('todos')}),
    bi('estante', 'Minha estante, em papel', ir('#/estante'), {'aria-current': atual('estante')}),
    bi('fav', 'Favoritos', ir('#/fav'), {'aria-current': atual('fav')}),
    h('span', {class: 'espaco'}),
    D.nova && bi('baixar', `Atualizar para a versão ${D.nova}`, function () { painelNova(this); }, {class: 'bi ligado', 'aria-haspopup': 'menu'}),
    bi('pasta', D.lendo ? 'Lendo suas pastas' : 'Pastas dos livros', function () { painelPastas(this); }, {class: 'bi' + (D.lendo ? ' girando' : ''), 'aria-haspopup': 'dialog'}),
    bi(escuro ? 'sol' : 'lua', escuro ? 'Tema claro' : 'Tema escuro', () => { tema(escuro ? 'claro' : 'escuro'); barras(); })].filter(Boolean));
  $('#filtros').hidden = (rota[0] === 'livro' || rota[0] === 'estante' && !V.formato && !V.situacao) && !$('#q').value.trim();      // não há lista para ordenar na página do livro
  if (!aberto?.botao.closest('#filtros')) $('#filtros').replaceChildren(
    bi('ordenar', 'Ordenar por ' + ORDENS[V.ordem][1].toLowerCase(), function () {
      menu(this, Object.entries(ORDENS).map(([k, [i, n]]) => op(i, n, () => { V.ordem = k; lembrar('ordem', k); desenhar(); }, {marcado: V.ordem === k})));
    }, {'aria-haspopup': 'menu'}),
    bi('filtro', V.formato || V.situacao ? 'Filtros ligados' : 'Filtrar', function () { menuFiltro(this); }, {'aria-haspopup': 'menu', class: 'bi' + (V.formato || V.situacao ? ' ligado' : '')}));
}
function menuCategorias(b) {
  const c = categorias();
  if (c.length) menu(b, c.map(([n, q]) => op(iconeDe(n), n, () => { $('#q').value = ''; irCategoria(n); }, {lado: q, marcado: rota[0] === 'c' && rota[1] === n})), c.length > 8 ? 'duas' : '');
}
function menuFiltro(b) {
  const formatos = [...new Set(D.titulos.flatMap(t => t.f.map(f => f.e)))].sort();
  const por = (campo, v) => () => { V[campo] = V[campo] === v ? '' : v; desenhar(); };
  menu(b, [...Object.entries(SITUACOES).map(([k, [i, n]]) => op(i, n, por('situacao', k), {marcado: V.situacao === k})), h('hr'),
    ...formatos.map(f => op(/CB/.test(f) ? 'quadrinho' : f === 'PDF' ? 'jornal' : 'livro', f, por('formato', f), {marcado: V.formato === f, lado: D.titulos.filter(t => t.f.some(x => x.e === f)).length})),
    (V.formato || V.situacao) && h('hr'), (V.formato || V.situacao) && op('fechar', 'Tirar filtros', () => { V.formato = V.situacao = ''; desenhar(); })]);
}

/* ---------- pastas ---------- */
function controlesPasta() {
  const campo = h('input', {type: 'text', placeholder: 'Ou cole o caminho da pasta', 'aria-label': 'Caminho da pasta', spellcheck: 'false'});
  const depois = async p => { await p; fecharMenu(); await carregar(); vigiar(); };
  const botao = h('button', {type: 'button', class: 'b', onclick() {
    this.disabled = true; this.lastChild.textContent = 'Escolha na janela que abriu';
    tentar(() => depois(api('/api/escolher', {}))).finally(() => { this.disabled = false; this.lastChild.textContent = 'Escolher pasta'; });
  }}, ic('mais-pasta'), h('span', {}, 'Escolher pasta'));
  return [botao, h('form', {class: 'campo', onsubmit(e) { e.preventDefault(); if (campo.value.trim()) tentar(() => depois(api('/api/adicionar', {caminho: campo.value}))); }},
    campo, bi('certo', 'Adicionar este caminho', null, {type: 'submit'}))];
}
function painelPastas(b) {
  menu(b, [h('h2', {}, 'Pastas dos livros'),
    ...D.pastas.map(p => h('div', {class: 'linha'}, ic('pasta'), h('span', {}, p), bi('fechar', 'Tirar da biblioteca (os arquivos ficam)', () => tentar(async () => {
      await api('/api/remover', {caminho: p}); fecharMenu(); await carregar(); vigiar(); })))),
    ...controlesPasta(),
    D.pastas.length > 0 && h('hr'),
    D.pastas.length > 0 && op('atualizar', 'Procurar livros novos', () => tentar(async () => { await api('/api/atualizar', {}); D.lendo = true; barras(); vigiar(); }),
      {lado: D.capasFaltam ? `faltam ${D.capasFaltam} capas` : null})], 'painel');
}

/* ---------- atualização do programa ---------- */
let atualizando = 0;
function painelNova(b) {
  menu(b, [op('baixar', 'Atualizar agora', () => tentar(async () => {
    if (atualizando) return;
    avisar('Baixando a atualização. O programa volta sozinho.');
    await api('/api/instalar', {}); atualizando = Date.now(); vigiar();
  }), {lado: 'versão ' + D.nova})]);
}

/* ---------- leitor ---------- */
let L = null, voltarPara = false;
const papel = () => lembrado('papel', document.documentElement.dataset.tema === 'escuro' ? 'noite' : 'claro');
const letra = () => +lembrado('letra', 115);
const PAPEIS = {claro: ['#fff', '#1b211e', 'Papel claro'], sepia: ['#f3e9d6', '#3b2f20', 'Papel sépia'], noite: ['#121614', '#cfd6d2', 'Papel escuro']};
function fecharLeitor() { if (voltarPara) { voltarPara = false; history.back(); } else location.hash = '#/'; }
function encerrar() {
  if (!L) return;
  clearTimeout(L.tempo); if (L.mudou) salvar();
  L = null; fecharMenu(); $('#leitor').hidden = true; $('#leitor').replaceChildren(); $('#app').inert = false;
  document.body.style.overflow = ''; document.title = 'Minha Biblioteca';
}
function salvar() {
  const {t, prog, pos, f} = L;
  clearTimeout(L.tempo); L.mudou = false;
  const d = {prog, pos, i: f.i};
  if (prog >= .995) d.lido = true;
  tentar(() => marcar(t, d));
}
function andou(prog, pos) {
  L.prog = Math.max(.001, prog); L.pos = pos; L.mudou = true;
  clearTimeout(L.tempo); L.tempo = setTimeout(salvar, 800);
}
async function abrirLeitor(id) {
  encerrar();
  const t = porArquivo.get(id), f = t?.f.find(x => x.i === id), S = $('#leitor');
  if (!t) { avisar('Não encontrei este livro. Ele pode ter sido movido.'); location.replace('#/'); return; }
  const eu = L = {t, f, prog: 0, pos: ''};
  document.title = t.t; document.body.style.overflow = 'hidden'; $('#app').inert = true;
  const lc = h('div', {class: 'lc'}, h('div', {class: 'msg girando', role: 'status'}, ic('atualizar'), h('p', {}, 'Abrindo o livro')));
  const extra = h('span', {style: 'display:contents'});
  S.dataset.papel = papel(); S.hidden = false;
  S.replaceChildren(h('header', {class: 'lt'}, h('div', {}, bi('voltar', 'Voltar à biblioteca', fecharLeitor)), h('h1', {}, t.t),
    h('div', {class: 'dir'}, extra,
      bi('fav', est(t).fav ? 'Tirar dos favoritos' : 'Favoritar', function () { tentar(async () => {
        await marcar(t, {fav: !est(t).fav}); this.setAttribute('aria-pressed', est(t).fav); this.dataset.dica = est(t).fav ? 'Tirar dos favoritos' : 'Favoritar'; this.setAttribute('aria-label', this.dataset.dica); }); }, {'aria-pressed': String(!!est(t).fav)}),
      bi('opcoes', 'Mais opções', function () { menuLeitor(this); }, {'aria-haspopup': 'menu'}))), lc);
  S.querySelector('button').focus({focusVisible: false});
  setTimeout(() => { const m = L === eu && lc.querySelector('.msg.girando p'); if (m) m.textContent = 'Arquivos grandes ou que estão na nuvem podem demorar um pouco'; }, 2000);
  try {
    const info = await api(`/livro/${id}/info`);
    if (L !== eu) return;
    const pos = est(t).i === id ? est(t).pos || '' : '';
    if (info.tipo === 'pdf') {
      lc.replaceChildren(h('iframe', {src: `/livro/${id}/arquivo/${encodeURIComponent(t.t)}`, title: t.t}));
      S.querySelector('.lt button').replaceWith(h('button', {type: 'button', class: 'bi volta', onclick: fecharLeitor}, ic('voltar'), 'Biblioteca'));      // o Esc não sai de dentro do leitor de PDF
      // o leitor do navegador não informa a página: só uma leitura de verdade entra em Continuar lendo
      setTimeout(() => L === eu && andou(est(t).prog || .001, ''), 60000);
    } else if (info.tipo === 'imagens') leitorImagens(info, lc, extra, pos);
    else leitorTexto(info, lc, extra, pos);
  } catch (e) {
    if (L !== eu) return;
    lc.replaceChildren(h('div', {class: 'msg', role: 'alert'}, h('p', {}, e.message),
      ...t.f.filter(x => x !== f).map(x => h('button', {type: 'button', class: 'b', onclick: () => location.replace('#/ler/' + x.i)}, ic('livro'), 'Ler em ' + x.e)),
      h('button', {type: 'button', class: 'b', onclick: () => tentar(() => api('/api/abrir', {i: id}))}, ic('externo'), 'Abrir em outro programa')));
  }
}
function menuLeitor(b) {
  const {t, f} = L, e = est(t);
  menu(b, [...t.f.filter(x => x !== f).map(x => op('livro', 'Ler em ' + x.e, () => location.replace('#/ler/' + x.i), {lado: tamanho(x.n)})),
    op('lido', e.lido ? 'Marcar como não lido' : 'Marcar como lido', () => tentar(async () => { await marcar(t, {lido: !e.lido}); avisar(e.lido ? 'Marcado como não lido' : 'Marcado como lido'); })),
    op('externo', 'Abrir em outro programa', () => tentar(() => api('/api/abrir', {i: f.i}))),
    op('pasta', 'Mostrar na pasta', () => tentar(() => api('/api/mostrar', {i: f.i})))]);
}
function rodape(max, passo, rotulo, mover, soltar) {
  const r = h('input', {type: 'range', min: 0, max, step: passo, 'aria-label': rotulo, onchange() { soltar(+this.value); }}), o = h('output');
  $('#leitor').append(h('footer', {class: 'lr'}, bi('esq', 'Voltar página', () => mover(-1)), r, o, bi('dir', 'Avançar página', () => mover(1))));
  return (v, texto) => { r.value = v; r.setAttribute('aria-valuetext', texto); o.textContent = texto; };
}
function leitorImagens(info, lc, extra, pos) {
  const n = info.paginas, url = k => `/livro/${L.f.i}/r/${k}`;
  let k = Math.min(n - 1, +pos || 0);
  const img = h('img', {alt: ''}), folha = h('div', {class: 'folha' + (lembrado('larga', '') ? ' larga' : ''), tabindex: 0, 'aria-label': 'Página'}, img);
  const ir = v => {
    k = Math.min(n - 1, Math.max(0, v)); img.src = url(k); img.alt = `Página ${k + 1}`; folha.scrollTop = 0;
    if (k + 1 < n) new Image().src = url(k + 1);
    marca(k, `${k + 1} de ${n}`); andou((k + 1) / n, String(k));
  };
  L.mover = s => ir(k + s);
  extra.append(bi('largura', 'Ajustar à largura', function () { const l = folha.classList.toggle('larga'); lembrar('larga', l ? 1 : ''); this.setAttribute('aria-pressed', l); }, {'aria-pressed': String(folha.classList.contains('larga'))}));
  lc.replaceChildren(folha, bi('esq', 'Voltar página', () => L.mover(-1), {class: 'bi vira e'}), bi('dir', 'Avançar página', () => L.mover(1), {class: 'bi vira d'}));
  const marca = rodape(n - 1, 1, 'Página', s => L.mover(s), ir);
  ir(k); folha.focus({focusVisible: false});
}
function leitorTexto(info, lc, extra, pos) {
  const caps = info.capitulos, base = `/livro/${L.f.i}/r/`, eu = L;
  let [cap, fra] = pos.split(':').map(Number); cap = Math.min(caps.length - 1, cap || 0); fra = fra || 0;
  let alvo = fra, ancora = '', pronto = false;
  // sem allow-scripts: nada dentro do livro é executado
  const q = h('iframe', {title: L.t.t, sandbox: 'allow-same-origin'});
  const el = () => q.contentDocument.scrollingElement || q.contentDocument.documentElement;
  const curso = () => Math.max(0, el().scrollHeight - q.clientHeight);
  const vestir = () => {
    const d = q.contentDocument; let s = d.getElementById('bib-estilo');
    if (!s) { s = d.createElementNS('http://www.w3.org/1999/xhtml', 'style'); s.id = 'bib-estilo'; (d.head || d.documentElement).append(s); }
    const [fundo, tinta] = PAPEIS[papel()];
    s.textContent = `html{background:${fundo}!important;color:${tinta}!important;font-size:${letra()}%!important;scrollbar-color:#8886 transparent;height:auto!important}
      body{background:none!important;color:inherit!important;max-width:40rem!important;width:auto!important;height:auto!important;margin:0 auto!important;padding:3rem 1.5rem 6rem!important;font-family:Georgia,serif;line-height:1.65!important;columns:auto!important;overflow-wrap:break-word}
      body *{max-width:100%;background-color:transparent!important}body :not(a):not(a *){color:inherit!important}a{color:${papel() === 'noite' ? '#6fcf9b' : '#17693f'}!important}
      p,li,div,blockquote{line-height:1.65!important}img,svg,image{max-width:100%!important;max-height:92vh;height:auto}pre{white-space:pre-wrap}hr.quebra{border:0;margin:3rem 0}`;
  };
  const anotar = () => {
    if (!pronto || L !== eu) return;
    const c = curso(); fra = c ? Math.min(1, el().scrollTop / c) : 1;
    const p = (cap + fra) / caps.length;
    marca(p, Math.round(p * 100) + '%'); andou(p, `${cap}:${fra.toFixed(4)}`);
  };
  const ir = (c, f = 0, a = '') => { cap = c; alvo = f; ancora = a; pronto = false; q.contentWindow.location.replace(base + caps[c]); };
  const seguir = href => {
    const [arq, id = ''] = href.split('#'), c = caps.findIndex(x => decodeURIComponent(x) === decodeURIComponent(arq));
    if (c < 0) return;
    if (c === cap && pronto) { id ? q.contentDocument.getElementById(decodeURIComponent(id))?.scrollIntoView() : el().scrollTo(0, 0); } else ir(c, 0, id);
  };
  L.mover = s => {
    if (!pronto) return;
    const y = el().scrollTop, c = curso();
    if (s > 0 ? y < c - 4 : y > 4) el().scrollBy(0, s * (q.clientHeight - 60));
    else if (s > 0 && cap < caps.length - 1) ir(cap + 1); else if (s < 0 && cap) ir(cap - 1, 1);
  };
  q.addEventListener('load', () => {
    const d = q.contentDocument;
    if (L !== eu || !d || q.contentWindow.location.href === 'about:blank') return;
    vestir();
    const no = ancora && d.getElementById(decodeURIComponent(ancora));
    no ? no.scrollIntoView() : el().scrollTo(0, alvo * curso());
    pronto = true; anotar();
    q.contentWindow.addEventListener('scroll', anotar, {passive: true});
    d.addEventListener('keydown', teclas);
    d.addEventListener('pointerdown', fecharMenu);
    d.addEventListener('click', e => {
      const a = e.target.closest?.('a[href],a'), href = a?.getAttribute('href'); if (!href) return;
      e.preventDefault();
      const u = new URL(href, d.baseURI);
      if (u.origin === location.origin) { if (u.pathname.startsWith(base)) seguir(u.pathname.slice(base.length) + u.hash); }
      else if (/^https?:$/.test(u.protocol)) window.open(u.href, '_blank', 'noopener');
    });
  });
  if (info.sumario.length) extra.append(bi('sumario', 'Sumário', function () { menu(this, info.sumario.map(s => op('dir', s.t, () => seguir(s.href)))); }, {'aria-haspopup': 'menu'}));
  extra.append(bi('letra', 'Letra e papel', function () {
    const mostra = h('output', {}, letra() + '%'), mexer = s => () => { lembrar('letra', Math.min(200, Math.max(80, letra() + s))); mostra.textContent = letra() + '%'; manter(); };
    const manter = () => { const f = fra; vestir(); el().scrollTo(0, f * curso()); };
    const papeis = Object.entries(PAPEIS).map(([k, [fundo, tinta, nome]]) => h('button', {type: 'button', role: 'radio', 'aria-label': nome, 'data-dica': nome, 'aria-checked': String(papel() === k), style: `background:${fundo};color:${tinta}`,
      onclick() { lembrar('papel', k); $('#leitor').dataset.papel = k; papeis.forEach(p => p.setAttribute('aria-checked', p === this)); manter(); }}, 'Aa'));
    menu(this, [h('div', {class: 'linha'}, bi('menos', 'Diminuir letra', mexer(-10)), mostra, bi('mais', 'Aumentar letra', mexer(10))), h('div', {class: 'linha papeis', role: 'radiogroup', 'aria-label': 'Papel'}, papeis)], 'ajuste');
  }, {'aria-haspopup': 'dialog'}));
  lc.replaceChildren(q);
  const marca = rodape(1, .001, 'Posição no livro', s => L.mover(s), v => { const c = Math.min(caps.length - 1, Math.floor(v * caps.length)); c === cap ? el().scrollTo(0, (v * caps.length - c) * curso()) : ir(c, v * caps.length - c); });
  ir(cap, fra);
}
function teclas(e) {
  if (!L || e.ctrlKey || e.altKey || e.metaKey || aberto) return;
  if (e.key === 'Escape') { e.preventDefault(); return fecharLeitor(); }
  if (e.target.matches?.('input,button') && e.key === ' ' || e.target.matches?.('input')) return;
  const s = {ArrowRight: 1, PageDown: 1, ' ': e.shiftKey ? -1 : 1, ArrowLeft: -1, PageUp: -1}[e.key];
  if (s && L.mover) { e.preventDefault(); L.mover(s); }
}

/* ---------- ligações ---------- */
function tema(t) { document.documentElement.dataset.tema = t; lembrar('tema', t); }
document.documentElement.dataset.tema = lembrado('tema', matchMedia('(prefers-color-scheme:dark)').matches ? 'escuro' : 'claro');
/* cada passo do histórico guarda onde a pessoa estava, para o voltar cair no mesmo lugar */
let indice = 0, partida = null;
const lugares = [];
const guardarLugar = () => { lugares[indice] = {q: $('#q').value, formato: V.formato, situacao: V.situacao, y: scrollY, limite: V.limite, filas: [...document.querySelectorAll('.fila')].map(f => f.scrollLeft)}; };
function verLivro(t, capa) {
  const destino = '#/livro/' + idDe(t);
  if (location.hash === destino) { $('#q').value = ''; desenhar(); } else { partida = capa; location.hash = destino; }
}
const naTela = e => { const r = e.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth; };
// dois volumes em papel podem ser o mesmo livro digital: volta para o que foi tirado
const lombadaDe = k => { const l = [...document.querySelectorAll(`.lombada[data-k="${CSS.escape(k || '')}"]`)]; return l.find(x => x.dataset.id === ultima) || l[0]; };
/* a capa clicada cresce até virar a da página do livro, e faz o caminho de volta */
function trocarTela(fazer, k, volta) {
  const capas = () => [...document.querySelectorAll(`#conteudo .livro[data-k="${CSS.escape(k || '')}"] .capa`)];
  const v3d = voo; voo = null;
  document.querySelectorAll('.voando').forEach(v => v === v3d || v.remove());
  if (v3d) { partida = null; fazer(); return pousarNaPagina(v3d); }
  const capa = document.querySelector('.ficha .capa');
  if (volta && capa && naTela(capa) && rotaAtual()[0] === 'estante' && !semMovimento()) {
    const onde = capa.getBoundingClientRect(); fazer();
    const l = lombadaDe(k);
    return l && naTela(l) && devolver(l, onde);
  }
  const de = partida?.isConnected ? partida : k && document.querySelector('.ficha .capa');
  partida = null;
  if (!document.startViewTransition || semMovimento()) return fazer();
  if (de) de.style.viewTransitionName = 'livro';
  let para;
  const v = document.startViewTransition(() => {
    if (de) de.style.viewTransitionName = '';
    fazer();
    para = de && (volta && capas().find(c => !c.closest('.ficha') && naTela(c)) || document.querySelector('.ficha .capa') || capas().find(naTela));
    if (para) para.style.viewTransitionName = 'livro';
  });
  v.ready.catch(() => {});      // um clique rápido pula a animação anterior, e tudo bem
  v.finished.finally(() => { if (para) para.style.viewTransitionName = ''; });
}
function navegar() {
  if (!carregou) return;
  const r = rotaAtual();
  if (r[0] === 'ler') { if (!V.vista) desenhar(); return abrirLeitor(r[1]); }
  const lia = L?.t.k; encerrar(); fecharMenu();
  const destino = history.state?.n, volta = destino != null && destino !== indice, mudou = r.join('/') !== rota.join('/');
  if (!lia || mudou) guardarLugar();
  const anterior = rota[0] === 'livro' && porArquivo.get(rota[1])?.k, proximo = r[0] === 'livro' && porArquivo.get(r[1])?.k;
  if (destino == null) { indice = V.vista ? indice + 1 : 0; lugares.length = indice; history.replaceState({n: indice}, ''); } else indice = destino;
  const lugar = volta && lugares[indice];
  const fazer = () => {
    rota = r;
    if (lugar) { $('#q').value = lugar.q; V.formato = lugar.formato; V.situacao = lugar.situacao; } else if (r[0] === 'livro') $('#q').value = '';
    desenhar(lugar);
    if (lia) document.querySelector(`.livro[data-k="${CSS.escape(lia)}"] button.capa, .ficha .b`)?.focus({preventScroll: true, focusVisible: false});
    else if (volta && anterior) (lombadaDe(anterior) || document.querySelector(`.livro[data-k="${CSS.escape(anterior)}"] button.capa`))?.focus({preventScroll: true, focusVisible: false});
    else $('#conteudo').focus({preventScroll: true});
  };
  mudou && V.vista && !lia ? trocarTela(fazer, volta ? anterior : proximo || anterior, volta) : fazer();
}
addEventListener('hashchange', navegar);
addEventListener('pagehide', () => { if (L?.mudou) salvar(); });
document.addEventListener('keydown', e => {
  if (L) return teclas(e);
  if ((e.key === '/' || (e.ctrlKey && e.key.toLowerCase() === 'f')) && !e.target.matches('input')) { e.preventDefault(); $('#q').focus(); $('#q').select(); }
});
let tBusca;
$('#q').addEventListener('input', () => { clearTimeout(tBusca); tBusca = setTimeout(desenhar, 120); });
$('#busca').addEventListener('keydown', e => { if (e.key === 'Escape') { $('#q').value = ''; desenhar(); } });

async function carregar() {
  const d = await api('/api/livros');
  Object.assign(D, d);
  porChave = new Map(); porArquivo = new Map();
  for (const t of D.titulos) { t.n = norm(t.t + ' ' + t.a); porChave.set(t.k, t); porArquivo.set(t.k, t); for (const f of t.f) porArquivo.set(f.i, t); }
  const primeira = !carregou; carregou = true;
  if (primeira) navegar(); else if (!L && !aberto) desenhar();
}
/* capas novas entram no lugar, sem mexer na rolagem */
async function trazerCapas() {
  const d = await api('/api/livros');
  D.capasNovas = d.capasNovas;
  for (const n of d.titulos) { const t = porChave.get(n.k); if (t && n.capa && !t.capa) { t.capa = n.capa; if (!aberto) document.querySelectorAll(`.livro[data-k="${CSS.escape(t.k)}"]`).forEach(c => c.closest('.ficha') || c.contains(document.activeElement) || c.matches(':hover') || c.replaceWith(livro(t))); } }
}
let tVigia, caiu = false;
async function vigiar() {
  clearTimeout(tVigia);
  let espera = 30000;
  try {
    const s = await api('/api/status'), antes = D.lendo;
    if (atualizando && s.programa !== D.programa) return location.reload();
    if (atualizando && Date.now() - atualizando > 120000) { atualizando = 0; avisar('A atualização não terminou. Tente de novo mais tarde.'); }
    const nova = D.nova !== s.nova; D.nova = s.nova;
    caiu = false; D.lendo = s.lendo; D.capasFaltam = s.capasFaltam;
    if (s.versao !== D.versao) await carregar(); else if (s.capasNovas !== D.capasNovas) await trazerCapas(); else if (antes !== s.lendo || nova) barras();
    if (s.lendo || s.capasFaltam || atualizando) espera = 2500;
  } catch (e) { if (atualizando) espera = 1500; else if (!caiu) avisar(e.message); caiu = true; }
  tVigia = setTimeout(vigiar, espera);
}
barras(); $('#conteudo').replaceChildren(...conteudo(rota));
tentar(carregar).then(vigiar);
