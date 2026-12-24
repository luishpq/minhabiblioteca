"""Leitura dos livros: nomes, capas e conteúdo de EPUB, MOBI, CBZ e CBR. Só biblioteca padrão."""
import html, mimetypes, os, posixpath, re, struct, subprocess, zipfile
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


# ---------- EPUB ----------

def _attr(tag, nome):
    m = re.search(rf'\b{nome}\s*=\s*["\']([^"\']*)', tag)
    return html.unescape(m[1]) if m else ''


class Epub:
    def __init__(self, caminho):
        self.z = zipfile.ZipFile(longo(caminho))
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


class Mobi:
    def __init__(self, caminho):
        with open(longo(caminho), 'rb') as f:
            b = self.b = f.read()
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
        if self.comp not in (1, 2) or (self.mobi and self.u32(36) >= 8):
            raise LivroIlegivel('Este tipo de MOBI usa uma compactação que o leitor não conhece.')
        extra = struct.unpack('>H', self.r0[0xF2:0xF4])[0] if self.tam >= 0xE4 and len(self.r0) >= 0xF4 else 0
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
            partes.append(palmdoc(d) if self.comp == 2 else d)
        raw = b''.join(partes)
        alvos = sorted({int(x) for x in re.findall(rb'filepos=["\']?0*(\d+)', raw)}, reverse=True)
        for a in alvos:
            if a <= len(raw):
                raw = raw[:a] + b'<a id="fp%d"></a>' % a + raw[a:]
        t = raw.decode(self.cod, 'replace').replace('\0', '')
        t = re.sub(r'filepos=["\']?0*(\d+)["\']?', r'href="#fp\1"', t)
        t = re.sub(r'<img\b[^>]*?recindex=["\']?0*(\d+)[^>]*>', r'<img src="img/\1" alt="">', t, flags=re.I)
        t = re.sub(r'<mbp:pagebreak[^>]*>', '<hr class="quebra">', t, flags=re.I)
        t = re.sub(r'</?(?:mbp:\w+|html|body|head|guide|reference)\b[^>]*>', '', t, flags=re.I)
        sumario, vistos = [], set()
        for alvo, texto in re.findall(r'<a\b[^>]*href="#(fp\d+)"[^>]*>(.*?)</a>', t, re.S | re.I):
            texto = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', texto))).strip()
            if len(texto) > 3 and alvo not in vistos and not texto.strip('[]').isdigit():
                vistos.add(alvo); sumario.append({'t': texto[:120], 'href': 'livro.html#' + alvo})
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
