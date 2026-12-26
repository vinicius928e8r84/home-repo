import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from scripts.freios import partes
from scripts.freios.contexto import carregar_json

RAIZ = Path(__file__).resolve().parents[2]
QUANTAS = 4


def ids(testes):
    return Counter(teste.id() for teste in testes)


class ASomaDasPartes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        carregador = unittest.TestLoader()
        cls.todos = list(partes.achatar(carregador.discover(str(RAIZ))))
        cls.medidas = carregar_json("rapidos.json")
        cls.fatias = [partes.da_parte(cls.todos, cls.medidas, n, QUANTAS) for n in range(1, QUANTAS + 1)]

    def test_a_soma_roda_exatamente_os_testes_do_discover_sem_faltar_nem_repetir(self):
        self.assertGreater(len(self.todos), 1000)
        self.assertEqual(sum((ids(f) for f in self.fatias), Counter()), ids(self.todos))

    def test_um_modulo_nunca_se_divide_entre_duas_partes(self):
        modulos = [{partes.modulo(t) for t in f} for f in self.fatias]
        self.assertEqual(sum(map(len, modulos)), len(set().union(*modulos)))

    def test_cada_parte_mantem_a_ordem_do_discover(self):
        posicao = {id(t): i for i, t in enumerate(self.todos)}
        for fatia in self.fatias:
            ordem = [posicao[id(t)] for t in fatia]
            self.assertEqual(ordem, sorted(ordem))

    def test_nenhuma_parte_passa_de_um_terco_do_tempo(self):
        pesos = partes.pesos(self.todos, self.medidas)
        for fatia in self.fatias:
            self.assertLess(sum(pesos[m] for m in {partes.modulo(t) for t in fatia}), sum(pesos.values()) / 3)


class OComando(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)

    def modulo(self, nome, corpo):
        (self.pasta / f"test_{nome}.py").write_text(f"import unittest\nclass T(unittest.TestCase):\n    def test_{nome}(self):\n        {corpo}\n", encoding="utf-8")

    def rodar(self, parte):
        ambiente = {**os.environ, "PARTE": parte, "PYTHONPATH": str(RAIZ)}
        return subprocess.run([sys.executable, "-m", "unittest", "scripts.freios.partes"], cwd=self.pasta, env=ambiente,
                              capture_output=True, text=True, encoding="utf-8", check=False)

    def codigos(self):
        return [int(self.rodar(f"{n}/2").returncode != 0) for n in (1, 2)]

    def test_passa_quando_tudo_passa(self):
        self.modulo("a", "pass")
        self.modulo("b", "pass")
        self.assertEqual(self.codigos(), [0, 0])

    def test_so_a_parte_do_teste_quebrado_falha(self):
        self.modulo("a", "pass")
        self.modulo("b", "self.fail()")
        self.assertEqual(sorted(self.codigos()), [0, 1])

    def test_modulo_que_nao_carrega_derruba_todas_as_partes(self):
        self.modulo("a", "pass")
        self.modulo("b", "pass")
        (self.pasta / "test_c.py").write_text("import nao_existe\n", encoding="utf-8")
        self.assertEqual(self.codigos(), [1, 1])

    def test_parte_vazia_nao_passa(self):
        self.modulo("a", "pass")
        self.assertEqual(self.codigos(), [0, 1])

    def test_parte_mal_escrita_nao_passa(self):
        self.modulo("a", "pass")
        for parte in ("", "0/4", "5/4", "x/4", "4"):
            with self.subTest(parte=parte):
                resposta = self.rodar(parte)
                self.assertNotEqual(resposta.returncode, 0)
                self.assertIn("use qual/quantas", resposta.stderr)

    def test_quem_roda_e_o_unittest_como_no_discover(self):
        self.modulo("a", "import sys; self.assertEqual(sys.modules['__main__'].__package__, 'unittest')")
        self.assertEqual(self.rodar("1/1").returncode, 0)


if __name__ == "__main__":
    unittest.main()
