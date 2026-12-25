"""Leitura dos livros: nomes, capas e conteúdo de EPUB, MOBI, CBZ e CBR. Só biblioteca padrão."""
import collections, html, io, mimetypes, os, posixpath, re, struct, subprocess, unicodedata, zipfile
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote

FORMATOS = {'.pdf', '.epub', '.mobi', '.azw', '.azw3', '.cbz', '.cbr'}
IMAGENS = ('.jpg', '.jpeg', '.png', '.gif', '.webp')
TAR = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'tar.exe')  # libarchive: também lê RAR


class LivroIlegivel(Exception):
    """O arquivo é protegido, está danificado ou usa um formato que não sabemos ler."""


def longo(p):
    """Caminho sem o limite de 260 caracteres do Windows."""
    p = os.path.abspath(p)
    if os.name != 'nt' or p.startswith('\\\\?\\'):
        return p
    return '\\\\?\\UNC\\' + p[2:] if p.startswith('\\\\') else '\\\\?\\' + p


# ---------- nomes ----------

def nome_natural(autor):
    """'ORWELL, George' -> 'George Orwell'."""
    if ', ' not in autor:
        return autor
    sobrenome, nome = autor.split(', ', 1)
    return nome + ' ' + re.sub(r"[^\W\d_]+", lambda m: m[0].capitalize(), sobrenome)


def separar_nome(arquivo):
    """Devolve (autor, título) a partir de 'SOBRENOME, Nome - Título.ext'; sem esse padrão, só o título."""
    s = os.path.splitext(arquivo)[0]
    s = re.sub(r'\s*[(\[](z-lib(rary)?(\.org)?|pdf)[)\]]', '', s, flags=re.I)
    s = re.sub(r'\s+\(\d\)$', '', s).strip()
    m = re.match(r"^((?:D')?[A-ZÀ-ÝŽŠ0-9][A-ZÀ-ÝŽŠ0-9'’ .\-]*[A-ZÀ-ÝŽŠ0-9.](?:, .+?)?) - (.+)$", s)
    return (nome_natural(m[1]), m[2]) if m and re.search(r'[^\W\d_]', m[1]) else ('', s)


# ---------- séries ----------

NUMERO = re.compile(r"^(?P<base>.*?[^\W\d_].*?)[\s_]*[-,:(]*\s*(?P<marca>\bvol(?:ume)?\b\.?|\blivro|\bbook|\bparte|\bpart|\btomo|n[º°]\.?|#)?[\s_]*"
                    r"(?<![\d.,])(?P<n>\d{1,3})(?![\dºª°%]|[.,]\d|st\b|nd\b|rd\b|th\b|a\b|ed?\b)(?P<resto>.*)$", re.I)


def _simples(s):
    return re.sub(r'[\W_]+', ' ', unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()).strip().lower()


def volume(titulo):
    """('Harry Potter', 3) para 'Harry Potter 03 - ...'; None quando o número não parece de volume ('90 Minutos')."""
    m = NUMERO.match(titulo)
    if not m or not (m['marca'] or re.match(r'\s*($|[-–:(\[])', m['resto'])):
        return None
    base = re.sub(r'[\s_]+', ' ', re.sub(r'[\s_]+(vol(ume)?|issue)$', '', m['base'].strip(' -–,:([_'), flags=re.I))
    return (base, int(m['n'])) if len(re.findall(r'[^\W\d_]', base)) >= 3 else None


def marcar_series(titulos):
    """Põe em cada título 'g' (nome da série) quando há mais de um livro dela.
    Vale a pasta de um autor só; depois os volumes numerados com o mesmo nome; depois a pasta de fascículos numerados."""
    pastas, numerados, nomes = collections.defaultdict(list), collections.defaultdict(list), {}
    for t in titulos:
        t['g'] = ''
        if t['s']:
            pastas[t['c'], t['s']].append(t)
        v = volume(t['t'])
        if v:
            k = t['c'], _simples(v[0]); nomes.setdefault(k, v[0]); numerados[k].append((v[1], t))
    for t in titulos:       # o primeiro livro costuma vir sem número
        k = t['c'], _simples(t['t'])
        if k in numerados and any(x['a'] == t['a'] for _, x in numerados[k]):
            numerados[k].append((1, t))
    fasciculos = []
    for (_, s), l in pastas.items():
        nome = s.split(' › ')[-1]
        autor, n = collections.Counter(t['a'] for t in l).most_common(1)[0]
        if autor and n >= 2 and n >= .6 * len(l):
            for t in l:
                t['g'] = nome
        elif len(l) >= 3 and sum(bool(re.search(r'(?<!\d)\d{1,3}(?!\d)', t['t'])) for t in l) >= .7 * len(l):
            fasciculos.append((nome, l))
    for k, l in numerados.items():
        if len({n for n, _ in l}) >= 2:
            for _, t in l:
                t['g'] = t['g'] or nomes[k]
    for nome, l in fasciculos:
        for t in l:
            t['g'] = t['g'] or nome
    volumes = collections.defaultdict(set)      # 'gn': dá para chamar de série, e não só de pasta
    for t in titulos:
        v = t['g'] and (volume(t['t']) or re.match(r'c?(\d{1,3})\s*[-–]', t['t']))
        if v:
            volumes[t['c'], t['g']].add(v[1])
    for t in titulos:
        t['gn'] = len(volumes[t['c'], t['g']]) >= 2


