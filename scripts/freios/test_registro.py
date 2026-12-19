import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.freios import dados, grafo, registro


class TesteDoRegistro(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.registro = registro.Registro(self.pasta.name)

    def aprovacao(self, chave="k"):
        return {"chave": chave, "dados": dados.Dados({"a"}, set(), set(), []).para_json(), "duracao": 1.0}

    def test_le_o_que_foi_gravado_so_para_o_mesmo_modulo_e_ambiente(self):
        self.registro.gravar_aprovado("m.py", "amb1", self.aprovacao())
        self.assertEqual(self.registro.ler("m.py", "amb1")["chave"], "k")
        self.assertIsNone(self.registro.ler("m.py", "amb2"))
        self.assertIsNone(self.registro.ler("n.py", "amb1"))

    def test_nova_aprovacao_substitui_a_antiga(self):
        self.registro.gravar_aprovado("m.py", "amb", self.aprovacao("k1"))
        self.registro.gravar_aprovado("m.py", "amb", self.aprovacao("k2"))
        self.assertEqual(self.registro.ler("m.py", "amb")["chave"], "k2")

    def test_arquivo_corrompido_vale_como_sem_registro(self):
        self.registro.gravar_aprovado("m.py", "amb", self.aprovacao())
        for arquivo in Path(self.pasta.name, "testes").glob("*.json"):
            arquivo.write_text("{não é json")
        self.assertIsNone(self.registro.ler("m.py", "amb"))

    def test_registro_que_diz_ser_de_outro_modulo_nao_vale(self):
        self.registro.gravar_aprovado("m.py", "amb", self.aprovacao())
        for arquivo in Path(self.pasta.name, "testes").glob("*.json"):
            arquivo.write_text(arquivo.read_text().replace('"m.py"', '"outro.py"'))
        self.assertIsNone(self.registro.ler("m.py", "amb"))

    def test_pasta_padrao_segue_a_variavel_de_ambiente(self):
        with mock.patch.dict("os.environ", {registro.VARIAVEL_DA_PASTA: "/x/y"}):
            self.assertEqual(registro.pasta_padrao(), Path("/x/y"))

    def test_nao_deixa_temporarios_para_tras(self):
        self.registro.gravar_aprovado("m.py", "amb", self.aprovacao())
        self.assertEqual(list(Path(self.pasta.name).rglob("*.tmp")), [])


class TesteDaMemoriaEmDisco(unittest.TestCase):
    def test_guarda_em_disco_e_reabre(self):
        with tempfile.TemporaryDirectory() as pasta:
            memoria = registro.MemoriaDeAnalises(pasta)
            analise = grafo.analisar("a.py", "import os\n")
            memoria.guardar("sha", analise)
            memoria.salvar()
            self.assertEqual(registro.MemoriaDeAnalises(pasta).obter("sha"), analise)
            self.assertIsNone(registro.MemoriaDeAnalises(pasta).obter("outro"))

    def test_arquivo_corrompido_comeca_vazio(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "analises.json").write_text("lixo")
            self.assertIsNone(registro.MemoriaDeAnalises(pasta).obter("sha"))


if __name__ == "__main__":
    unittest.main()
