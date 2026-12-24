"""Gera o instalador: python instalador/construir.py            (só gera)
                     python instalador/construir.py --publicar  (gera e publica a versão no GitHub; precisa do gh)
Leva junto uma cópia enxuta do Python desta máquina, então quem instala não precisa ter Python."""
import compileall, os, re, shutil, subprocess, sys, tempfile, zipfile

AQUI = os.path.dirname(os.path.abspath(__file__)); RAIZ = os.path.dirname(AQUI); SAIDA = os.path.join(AQUI, 'saida')
CSC = os.path.join(os.environ['SystemRoot'], r'Microsoft.NET\Framework64\v4.0.30319\csc.exe')
PY = sys.base_prefix; VER = '%d%d' % sys.version_info[:2]
FORA = {'test', 'tkinter', 'idlelib', 'ensurepip', 'site-packages', 'turtledemo', 'pydoc_data', 'venv', '__pycache__', '__phello__', 'sqlite3', 'asyncio', 'multiprocessing', 'ctypes', 'unittest', '_pyrepl'}
DLLS = ['_socket.pyd', 'select.pyd', 'unicodedata.pyd', 'pyexpat.pyd', '_elementtree.pyd', '_bz2.pyd', '_lzma.pyd', '_queue.pyd', 'zlib1.dll']
versao = re.search(r"^VERSAO = '([\d.]+)'", open(os.path.join(RAIZ, 'biblioteca.py'), encoding='utf-8').read(), re.M)[1]


def csc(destino, *extra):
    r = subprocess.run([CSC, '/nologo', '/target:winexe', '/optimize', '/codepage:65001', '/out:' + destino, '/win32icon:' + os.path.join(AQUI, 'icone.ico'),
                        '/r:System.Windows.Forms.dll', '/r:System.Drawing.dll', '/r:Microsoft.CSharp.dll', '/r:System.IO.Compression.dll', '/r:System.IO.Compression.FileSystem.dll',
                        *extra, os.path.join(AQUI, 'Instalador.cs')], capture_output=True)
    if r.returncode:
        sys.exit(r.stdout.decode('cp850', 'replace'))


def construir():
    os.makedirs(SAIDA, exist_ok=True)
    final = os.path.join(SAIDA, 'Instalar-Minha-Biblioteca.exe')
    with tempfile.TemporaryDirectory() as t:
        lib = os.path.join(t, 'Lib')
        shutil.copytree(os.path.join(PY, 'Lib'), lib, ignore=lambda d, nomes: [n for n in nomes if n in FORA])
        compileall.compile_dir(lib, quiet=1, legacy=True, ddir='Lib')
        padrao = os.path.join(t, 'padrao.zip')
        with zipfile.ZipFile(padrao, 'w') as z:         # sem compactar: abre mais rápido, e o pacote de fora compacta
            for d, _, fs in os.walk(lib):
                for f in fs:
                    if f.endswith('.pyc'):
                        z.write(os.path.join(d, f), os.path.relpath(os.path.join(d, f), lib))
        desinst = os.path.join(t, 'Desinstalar.exe'); csc(desinst)
        pacote = os.path.join(t, 'pacote.zip')
        with zipfile.ZipFile(pacote, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for n in ('biblioteca.py', 'livros.py', 'capas.ps1'):
                z.write(os.path.join(RAIZ, n), n)
            for n in os.listdir(os.path.join(RAIZ, 'web')):
                z.write(os.path.join(RAIZ, 'web', n), 'web/' + n)
            z.write(os.path.join(AQUI, 'icone.ico'), 'icone.ico'); z.write(desinst, 'Desinstalar.exe'); z.writestr('versao.txt', versao)
            z.write(padrao, f'python/python{VER}.zip')
            z.writestr(f'python/python{VER}._pth', f'python{VER}.zip\n.\n..\n')
            z.write(os.path.join(PY, 'LICENSE.txt'), 'python/LICENSE.txt')
            for n in ('pythonw.exe', f'python{VER}.dll', 'python3.dll', 'vcruntime140.dll', 'vcruntime140_1.dll'):
                z.write(os.path.join(PY, n), 'python/' + n)
            for n in DLLS:
                if os.path.exists(os.path.join(PY, 'DLLs', n)):
                    z.write(os.path.join(PY, 'DLLs', n), 'python/' + n)
        csc(final, f'/resource:{pacote},pacote.zip')
    print(f'versão {versao}: {final} ({os.path.getsize(final) / 1e6:.1f} MB)')
    return final


if __name__ == '__main__':
    exe = construir()
    if '--publicar' in sys.argv:
        sujo = subprocess.run(['git', 'status', '--porcelain'], cwd=RAIZ, capture_output=True, text=True).stdout.strip()
        if sujo:
            sys.exit('Faça o commit e o push antes de publicar:\n' + sujo)
        subprocess.run(['gh', 'release', 'create', 'v' + versao, exe, '--title', 'Versão ' + versao, '--generate-notes', '--target', 'main'], cwd=RAIZ, check=True)