# ---------- EPUB ----------

def _attr(tag, nome):
    m = re.search(rf'\b{nome}\s*=\s*["\']([^"\']*)', tag)
    return html.unescape(m[1]) if m else ''


class Epub:
    def __init__(self, caminho):
        try:
            self.z = zipfile.ZipFile(longo(caminho))
        except zipfile.BadZipFile:
            # alguns downloads ganham a marca UTF-8 no início e perdem os 3 últimos bytes, que são zeros
            with open(longo(caminho), 'rb') as f:
                b = f.read()
            if not b.startswith(b'\xef\xbb\xbfPK'):
                raise LivroIlegivel('Este EPUB está danificado.')
            self.z = zipfile.ZipFile(io.BytesIO(b[3:] + bytes(3)))
        nomes = set(self.z.namelist())
        if 'META-INF/rights.xml' in nomes:
            raise LivroIlegivel('Este EPUB é protegido e só abre no aplicativo da loja.')
        cont = self.z.read('META-INF/container.xml').decode('utf-8', 'replace')
        self.opf = unquote(_attr(re.search(r'<(?:\w+:)?rootfile\b[^>]*>', cont)[0], 'full-path'))
        self.x = self.z.read(self.opf).decode('utf-8-sig', 'replace')
        self.itens = [(_attr(t, 'id'), self.ref(self.opf, _attr(t, 'href')), _attr(t, 'media-type'), _attr(t, 'properties'))
                      for t in re.findall(r'<(?:\w+:)?item\b[^>]*>', self.x)]
        self.nomes = nomes

    def ref(self, base, href):
        return posixpath.normpath(posixpath.join(posixpath.dirname(base), unquote(href.split('#')[0])))

    def fechar(self):
        self.z.close()

    def capitulos(self):
        por_id = {i[0]: i[1] for i in self.itens}
        ids = [_attr(t, 'idref') for t in re.findall(r'<(?:\w+:)?itemref\b[^>]*>', self.x)]
        return [por_id[i] for i in ids if por_id.get(i) in self.nomes]

    def sumario(self):
        saida = []
        nav = next((i[1] for i in self.itens if 'nav' in i[3].split()), None)
        ncx = next((i[1] for i in self.itens if 'ncx' in i[2]), None)
        for arq in (nav, ncx):
            if arq not in self.nomes or saida:
                continue
            t = self.z.read(arq).decode('utf-8-sig', 'replace')
            if arq == nav:
                m = re.search(r'<nav\b[^>]*type\s*=\s*["\'][^"\']*\btoc\b.*?</nav>', t, re.S)
                pares = [(_attr(a, 'href'), x) for a, x in re.findall(r'(<a\b[^>]*>)(.*?)</a>', m[0] if m else t, re.S)]
            else:
                pares = [(_attr(c, 'src'), x) for x, c in
                         re.findall(r'<(?:\w+:)?text>(.*?)</(?:\w+:)?text>.*?(<(?:\w+:)?content\b[^>]*>)', t, re.S)]
            for href, texto in pares:
                texto = html.unescape(re.sub(r'<[^>]+>', '', texto)).strip()
                if texto and href:
                    ancora = '#' + href.split('#', 1)[1] if '#' in href else ''
                    saida.append({'t': re.sub(r'\s+', ' ', texto), 'href': quote(self.ref(arq, href)) + ancora})
        return saida

    def recurso(self, nome):
        """(tipo, bytes) de um arquivo interno; páginas malformadas viram HTML tolerante."""
        dados = self.z.read(nome)
        tipo = next((i[2] for i in self.itens if i[1] == nome), '') or mimetypes.guess_type(nome)[0] or 'application/octet-stream'
        if tipo in ('application/xhtml+xml', 'text/html') or nome.lower().endswith(('.xhtml', '.html', '.htm')):
            try:
                ET.fromstring(dados)
                tipo = 'application/xhtml+xml'
            except (ET.ParseError, ValueError, LookupError):
                dados = re.sub(rb'<(?!br|hr|img|meta|link|input|col|image|path|rect|use|area|base|wbr)(\w+)((?:\s[^<>]*?)?)\s*/>', rb'<\1\2></\1>', dados)
                tipo = 'text/html'
        return tipo, dados

    def capa(self):
        cands = [i[1] for i in self.itens if 'cover-image' in i[3]]
        for t in re.findall(r'<(?:\w+:)?meta\b[^>]*>', self.x):
            if _attr(t, 'name') == 'cover':
                cands += [i[1] for i in self.itens if i[0] == _attr(t, 'content')]
        cands += [i[1] for i in self.itens if 'cover' in (i[0] + i[1]).lower() and i[2].startswith('image/')]
        for c in cands:
            if c in self.nomes and c.lower().endswith(IMAGENS):
                return self.z.read(c)
        grandes = [i for i in self.z.infolist() if i.filename.lower().endswith(IMAGENS) and i.file_size > 8000]
        return self.z.read(grandes[0]) if grandes else None


