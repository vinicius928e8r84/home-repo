import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import votar, votar_cego, votar_mutantes, votar_regras

DE_24_12 = {
    "explicacao": {"A": "roteiro-unico", "B": "claude-fable-5-2", "C": "gpt-6.3-astra"},
    "demonstracao": {"A": "gpt-6.3-astra", "B": "roteiro-unico", "C": "claude-fable-5-2"},
    "virada": {"A": "claude-fable-5-2", "B": "gpt-6.3-astra", "C": "roteiro-unico"},
}
NO_GABARITO = ["roteiro-unico", "claude-fable-5-2", "gpt-6.3-astra"]
ESPERADOS = ["claude-opus-5-6", "gemini-4-neon-medium", "gemini-helium-medium"]


class Pagina:
    def __init__(self, nomes=None, texto=None, visivel=True, opcoes=("A", "B", "C")):
        self.bruto = nomes if nomes is None or isinstance(nomes, str) else json.dumps(nomes)
        self.texto = " e ".join(nomes or []) if texto is None else texto
        self.visivel, self.opcoes = visivel, opcoes

    def atributos_de(self, atributo):
        return None if self.bruto is None or atributo != votar_cego.CONCORRENTES else {atributo: self.bruto}

    def visivel_e_texto(self, _):
        return self.visivel, self.texto

    def valores(self, _):
        return list(self.opcoes)

    def contar(self, _):
        return 0


class TesteCego(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.gabarito = os.path.join(pasta.name, "gabarito.json")
        self.gravar(DE_24_12)

    def gravar(self, dados):
        with open(self.gabarito, "w", encoding="utf-8") as saida:
            saida.write(dados if isinstance(dados, str) else json.dumps(dados))

    def conferir(self, pagina):
        return votar_cego.conferir(pagina, self.gabarito)

    def test_caso_de_24_12_concorrentes_esperados_fora_do_gabarito(self):
        faltas, _ = self.conferir(Pagina(NO_GABARITO + ESPERADOS))
        self.assertEqual(len(faltas), 1)
        for nome in ESPERADOS:
            self.assertIn(nome, faltas[0])
        self.assertNotIn("claude-fable-5-2", faltas[0])

    def test_lista_igual_ao_gabarito_passa_e_da_os_nomes_para_o_aviso(self):
        faltas, avisos = self.conferir(Pagina(NO_GABARITO))
        self.assertEqual(faltas, [])
        for nome in NO_GABARITO:
            self.assertIn(nome, avisos[0])

    def test_quem_esta_no_gabarito_e_nao_foi_declarado_reprova(self):
        faltas, _ = self.conferir(Pagina(NO_GABARITO[:2]))
        self.assertIn("gpt-6.3-astra", faltas[0])

    def test_concorrente_que_nao_esta_em_todos_os_trechos_passa(self):
        self.gravar({"1": {"X": "neon", "Y": "helium"}, "2": {"X": "helium", "Y": "opus"}})
        self.assertEqual(self.conferir(Pagina(["neon", "helium", "opus"]))[0], [])

    def test_nome_so_no_atributo_ou_escondido_reprova(self):
        for pagina in (Pagina(NO_GABARITO, texto="Três versões"), Pagina(NO_GABARITO, visivel=False)):
            self.assertIn("não lê na página", self.conferir(pagina)[0][0])

    def test_gabarito_sem_a_lista_na_pagina_reprova(self):
        for nomes in (None, "", "Neon", "[]", '["Neon"]', '["Neon", "Neon"]', '["Neon", " "]', "{}"):
            with self.subTest(nomes=nomes):
                self.assertIn("sem a lista", self.conferir(Pagina(nomes, texto=""))[0][0])

    def test_lista_na_pagina_sem_o_gabarito_reprova(self):
        self.assertIn("--gabarito", votar_cego.conferir(Pagina(NO_GABARITO))[0][0])

    def test_gabarito_ilegivel_reprova(self):
        for dados in ("{", "[]", "{}", '{"a": "b"}', '{"a": {}}', '{"a": {"A": 1}}'):
            with self.subTest(dados=dados):
                self.gravar(dados)
                self.assertIn("não entendi o gabarito", self.conferir(Pagina(NO_GABARITO))[0][0])

    def test_voto_que_nao_e_cego_nunca_reprova(self):
        for opcoes in (("sim", "nao"), ("A", "B", "iguais"), ("adotar", "testar"), ("Neon", "Opus"), ()):
            with self.subTest(opcoes=opcoes):
                self.assertEqual(votar_cego.conferir(Pagina(opcoes=opcoes))[0], [])

    def test_so_letras_sem_declarar_nada_avisa(self):
        for opcoes in (("A", "B", "iguais"), ("Versão A", "Versão B", "Tanto faz"), ("X", "Y"), ("1", "2"), ("Roteiro 1", "Roteiro 2")):
            with self.subTest(opcoes=opcoes):
                self.assertIn("--gabarito", votar_cego.conferir(Pagina(opcoes=opcoes))[1][0])
        for opcoes in (("fazer", "depois", "nao"), ("enviado",), ("A", "atual")):
            with self.subTest(opcoes=opcoes):
                self.assertEqual(votar_cego.conferir(Pagina(opcoes=opcoes))[1], [])


class NoComando(unittest.TestCase):
    def test_a_falta_do_cego_reprova_a_pagina_e_o_nome_sai_no_relatorio(self):
        pagina = Pagina(["Fable 5.2", "Astra", "Neon", "Opus 5.6"])
        bom = {"itens": 2, "votos": 2, "problemas": [], "escritas_barradas": []}
        with mock.patch.object(votar_regras, "percorrer", lambda alvo: dict(bom)):
            resultado = votar.percorrer(pagina, gabarito=votar_mutantes.GABARITO_DO_CEGO)
        texto = votar.relatorio("x", resultado)
        self.assertIn("reprovado: concorrente combinado que não está no gabarito: Opus 5.6", texto)
        self.assertIn("aviso: teste cego com Fable 5.2, Astra, Neon, Opus 5.6", texto)

    def test_gabarito_do_comando_chega_na_conferencia(self):
        args = votar.construir_parser().parse_args(["p", "--gabarito", "g.json"])
        self.assertEqual(votar.opcoes_da_pagina(args), {"gabarito": "g.json"})
        args = votar.construir_parser().parse_args(["p"])
        self.assertEqual(votar.opcoes_da_pagina(args), {})

    def test_gabarito_que_nao_existe_e_erro_de_uso(self):
        with self.assertRaises(FileNotFoundError):
            votar_cego.conferir(Pagina(["a", "b"]), "/nao/existe.json")


if __name__ == "__main__":
    unittest.main()
