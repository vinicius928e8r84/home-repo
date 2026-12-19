import tempfile
import unittest
from pathlib import Path

from scripts.freios import rapido
from scripts.freios.apoio_de_teste import RepositorioTemporario


def rastreado():
    try:
        with open("/proc/self/status", encoding="utf-8") as arquivo:
            return any(l.startswith("TracerPid:") and l.split()[1] != "0" for l in arquivo)
    except OSError:
        return False


SO_SEM_RASTREADOR = unittest.skipIf(rastreado(), "o strace não roda dentro de outro strace; este teste roda no --tudo")

TESTE_DO_MEIO = (
    "import unittest\n\nfrom pkg import meio\n\n\nclass T(unittest.TestCase):\n"
    "    def test_dobro(self):\n        self.assertEqual(meio.dobro(), 2)\n"
)
TESTE_DE_DADOS = (
    "import unittest\nfrom pathlib import Path\n\n\nclass T(unittest.TestCase):\n"
    "    def test_dado(self):\n        self.assertEqual(Path(__file__).with_name('dad' + 'os.txt').read_text(), 'ok\\n')\n"
)
TESTE_SIMPLES = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_um(self):\n        self.assertTrue(True)\n"
ARQUIVOS = {
    "pkg/__init__.py": "",
    "pkg/folha.py": "def valor():\n    return 1\n",
    "pkg/meio.py": "from pkg import folha\n\n\ndef dobro():\n    return folha.valor() * 2\n",
    "pkg/test_meio.py": TESTE_DO_MEIO,
    "pkg/test_dados.py": TESTE_DE_DADOS,
    "pkg/dados.txt": "ok\n",
    "pkg/test_outro.py": TESTE_SIMPLES,
}


class RepositorioComCache:
    def __init__(self, arquivos=None):
        self.repo = RepositorioTemporario()
        self.pasta_do_cache = tempfile.TemporaryDirectory()
        self.raiz = self.repo.raiz
        for caminho, conteudo in (arquivos or ARQUIVOS).items():
            self.repo.adicionar(caminho, conteudo)

    def escrever(self, caminho, conteudo):
        self.repo.escrever(caminho, conteudo)

    def rodar(self, versoes=None, **opcoes):
        padrao = {"pasta": self.pasta_do_cache.name, "paralelo": 4, "limite": 120}
        relatorio, decisoes = rapido.executar(str(self.raiz), {**padrao, **opcoes}, versoes)
        return Rodada(relatorio, decisoes)

    def limpar(self):
        self.repo.limpar()
        self.pasta_do_cache.cleanup()

    def registros(self):
        return sorted(Path(self.pasta_do_cache.name, "testes").glob("*.json"))


class Rodada:
    def __init__(self, relatorio, decisoes):
        self.relatorio = relatorio
        self.decisoes = decisoes
        self.rodados = {Path(m).name for m in relatorio.rodados}
        self.do_cache = {Path(m).name for m in relatorio.do_cache}
        self.falhas = {Path(f.modulo).name: f for f in relatorio.falhas}