# ---------- MOBI ----------

def palmdoc(b):
    """Descompacta um registro PalmDOC (LZ77)."""
    o = bytearray(); i = 0; n = len(b)
    while i < n:
        c = b[i]; i += 1
        if c == 0 or 9 <= c < 0x80:
            o.append(c)
        elif c < 9:
            o += b[i:i + c]; i += c
        elif c >= 0xC0:
            o.append(32); o.append(c ^ 0x80)
        elif i < n:
            c = c << 8 | b[i]; i += 1
            dist, tam = (c & 0x3FFF) >> 3, (c & 7) + 3
            if not 0 < dist <= len(o):
                raise LivroIlegivel('O conteúdo deste arquivo está danificado.')
            for _ in range(tam):
                o.append(o[-dist])
    return bytes(o)


class Huff:
    """Descompacta registros HUFF/CDIC: um código de Huffman que aponta para um dicionário de trechos."""
    def __init__(self, huff, cdics):
        o1, o2 = struct.unpack('>II', huff[8:16])
        self.curtos = []
        for v in struct.unpack('>256I', huff[o1:o1 + 1024]):
            n = v & 31
            self.curtos.append((n, v & 128, (((v >> 8) + 1) << (32 - n)) - 1))
        d = struct.unpack('>64I', huff[o2:o2 + 256])
        self.menor = [0] + [m << (31 - i) for i, m in enumerate(d[::2])]
        self.maior = [0] + [((m + 1) << (31 - i)) - 1 for i, m in enumerate(d[1::2])]
        self.trechos = []
        for c in cdics:
            total, bits = struct.unpack('>II', c[8:16])
            for o, in struct.iter_unpack('>H', c[16:16 + 2 * min(1 << bits, total - len(self.trechos))]):
                n = struct.unpack('>H', c[16 + o:18 + o])[0]
                self.trechos.append((c[18 + o:18 + o + (n & 0x7FFF)], n & 0x8000))

    def abrir(self, b, nivel=0):
        if nivel > 32:
            raise LivroIlegivel('O conteúdo deste arquivo está danificado.')
        o = []; resta = len(b) * 8; b += b'\0' * 8; pos, n = 0, 32
        x = struct.unpack('>Q', b[:8])[0]
        while True:
            if n <= 0:
                pos += 4; n += 32
                x = struct.unpack('>Q', b[pos:pos + 8])[0]
            cod = (x >> n) & 0xFFFFFFFF
            tam, fim, maior = self.curtos[cod >> 24]
            if not fim:
                while cod < self.menor[tam]:
                    tam += 1
                maior = self.maior[tam]
            n -= tam; resta -= tam
            if resta < 0 or not tam:
                return b''.join(o)
            i = (maior - cod) >> (32 - tam)
            trecho, pronto = self.trechos[i]
            if not pronto:
                trecho = self.abrir(trecho, nivel + 1)
                self.trechos[i] = (trecho, 1)
            o.append(trecho)


