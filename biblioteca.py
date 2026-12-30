"""Minha Biblioteca: servidor local (só 127.0.0.1) que lista, mostra capas e abre os livros das suas pastas."""
import collections, hashlib, json, mimetypes, os, re, shutil, subprocess, sys, tempfile, threading, time, unicodedata, uuid, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import URLError
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

import livros

VERSAO = '1.3.0'
REPOSITORIO = 'luishpq/minhabiblioteca'
AQUI = os.path.dirname(os.path.abspath(__file__))
DADOS = os.environ.get('BIBLIOTECA_DADOS') or os.path.join(os.path.expanduser('~'), '.minhabiblioteca')
CAPAS = os.path.join(DADOS, 'capas')
PORTA = int(os.environ.get('BIBLIOTECA_PORTA', 8765))
OCULTO = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
SO_NA_NUVEM = 0x400000      # atributo do Windows: ler este arquivo faria o OneDrive baixá-lo
INSTALADO = os.path.exists(os.path.join(AQUI, 'Desinstalar.exe'))
ESPERA_FECHAR = 180         # segundos sem nenhuma janela aberta até o programa encerrar


def ler_json(nome, padrao):
    try:
        with open(os.path.join(DADOS, nome), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def gravar_json(nome, dados):
    """Grava em arquivo temporário e troca, para não perder tudo se o PC desligar no meio."""
    p = os.path.join(DADOS, nome)
    with open(p + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(dados, f, ensure_ascii=False)
    os.replace(p + '.tmp', p)


ESTANTE = os.path.join('_Minha Biblioteca', 'estante.json')


def chave(s):
    return re.sub(r'\W+', '', unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()).lower() or s


class Biblioteca:
    def __init__(self):
        os.makedirs(CAPAS, exist_ok=True)
        self.trava = threading.RLock()
        self.pastas = ler_json('config.json', {}).get('pastas', [])
        self.estado = ler_json('estado.json', {})
        self.titulos, self.arquivos = [], {}
        self.versao, self.lendo, self.capas_novas, self.capas_faltam = 0, bool(self.pastas), 0, 0
        self.sem_capa = set(ler_json('sem_capa.json', []))
        self.abertos = collections.OrderedDict()
        self.temp = tempfile.mkdtemp(prefix='biblioteca-')
        self.pedido = threading.Event()
        if self.pastas:
            self.pedido.set()
        threading.Thread(target=self._trabalhar, daemon=True).start()

    # ----- pastas -----
    def mudar_pastas(self, pastas):
        with self.trava:
            self.pastas = pastas
            gravar_json('config.json', {'pastas': pastas})
            self.lendo = True
        self.pedido.set()

    def adicionar(self, caminho):
        caminho = os.path.normpath(caminho.strip().strip('"'))
        if not os.path.isabs(caminho) or not os.path.isdir(caminho):
            raise ValueError('Não encontrei essa pasta. Confira o caminho e tente de novo.')
        if os.path.normcase(caminho) in map(os.path.normcase, self.pastas):
            raise ValueError('Essa pasta já está na sua biblioteca.')
        self.mudar_pastas(self.pastas + [caminho])

    # ----- varredura e capas (uma thread só) -----
    def _trabalhar(self):
        while True:
            self.pedido.wait(); self.pedido.clear()
            try:
                self._varrer()
                self.lendo = False
                self._gerar_capas()
            except Exception as e:      # mantém o programa vivo; a próxima atualização tenta de novo
                print('erro na atualização:', repr(e), file=sys.stderr)
            self.lendo = False

    def _varrer(self):
        titulos, arquivos = {}, {}
        for raiz in list(self.pastas):
            base = livros.longo(raiz)
            for d, subs, nomes in os.walk(base):
                subs[:] = sorted(s for s in subs if s[0] not in '_.$')
                rel = d[len(base):].strip('\\/')
                partes = re.split(r'[\\/]', rel) if rel else []
                audio = None
                for n in sorted(nomes):
                    ext = os.path.splitext(n)[1].lower()
                    if ext not in livros.FORMATOS:
                        continue
                    caminho = os.path.join(raiz, rel, n)
                    try:
                        st = os.stat(livros.longo(caminho))
                    except OSError:
                        continue
                    if not st.st_size:
                        continue
                    if audio is None:
                        audio = any('audio' in chave(s) or 'áudio' in s.lower() for s in subs)
                    i = hashlib.md5(os.path.normcase(caminho).encode()).hexdigest()[:16]
                    autor, titulo = livros.separar_nome(n)
                    cat = partes[0] if partes else 'Sem categoria'
                    k = f'{chave(cat)}|{chave(autor)}|{chave(titulo)}'
                    t = titulos.setdefault(k, {'k': k, 't': titulo, 'a': autor, 'c': cat, 's': ' › '.join(partes[1:]), 'm': 0, 'f': []})
                    # a mesma cópia em outra pasta (ex.: backup) não vira um segundo botão
                    if any(f['e'] == ext[1:].upper() and f['n'] == st.st_size for f in t['f']):
                        continue
                    t['m'] = max(t['m'], int(st.st_mtime))
                    t['f'].append({'i': i, 'e': ext[1:].upper(), 'n': st.st_size, 'x': audio})
                    arquivos[i] = {'p': caminho, 'nuvem': bool(getattr(st, 'st_file_attributes', 0) & SO_NA_NUVEM), 'mt': st.st_mtime_ns}
        livros.marcar_series(list(titulos.values()))
        with self.trava:
            self.titulos, self.arquivos = list(titulos.values()), arquivos
            self.versao += 1

    def capa(self, i):
        return os.path.join(CAPAS, i + '.jpg')

    def _gerar_capas(self):
        """Uma capa por título. Livros que estão só na nuvem ficam para quando forem abertos."""
        fila = []
        for t in self.titulos:
            ids = [f['i'] for f in t['f']]
            if any(os.path.exists(self.capa(i)) for i in ids):
                continue
            fila += [i for i in ids if i not in self.sem_capa and not self.arquivos[i]['nuvem']][:1]
        self.capas_faltam = len(fila)
        for n in range(0, len(fila), 24):
            if self.pedido.is_set():
                break
            self._lote(fila[n:n + 24])
            self.capas_faltam = max(0, len(fila) - n - 24)
        self.capas_faltam = 0

    def _lote(self, ids):
        with tempfile.TemporaryDirectory(dir=self.temp) as tmp:
            jobs = []
            for i in ids:
                p = self.arquivos.get(i, {}).get('p')
                if not p:
                    continue
                if p.lower().endswith('.pdf'):
                    if len(p) > 250:        # a API de PDF do Windows não aceita caminho longo
                        q = os.path.join(tmp, i + '.pdf'); shutil.copyfile(livros.longo(p), q); p = q
                    jobs.append({'src': p, 'out': self.capa(i), 'tipo': 'pdf'})
                else:
                    b = livros.imagem_da_capa(p)
                    if b:
                        q = os.path.join(tmp, i)
                        with open(q, 'wb') as f:
                            f.write(b)
                        jobs.append({'src': q, 'out': self.capa(i), 'tipo': 'img'})
            if jobs:
                lista = os.path.join(tmp, 'lista.json')
                with open(lista, 'w', encoding='utf-8') as f:
                    json.dump(jobs, f)
                subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', os.path.join(AQUI, 'capas.ps1'), '-Jobs', lista],
                               capture_output=True, creationflags=OCULTO, timeout=600)
        falhas = {i for i in ids if not os.path.exists(self.capa(i))}
        self.capas_novas += len(ids) - len(falhas)
        if falhas:
            self.sem_capa |= falhas
            gravar_json('sem_capa.json', sorted(self.sem_capa))

    # ----- estante: os livros em papel -----
    def _arquivo_estante(self):
        """Fica junto dos livros, e não no perfil, para acompanhar a pasta quando ela é sincronizada com outro computador."""
        locais = [os.path.join(p, ESTANTE) for p in self.pastas]
        return next(filter(os.path.exists, locais), locais[0] if locais else None)

    def estante(self):
        p = self._arquivo_estante()
        if not p or not os.path.exists(p):
            return []
        with open(p, encoding='utf-8') as f:
            try:
                return json.load(f)
            except ValueError:
                raise ValueError(f'O arquivo da estante está danificado: {p}')

    def _gravar_estante(self, lista):
        p = self._arquivo_estante()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        gravar_json(p, lista)
        self.versao += 1

    def por_na_estante(self, d):
        t, a, c = (str(d.get(n) or '').strip()[:300] for n in 'tac')
        if not t:
            raise ValueError('Escreva o título do livro.')
        if not self.pastas:
            raise ValueError('Escolha primeiro a pasta dos seus livros.')
        with self.trava:
            novo = {'id': uuid.uuid4().hex[:12], 't': t, 'a': a, 'c': c}
            if d.get('k'):
                novo['d'] = [str(d['k'])]
            self._gravar_estante(self.estante() + [novo])

    def tirar_da_estante(self, i):
        with self.trava:
            self._gravar_estante([e for e in self.estante() if e['id'] != i])

    def com_estante(self, titulos):
        """Marca os títulos digitais que também existem em papel ('p') e acrescenta os que só existem em papel. Devolve (títulos, estante)."""
        try:
            estante = self.estante()
        except (OSError, ValueError) as e:
            print('erro na estante:', repr(e), file=sys.stderr)
            return titulos, []
        titulos, por_titulo, autores = list(titulos), collections.defaultdict(list), {}
        por_k = {t['k']: t for t in titulos}
        for t in titulos:
            por_titulo[chave(t['t'])].append(t); autores.setdefault(chave(t['a']), t['a'])
        for e in estante:
            autor = chave(e['a']); sobrenome = chave(e['a'].split()[-1]) if e['a'] else ''
            iguais = [por_k[k] for k in e.get('d', ()) if k in por_k] or \
                     [t for t in por_titulo[chave(e['t'])] if sobrenome and t['f'] and sobrenome in chave(t['a'])]
            if not iguais:
                iguais = [{'k': 'papel-' + e['id'], 't': e['t'], 'a': autores.get(autor, e['a']), 'c': e.get('c') or 'Só em papel', 's': '', 'm': 0, 'f': [],
                           'g': '', 'gn': False, 'capa': '', 'cor': e.get('cor'), 'letra': e.get('letra')}]
                titulos += iguais
            for t in iguais:
                t['p'] = t.get('p') or e['id']
                if e.get('g') and not t['g']:
                    t['g'], t['gn'] = e['g'], not e['g'].startswith('Coleção')
            e['k'] = iguais[0]['k']
        return titulos, estante

    # ----- estado do leitor -----
    def marcar(self, k, dados):
        aceitos = {'fav': bool, 'lido': bool, 'prog': float, 'pos': str, 'i': str}
        with self.trava:
            e = self.estado.setdefault(k, {})
            for n, tipo in aceitos.items():
                if n in dados:
                    e[n] = tipo(dados[n])
            if 'prog' in dados:
                e['em'] = int(time.time())
            if dados.get('zerar'):
                for n in ('prog', 'pos', 'i', 'em'):
                    e.pop(n, None)
            if not any(e.values()):
                self.estado.pop(k)
            gravar_json('estado.json', self.estado)

    # ----- abrir livro -----
    def abrir(self, i):
        with self.trava:
            if i in self.abertos:
                self.abertos.move_to_end(i)
                return self.abertos[i]
        arq = self.arquivos[i]
        p, e = arq['p'], os.path.splitext(arq['p'])[1].lower()
        if e == '.pdf':
            a = {'tipo': 'pdf'}
        elif e == '.epub':
            livro = livros.Epub(p)
            a = {'tipo': 'texto', 'capitulos': [livros.quote(c) for c in livro.capitulos()], 'sumario': livro.sumario(), '_epub': livro}
            if not a['capitulos']:
                raise livros.LivroIlegivel('Este EPUB não tem páginas para mostrar.')
        elif e in ('.cbz', '.cbr'):
            d = os.path.join(self.temp, i); os.makedirs(d, exist_ok=True)
            a = {'tipo': 'imagens', 'paginas': livros.extrair_quadrinho(p, d), '_dir': d}
            if not a['paginas']:
                raise livros.LivroIlegivel('Não encontrei imagens dentro deste quadrinho.')
        else:
            m = livros.Mobi(p)
            pagina, sumario = m.html()
            a = {'tipo': 'texto', 'capitulos': ['livro.html'], 'sumario': sumario, '_mobi': m, '_html': pagina}
        a['_trava'] = threading.Lock()
        arq['nuvem'] = False
        if not os.path.exists(self.capa(i)) and i not in self.sem_capa:
            threading.Thread(target=self._lote, args=([i],), daemon=True).start()
        with self.trava:
            self.abertos[i] = a
            while len(self.abertos) > 4:
                _, velho = self.abertos.popitem(last=False)
                if '_dir' in velho:
                    shutil.rmtree(velho['_dir'], ignore_errors=True)
        return a

    def recurso(self, i, nome):
        a = self.abrir(i)
        with a['_trava']:
            if '_epub' in a:
                return a['_epub'].recurso(nome)
            if '_mobi' in a:
                if nome == 'livro.html':
                    return 'text/html; charset=utf-8', a['_html'].encode()
                b = a['_mobi'].imagem(int(nome.removeprefix('img/')))
                if b is None:
                    raise KeyError(nome)
                return livros.tipo_imagem(b), b
            if '_dir' in a:
                with open(os.path.join(a['_dir'], f'{int(nome):05}'), 'rb') as f:
                    b = f.read()
                return livros.tipo_imagem(b), b
        raise KeyError(nome)


def escolher_pasta():
    """Janela nativa do Windows para escolher uma pasta."""
    cod = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Add-Type -AssemblyName System.Windows.Forms;"
           "$d=New-Object Windows.Forms.FolderBrowserDialog; $d.Description='Escolha a pasta dos seus livros'; $d.ShowNewFolderButton=$false;"
           "$j=New-Object Windows.Forms.Form -Property @{TopMost=$true;ShowInTaskbar=$false};"
           "if($d.ShowDialog($j) -eq 'OK'){$d.SelectedPath}")
    r = subprocess.run(['powershell', '-NoProfile', '-STA', '-Command', cod], capture_output=True, creationflags=OCULTO)
    return r.stdout.decode('utf-8-sig', 'replace').strip()


