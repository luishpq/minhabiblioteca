"""Teste rápido, sem livros reais: python teste.py"""
import io, json, os, struct, subprocess, sys, tempfile, time, zipfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import livros

assert livros.separar_nome('ORWELL, George - A Revolução.epub') == ('George Orwell', 'A Revolução')
assert livros.separar_nome('Apostila de Teste.pdf') == ('', 'Apostila de Teste')
assert livros.separar_nome('59 - Quadrinho.cbz') == ('', '59 - Quadrinho')
assert livros.palmdoc(b'abc\x80\x1b') == b'abcabcabc'[:3] + b'abcabc'
assert livros.volume('Harry Potter 03 - A Pedra') == ('Harry Potter', 3) and livros.volume('Curso de Cálculo - Volume 2') == ('Curso de Cálculo', 2)
assert not any(map(livros.volume, ('Foucault em 90 Minutos', '1984', '5 Saladas', 'Finanças 10ed', 'O 5º centenário', 'Capital 2.0', 'c004 - Alice')))
_t = [dict(t=t, a=a, c='C', s=s) for t, a, s in (('Saga', 'X', ''), ('Saga 2', 'X', ''), ('Saga', 'Outro', ''), ('Solto 3', 'X', ''), ('Fome', 'Z', 'Trilogia'), ('Luz', 'Z', 'Trilogia'),
                                                 ('c01 - M', '', 'Mangá'), ('c02 - M', '', 'Mangá'), ('c03 - M', '', 'Mangá'), ('Um', 'A', 'Vários'), ('Dois', 'B', 'Vários'))]
livros.marcar_series(_t)
assert [t['g'] for t in _t] == ['Saga', 'Saga', '', '', 'Trilogia', 'Trilogia', 'Mangá', 'Mangá', 'Mangá', '', ''], _t
assert [t['gn'] for t in _t][::4] == [False, False, True] and _t[6]['gn'], _t
# HUFF/CDIC mínimo: códigos de 8 bits, trecho = 255 - byte; o trecho 1 é ele próprio comprimido (aponta para o 0)
_tab = struct.pack('>256I', *[8 | 128 | 255 << 8] * 256) + struct.pack('>64I', *[0] * 64)
_frases = [struct.pack('>H', 0x8002) + b'oi', struct.pack('>H', 2) + b'\xff\xff'] + [struct.pack('>H', 0x8001) + b'.'] * 254
_pos = [512 + sum(map(len, _frases[:i])) for i in range(256)]
_huff = livros.Huff(b'HUFF' + bytes(4) + struct.pack('>II', 16, 16 + 1024) + _tab,
                    [b'CDIC' + bytes(4) + struct.pack('>II', 256, 8) + struct.pack('>256H', *_pos) + b''.join(_frases)])
assert _huff.abrir(b'\xff\xfe\xfd\xff\xff') == b'oioioi.oioi'

raiz, dados, porta = tempfile.mkdtemp(), tempfile.mkdtemp(), '8799'
os.makedirs(os.path.join(raiz, 'Ficção', 'Clássicos')); os.makedirs(os.path.join(raiz, '_Oculta'))
epub = io.BytesIO()
with zipfile.ZipFile(epub, 'w') as z:
    z.writestr('META-INF/container.xml', '<container><rootfiles><rootfile full-path="o/c.opf"/></rootfiles></container>')
    z.writestr('o/c.opf', '<package><manifest><item id="a" href="um%20cap.html" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="a"/></spine></package>')
    z.writestr('o/um cap.html', '<html><body><p>Olá<br></p><script>1</script></body></html>')
open(os.path.join(raiz, 'Ficção', 'Clássicos', 'AUTORA, Ana - Um Livro.epub'), 'wb').write(epub.getvalue())
open(os.path.join(raiz, 'Deslocado.epub'), 'wb').write(b'\xef\xbb\xbf' + epub.getvalue()[:-3])
assert len(livros.Epub(os.path.join(raiz, 'Deslocado.epub')).capitulos()) == 1
open(os.path.join(raiz, 'Ficção', 'Quebrado.mobi'), 'wb').write(b'nada')
open(os.path.join(raiz, '_Oculta', 'Segredo.pdf'), 'wb').write(b'%PDF')
json.dump({'pastas': [raiz]}, open(os.path.join(dados, 'config.json'), 'w'))
p = subprocess.Popen([sys.executable, 'biblioteca.py', '--sem-janela'], env={**os.environ, 'BIBLIOTECA_DADOS': dados, 'BIBLIOTECA_PORTA': porta}, cwd=os.path.dirname(os.path.abspath(__file__)))
U = f'http://127.0.0.1:{porta}'


def pede(c, corpo=None, **cab):
    try:
        with urlopen(Request(U + c, corpo, cab), timeout=10) as r:
            return r.status, r.read(), r.headers
    except HTTPError as e:
        return e.code, e.read(), e.headers


try:
    for _ in range(50):
        try:
            d = json.loads(pede('/api/livros')[1])
            if d['versao']:
                break
        except OSError:
            pass
        time.sleep(.2)
    tit = {t['t']: t for t in d['titulos']}
    assert set(tit) == {'Um Livro', 'Quebrado', 'Deslocado'}, tit
    um = tit['Um Livro']; i = um['f'][0]['i']
    assert (um['a'], um['c'], um['s']) == ('Ana Autora', 'Ficção', 'Clássicos')
    info = json.loads(pede(f'/livro/{i}/info')[1]); assert info['capitulos'] == ['o/um%20cap.html']
    s, b, cab = pede(f'/livro/{i}/r/o/um%20cap.html')
    assert s == 200 and 'Olá'.encode() in b and "default-src 'none'" in cab['Content-Security-Policy']
    assert pede(f"/livro/{tit['Quebrado']['f'][0]['i']}/info")[0] == 422
    s, b, cab = pede(f'/livro/{i}/arquivo', Range='bytes=0-1'); assert (s, b) == (206, b'PK')
    # segurança: outro site, outro host e caminhos fora da pasta web
    assert pede('/api/estado', b'{"k":"x","fav":true}')[0] == 403
    assert pede('/api/livros', Host='site.com')[0] == 403
    assert pede('/..%2fbiblioteca.py')[0] == 404 and pede('/capa/..%2f..%2fconfig')[0] == 404
    assert pede('/api/estado', json.dumps({'k': um['k'], 'fav': True}).encode(), **{'X-Biblioteca': '1'})[0] == 200
    assert json.load(open(os.path.join(dados, 'estado.json'), encoding='utf-8'))[um['k']] == {'fav': True}
    assert pede('/')[0] == 200
    print('tudo certo')
finally:
    p.kill()