class Mobi:
    def __init__(self, caminho):
        with open(longo(caminho), 'rb') as f:
            b = self.b = f.read()
        if b[1:7] == b'DRMION':
            raise LivroIlegivel('Este livro tem a proteção da Amazon e só abre no aplicativo do Kindle.')
        if b[61:69] == b'BOOKMOBI':      # alguns downloads trazem um byte sobrando no início
            b = self.b = b[1:]
        if len(b) < 80 or b[60:68] not in (b'BOOKMOBI', b'TEXtREAd'):
            raise LivroIlegivel('Este arquivo não é um MOBI válido.')
        n = struct.unpack('>H', b[76:78])[0]
        self.pos = [struct.unpack('>I', b[78 + 8 * i:82 + 8 * i])[0] for i in range(n)] + [len(b)]
        r = self.r0 = self.reg(0)
        self.comp, self.nreg, self.cripto = struct.unpack('>H', r[:2])[0], struct.unpack('>H', r[8:10])[0], struct.unpack('>H', r[12:14])[0]
        self.mobi = r[16:20] == b'MOBI'
        self.u32 = lambda o: struct.unpack('>I', r[o:o + 4])[0]
        self.tam = self.u32(20) if self.mobi else 0
        self.cod = 'utf-8' if self.mobi and self.u32(28) == 65001 else 'cp1252'
        self.img = self.u32(108) if self.mobi else n

    def reg(self, i):
        return self.b[self.pos[i]:self.pos[i + 1]]

    def imagem(self, i):
        """Bytes da i-ésima imagem (a partir de 1) ou None."""
        k = self.img + i - 1
        if not 0 < k < len(self.pos) - 1:
            return None
        d = self.reg(k)
        return d if d[:3] == b'\xff\xd8\xff' or d[:4] in (b'\x89PNG', b'GIF8') or d[:2] == b'BM' else None

    def capa(self):
        ordem = [1, 2, 3]
        if self.mobi and self.u32(128) & 0x40:
            e = 16 + self.tam; q = e + 12
            for _ in range(struct.unpack('>I', self.r0[e + 8:e + 12])[0]):
                t, l = struct.unpack('>II', self.r0[q:q + 8])
                if t == 201 and l == 12:
                    ordem.insert(0, struct.unpack('>I', self.r0[q + 8:q + 12])[0] + 1)
                q += max(l, 8)
        return next((d for d in map(self.imagem, ordem) if d), None)

    def html(self):
        """(página HTML, sumário) do livro inteiro."""
        if self.cripto:
            raise LivroIlegivel('Este livro é protegido e só abre no aplicativo do Kindle.')
        kf8 = self.mobi and self.u32(36) >= 8
        if self.comp not in (1, 2, 17480):
            raise LivroIlegivel('Este tipo de MOBI usa uma compactação que o leitor não conhece.')
        extra = struct.unpack('>H', self.r0[0xF2:0xF4])[0] if self.tam >= 0xE4 and len(self.r0) >= 0xF4 else 0
        descompactar = {1: bytes, 2: palmdoc}.get(self.comp)
        if not descompactar:
            h, n = self.u32(112), self.u32(116)
            descompactar = Huff(self.reg(h), [self.reg(h + k) for k in range(1, n)]).abrir
        partes = []
        for i in range(1, min(self.nreg, len(self.pos) - 2) + 1):
            d = self.reg(i)
            for _ in range(bin(extra >> 1).count('1')):      # dados extras no fim de cada registro
                tam = 0
                for v in d[-4:]:
                    tam = (v & 0x7F) if v & 0x80 else tam << 7 | (v & 0x7F)
                d = d[:-tam] if tam else d
            if extra & 1 and d:
                d = d[:-((d[-1] & 3) + 1)]
            partes.append(descompactar(d))
        raw = b''.join(partes)
        if kf8:
            f = self.reg(self.u32(192)) if self.u32(192) < len(self.pos) - 1 else b''
            if f[:4] == b'FDST':       # depois do texto vêm folhas de estilo e desenhos
                raw = raw[:struct.unpack('>I', f[16:20])[0]]
        alvos = sorted({int(x) for x in re.findall(rb'filepos=["\']?0*(\d+)', raw)}, reverse=True)
        for a in alvos:
            if a <= len(raw):
                raw = raw[:a] + b'<a id="fp%d"></a>' % a + raw[a:]
        t = raw.decode(self.cod, 'replace').replace('\0', '')
        t = re.sub(r'filepos=["\']?0*(\d+)["\']?', r'href="#fp\1"', t)
        t = re.sub(r'<img\b[^>]*?recindex=["\']?0*(\d+)[^>]*>', r'<img src="img/\1" alt="">', t, flags=re.I)
        if kf8:
            # cada parte é um esqueleto de página vazio seguido do seu conteúdo: sem o esqueleto, o texto fica em ordem
            t = re.sub(r'<\?xml[^>]*>|<!DOCTYPE[^>]*>|<title\b.*?</title>|<(?:link|meta)\b[^>]*>|<style\b.*?</style>', '', t, flags=re.S | re.I)
            t = re.sub(r'<(?=body\b)', '<hr class="quebra"><', t)
            t = re.sub(r'kindle:embed:(\w+)(?:\?[^"\']*)?', lambda m: f'img/{int(m[1], 32)}', t)
            t = re.sub(r'\shref="kindle:[^"]*"', '', t)
            t = re.sub(r'<(?!br|hr|img|image|path|rect|use|wbr)(\w+)((?:\s[^<>]*?)?)\s*/>', r'<\1\2></\1>', t)
        t = re.sub(r'<mbp:pagebreak[^>]*>', '<hr class="quebra">', t, flags=re.I)
        t = re.sub(r'</?(?:mbp:\w+|html|body|head|guide|reference)\b[^>]*>', '', t, flags=re.I)
        sumario, vistos = [], set()
        for alvo, texto in re.findall(r'<a\b[^>]*href="#(fp\d+)"[^>]*>(.*?)</a>', t, re.S | re.I):
            texto = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', texto))).strip()
            if len(texto) > 3 and alvo not in vistos and not texto.strip('[]').isdigit():
                vistos.add(alvo); sumario.append({'t': texto[:120], 'href': 'livro.html#' + alvo})
        if not sumario:
            def titulo(m):
                texto = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', m[0]))).strip()
                if not texto:
                    return m[0]
                sumario.append({'t': texto[:120], 'href': f'livro.html#h{len(sumario)}'})
                return f'<a id="h{len(sumario) - 1}"></a>' + m[0]
            t = re.sub(r'<h([1-3])\b[^>]*>.*?</h\1>', titulo, t, flags=re.S | re.I)
        return '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body>' + t + '</body></html>', sumario