class Atualizacao:
    """Procura uma versão nova nas publicações do GitHub. Só vale para o programa instalado."""
    nova = None         # {'versao', 'url', 'sha256'}
    curl = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'curl.exe')

    @staticmethod
    def numeros(v):
        m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', v)
        return tuple(map(int, m.groups())) if m else (0,)

    @classmethod
    def baixar(cls, url, destino='-', limite=30):
        return subprocess.run([cls.curl, '-fsSL', '--proto', '=https', '--max-time', str(limite), '-o', destino, url],
                              capture_output=True, creationflags=OCULTO, check=True).stdout

    @classmethod
    def procurar(cls):
        try:
            d = json.loads(cls.baixar(f'https://api.github.com/repos/{REPOSITORIO}/releases/latest'))
            a = next(a for a in d['assets'] if a['name'].endswith('.exe'))
            if cls.numeros(d['tag_name']) > cls.numeros(VERSAO) and a['digest'].startswith('sha256:') \
                    and a['browser_download_url'].startswith(f'https://github.com/{REPOSITORIO}/releases/download/'):
                cls.nova = {'versao': d['tag_name'].lstrip('v'), 'url': a['browser_download_url'], 'sha256': a['digest'][7:]}
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, StopIteration):
            pass        # sem internet ou sem publicação: tenta na próxima vez que abrir

    @classmethod
    def instalar(cls):
        if not cls.nova:
            raise ValueError('Você já está na versão mais nova.')
        p = os.path.join(DADOS, 'atualizacao.exe')
        try:
            cls.baixar(cls.nova['url'], p, 600)
        except (OSError, subprocess.SubprocessError):
            raise ValueError('Não consegui baixar a atualização. Confira a internet e tente de novo.')
        with open(p, 'rb') as f:
            if hashlib.sha256(f.read()).hexdigest() != cls.nova['sha256']:
                raise ValueError('A atualização chegou incompleta. Tente de novo.')
        subprocess.Popen([p, '/atualizar', '/pasta=' + AQUI], cwd=DADOS)      # ele encerra este programa, troca os arquivos e o reabre


# O conteúdo dos livros não é confiável: nada de scripts nem de acesso à internet.
CSP_LIVRO = "default-src 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; media-src 'self'"
CSP_APP = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-src 'self'; object-src 'none'; base-uri 'none'"
BIB, ULTIMO_SINAL = None, time.time()


class Pedido(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def enviar(self, dados, tipo='application/json; charset=utf-8', codigo=200, extra=()):
        if not isinstance(dados, bytes):
            dados = json.dumps(dados, ensure_ascii=False).encode()
        self.send_response(codigo)
        for n, v in (('Content-Type', tipo), ('Content-Length', str(len(dados))), ('X-Content-Type-Options', 'nosniff'),
                     ('Referrer-Policy', 'no-referrer'), *(extra or (('Cache-Control', 'no-store'),))):
            self.send_header(n, v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(dados)

    def permitido(self):
        """Recusa nomes de host estranhos: impede que um site use DNS para se passar por este servidor."""
        return self.headers.get('Host', '') in (f'127.0.0.1:{PORTA}', f'localhost:{PORTA}')

    def rodar(self, f):
        global ULTIMO_SINAL
        ULTIMO_SINAL = time.time()
        if not self.permitido():
            self.close_connection = True
            return self.enviar({'erro': 'Acesso negado.'}, codigo=403)
        try:
            f()
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except livros.LivroIlegivel as e:
            self.enviar({'erro': str(e)}, codigo=422)
        except (KeyError, IndexError, FileNotFoundError):
            self.enviar({'erro': 'Não encontrei este livro. Ele pode ter sido movido; atualize a biblioteca.'}, codigo=404)
        except ValueError as e:
            self.enviar({'erro': str(e)}, codigo=400)
        except Exception as e:
            print('erro:', self.path, repr(e), file=sys.stderr)
            self.enviar({'erro': 'Não consegui ler este arquivo. Ele pode estar danificado ou ainda não ter sido baixado da nuvem.'}, codigo=500)

    def do_GET(self):
        self.rodar(self.get)

    do_HEAD = do_GET

    def do_POST(self):
        self.rodar(self.post)

    def get(self):
        partes = [unquote(p) for p in urlsplit(self.path).path.split('/')[1:]]
        if partes[0] == 'api':
            return self.enviar(self.dados(partes[1]))
        if partes[0] == 'capa':
            if not re.fullmatch(r'[0-9a-f]{16}', partes[1]):
                raise KeyError(partes[1])
            with open(BIB.capa(partes[1]), 'rb') as f:
                return self.enviar(f.read(), 'image/jpeg', extra=(('Cache-Control', 'max-age=604800'),))
        if partes[0] == 'lombada':
            if not re.fullmatch(r'\w{1,40}', partes[1]) or not BIB.pastas:
                raise KeyError(partes[1])
            with open(os.path.join(os.path.dirname(BIB._arquivo_estante()), 'lombadas', partes[1] + '.jpg'), 'rb') as f:
                return self.enviar(f.read(), 'image/jpeg', extra=(('Cache-Control', 'no-cache'),))
        if partes[0] == 'livro':
            i, acao = partes[1], partes[2]
            if acao == 'info':
                return self.enviar({k: v for k, v in BIB.abrir(i).items() if k[0] != '_'})
            if acao == 'arquivo':
                return self.arquivo(BIB.arquivos[i]['p'])
            tipo, dados = BIB.recurso(i, '/'.join(partes[3:]))
            return self.enviar(dados, tipo, extra=(('Content-Security-Policy', CSP_LIVRO), ('Cache-Control', 'no-cache')))
        nome = partes[0] or 'index.html'
        if nome not in os.listdir(os.path.join(AQUI, 'web')):
            raise KeyError(nome)
        with open(os.path.join(AQUI, 'web', nome), 'rb') as f:
            tipo = {'.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html', '.svg': 'image/svg+xml'}[os.path.splitext(nome)[1]]
            self.enviar(f.read(), tipo + '; charset=utf-8', extra=(('Content-Security-Policy', CSP_APP), ('Cache-Control', 'no-cache')))

    def dados(self, nome):
        s = {'versao': BIB.versao, 'lendo': BIB.lendo, 'capasNovas': BIB.capas_novas, 'capasFaltam': BIB.capas_faltam,
             'programa': VERSAO, 'nova': Atualizacao.nova and Atualizacao.nova['versao']}
        if nome == 'status':
            return s
        if nome != 'livros':
            raise KeyError(nome)
        com = {n[:16] for n in os.listdir(CAPAS)}
        tit = [{**t, 'capa': next((f['i'] for f in t['f'] if f['i'] in com), '')} for t in BIB.titulos]
        tit, estante = BIB.com_estante(tit)
        return {**s, 'pastas': BIB.pastas, 'titulos': tit, 'estante': estante, 'estado': BIB.estado}

    def arquivo(self, p):
        """Envia o arquivo aceitando pedidos de trecho, que o leitor de PDF usa em arquivos grandes."""
        with open(livros.longo(p), 'rb') as f:
            tam = os.fstat(f.fileno()).st_size
            ini, fim = 0, tam - 1
            m = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range', ''))
            if m and (m[1] or m[2]):
                ini, fim = (int(m[1]), min(int(m[2] or fim), fim)) if m[1] else (max(0, tam - int(m[2])), fim)
                if ini > fim:
                    return self.enviar(b'', codigo=416, extra=(('Content-Range', f'bytes */{tam}'),))
            self.send_response(206 if m else 200)
            self.send_header('Content-Type', mimetypes.guess_type(p)[0] or 'application/octet-stream')
            self.send_header('Content-Length', str(fim - ini + 1)); self.send_header('Accept-Ranges', 'bytes')
            if m:
                self.send_header('Content-Range', f'bytes {ini}-{fim}/{tam}')
            self.end_headers()
            if self.command == 'HEAD':
                return
            f.seek(ini); falta = fim - ini + 1
            while falta and (b := f.read(min(1 << 18, falta))):
                self.wfile.write(b); falta -= len(b)

    def post(self):
        corpo = self.rfile.read(min(int(self.headers.get('Content-Length', 0)), 1 << 16))
        # um site não consegue mandar este cabeçalho sem permissão do navegador
        if self.headers.get('X-Biblioteca') != '1':
            self.close_connection = True
            return self.enviar({'erro': 'Acesso negado.'}, codigo=403)
        d = json.loads(corpo or b'{}'); acao = self.path.removeprefix('/api/')
        if acao == 'escolher':
            p = escolher_pasta()
            if p:
                BIB.adicionar(p)
        elif acao == 'adicionar':
            BIB.adicionar(d['caminho'])
        elif acao == 'remover':
            BIB.mudar_pastas([p for p in BIB.pastas if p != d['caminho']])
        elif acao == 'atualizar':
            BIB.lendo = True; BIB.pedido.set()
        elif acao == 'instalar':
            Atualizacao.instalar()
        elif acao == 'estante':
            BIB.tirar_da_estante(d['tirar']) if 'tirar' in d else BIB.por_na_estante(d)
        elif acao == 'estado':
            BIB.marcar(d['k'], d)
        elif acao in ('mostrar', 'abrir'):
            p = os.path.normpath(BIB.arquivos[d['i']]['p'])
            if not os.path.exists(livros.longo(p)):
                raise FileNotFoundError(p)
            if acao == 'abrir':
                try:
                    os.startfile(p)
                except OSError:
                    raise ValueError('Nenhum programa deste computador abre esse formato.')
            else:
                subprocess.Popen(f'explorer /select,"{p}"')
        else:
            raise KeyError(acao)
        self.enviar({'ok': True})


def abrir_janela(url):
    """Janela própria (sem abas) no Edge ou Chrome; senão, o navegador padrão."""
    for base in filter(None, map(os.environ.get, ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA'))):
        for exe in (r'Microsoft\Edge\Application\msedge.exe', r'Google\Chrome\Application\chrome.exe'):
            if os.path.exists(os.path.join(base, exe)):
                return subprocess.Popen([os.path.join(base, exe), f'--app={url}', '--window-size=1280,860'])
    webbrowser.open(url)


def main():
    global BIB
    url = f'http://127.0.0.1:{PORTA}/'
    fica = '--sem-janela' in sys.argv           # não abre janela e não se encerra sozinho
    janela = not fica and '--continuar' not in sys.argv     # --continuar: a janela de antes da atualização ainda está aberta
    try:
        with urlopen(url + 'api/status', timeout=2) as r:       # já está aberto: só mostra outra janela
            json.load(r)['versao']
        return abrir_janela(url) if janela else None
    except (URLError, OSError, ValueError, KeyError):
        pass
    os.makedirs(DADOS, exist_ok=True)
    servidor = ThreadingHTTPServer(('127.0.0.1', PORTA), Pedido)
    BIB = Biblioteca()
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    if INSTALADO:
        threading.Thread(target=Atualizacao.procurar, daemon=True).start()
    if janela:
        abrir_janela(url)
    try:
        parado = 0
        while fica or parado < ESPERA_FECHAR:
            sinal = ULTIMO_SINAL
            time.sleep(2)       # conta o tempo acordado: o PC suspenso não encerra o programa
            parado = parado + 2 if sinal == ULTIMO_SINAL else 0
    except KeyboardInterrupt:
        pass
    shutil.rmtree(BIB.temp, ignore_errors=True)


if __name__ == '__main__':
    if sys.stderr is None:      # pythonw não tem console: guarda os erros num arquivo
        os.makedirs(DADOS, exist_ok=True)
        sys.stdout = sys.stderr = open(os.path.join(DADOS, 'erros.log'), 'w', encoding='utf-8', buffering=1)
    main()