# ---------- quadrinhos ----------

def _natural(s):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r'(\d+)', s)]


def extrair_quadrinho(caminho, destino):
    """Extrai as imagens para `destino` (nomes numerados por nós) e devolve quantas são."""
    if zipfile.is_zipfile(longo(caminho)):
        with zipfile.ZipFile(longo(caminho)) as z:
            nomes = sorted((n for n in z.namelist() if n.lower().endswith(IMAGENS)), key=_natural)
            for i, n in enumerate(nomes):
                with open(os.path.join(destino, f'{i:05}'), 'wb') as f:
                    f.write(z.read(n))
        return len(nomes)
    bruto = os.path.join(destino, 'bruto'); os.makedirs(bruto, exist_ok=True)
    # o tar do Windows recusa caminhos absolutos e com '..'
    subprocess.run([TAR, '-xf', caminho, '-C', bruto], capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    achados = sorted((os.path.join(d, f) for d, _, fs in os.walk(longo(bruto)) for f in fs if f.lower().endswith(IMAGENS)), key=_natural)
    for i, p in enumerate(achados):
        os.replace(p, longo(os.path.join(destino, f'{i:05}')))
    return len(achados)


def tipo_imagem(b):
    for ini, t in ((b'\xff\xd8', 'image/jpeg'), (b'\x89PNG', 'image/png'), (b'GIF8', 'image/gif'), (b'RIFF', 'image/webp'), (b'BM', 'image/bmp')):
        if b.startswith(ini):
            return t
    return 'application/octet-stream'


def imagem_da_capa(caminho):
    """Bytes da imagem de capa ou None. PDF fica com capas.ps1."""
    e = os.path.splitext(caminho)[1].lower()
    try:
        if e == '.epub':
            livro = Epub(caminho)
            try:
                return livro.capa()
            finally:
                livro.fechar()
        if e in ('.mobi', '.azw', '.azw3'):
            return Mobi(caminho).capa()
        if e in ('.cbz', '.cbr'):
            if zipfile.is_zipfile(longo(caminho)):
                with zipfile.ZipFile(longo(caminho)) as z:
                    nomes = sorted((n for n in z.namelist() if n.lower().endswith(IMAGENS)), key=_natural)
                    return z.read(nomes[0]) if nomes else None
            oculto = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            lista = subprocess.run([TAR, '-tf', caminho], capture_output=True, creationflags=oculto).stdout.decode('utf-8', 'replace')
            nomes = sorted((n for n in lista.splitlines() if n.lower().endswith(IMAGENS)), key=_natural)
            if nomes:
                padrao = re.sub(r'([\[\]*?\\])', r'\\\1', nomes[0])
                return subprocess.run([TAR, '-xOf', caminho, '--', padrao], capture_output=True, creationflags=oculto).stdout or None
    except Exception:      # um arquivo ruim não pode parar a geração das outras capas
        pass
    return None
