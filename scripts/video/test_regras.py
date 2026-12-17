import copy
import json
import os
import re
import shutil
import tempfile
import unittest

from scripts.video import regras

ESTE = "scripts/video/test_regras.py"
TRAVA = "regra-com-trava"
EXISTENTE = f"{ESTE}::Mutantes.test_mutante_os_tres_defeitos_reprovam"


FALSO = """
import unittest


class Falso(unittest.TestCase):
    def test_mutante_vazio(self):
        pass

    def test_mutante_so_chama(self):
        len([])

    def test_mutante_so_atribui(self):
        resultado = 1 + 1
        return resultado

    def test_mutante_com_assert(self):
        assert 1 + 1 == 2

    def test_mutante_com_self_assert(self):
        self.assertEqual(1 + 1, 2)

    def test_mutante_com_raises(self):
        with self.assertRaises(ZeroDivisionError):
            1 / 0


def test_mutante_solto_vazio():
    pass


def test_mutante_solto_com_assert():
    assert True
"""


def regra_de(registro, id_da_regra):
    return next(r for r in registro["regras"] if r["id"] == id_da_regra)


def trava_de(registro, id_da_trava):
    for regra in registro["regras"]:
        for trava in regra["travas"]:
            if trava["id"] == id_da_trava:
                return trava
    raise KeyError(id_da_trava)


class RegistroDeHoje(unittest.TestCase):
    def test_o_registro_de_hoje_passa(self):
        registro, tabelas = regras.carregar()
        self.assertEqual(regras.problemas(registro, tabelas), [])

    def test_toda_regra_tem_trava_ou_motivo(self):
        registro, _ = regras.carregar()
        self.assertGreaterEqual(len(registro["regras"]), 14)
        for regra in registro["regras"]:
            ouvido = regra.get("so_ouvido") or {}
            self.assertTrue(regra.get("travas") or ouvido.get("motivo"), regra["id"])

    def test_a_trava_regra_com_trava_esta_construida(self):
        registro, _ = regras.carregar()
        teste = trava_de(registro, TRAVA)["teste"]
        self.assertEqual(teste, EXISTENTE)
        self.assertIsNone(regras.defeito_do_teste(regras.RAIZ, teste))

    def test_a_trava_sem_teste_traz_a_issue(self):
        registro, _ = regras.carregar()
        for regra in registro["regras"]:
            for trava in regra["travas"]:
                if not trava["teste"]:
                    self.assertTrue(trava["issue"], trava["id"])


class RegrasAntesDaEdicao(unittest.TestCase):
    def test_as_etapas_antes_da_edicao_tem_regras_com_vezes(self):
        registro, _ = regras.carregar()
        antes = [r for r in registro["regras"] if r.get("etapa") not in (None, "edicao")]
        self.assertEqual({r["etapa"] for r in antes}, set(regras.ETAPAS) - {"edicao"})
        for regra in antes:
            self.assertGreaterEqual(regra.get("vezes", 0), 1, regra["id"])


class Mutantes(unittest.TestCase):
    def setUp(self):
        self.registro, self.tabelas = regras.carregar()

    def achados(self, registro=None, tabelas=None):
        return regras.problemas(registro or self.registro, tabelas or self.tabelas)

    def com_teste(self, teste):
        mutante = copy.deepcopy(self.registro)
        trava_de(mutante, TRAVA)["teste"] = teste
        return self.achados(mutante)

    def test_mutante_os_tres_defeitos_reprovam(self):
        with self.subTest("regra sem trava"):
            self.assertTrue(self.sem_a_trava_da_ultima_palavra())
        with self.subTest("teste citado que não existe"):
            self.assertTrue(self.com_teste(f"{ESTE}::Mutantes.test_mutante_que_nao_existe"))
        with self.subTest("trava construída sem mutante"):
            self.assertTrue(self.construida_sem_mutante())

    def sem_a_trava_da_ultima_palavra(self):
        mutante = copy.deepcopy(self.registro)
        regra_de(mutante, "ultima-palavra-inteira")["travas"] = []
        return [achado for achado in self.achados(mutante) if achado.startswith("ultima-palavra-inteira:")]

    def construida_sem_mutante(self):
        mutante = copy.deepcopy(self.registro)
        trava = trava_de(mutante, "nada-some")
        trava["issue"] = None
        trava["teste"] = None
        return [achado for achado in self.achados(mutante) if "sem teste nem issue" in achado]

    def test_mutante_etapa_fora_da_lista_e_vezes_zero_reprovam(self):
        mutante = copy.deepcopy(self.registro)
        regra = regra_de(mutante, "frase-curta")
        self.assertEqual([a for a in self.achados(mutante) if a.startswith("frase-curta:")], [])
        regra["etapa"] = "gravacao"
        regra["vezes"] = 0
        achados = [a for a in self.achados(mutante) if a.startswith("frase-curta:")]
        self.assertEqual(len(achados), 2)
        self.assertIn("etapa 'gravacao' fora da lista", achados[0])
        self.assertIn("vezes deve ser", achados[1])

    def test_mutante_tirar_as_travas_de_uma_regra_reprova_e_diz_o_id(self):
        achados = self.sem_a_trava_da_ultima_palavra()
        self.assertEqual(len(achados), 1)
        self.assertIn("sem trava nem so_ouvido", achados[0])

    def test_mutante_regra_com_so_ouvido_e_sem_travas_passa(self):
        mutante = copy.deepcopy(self.registro)
        regra = regra_de(mutante, "cinco-etapas-com-motion")
        regra["travas"] = []
        self.assertEqual([a for a in self.achados(mutante) if a.startswith("cinco-etapas-com-motion")], [])

    def test_mutante_so_ouvido_sem_motivo_reprova(self):
        mutante = copy.deepcopy(self.registro)
        regra = regra_de(mutante, "cinco-etapas-com-motion")
        regra["travas"] = []
        del regra["so_ouvido"]["motivo"]
        self.assertTrue([a for a in self.achados(mutante) if "sem trava nem so_ouvido" in a])

    def test_mutante_motivo_curto_demais_reprova(self):
        mutante = copy.deepcopy(self.registro)
        regra_de(mutante, "cinco-etapas-com-motion")["so_ouvido"]["motivo"] = "gosto dele, só ele sabe"
        achados = [a for a in self.achados(mutante) if a.startswith("cinco-etapas-com-motion")]
        self.assertEqual(len(achados), 1)
        self.assertIn("menos de 40 letras", achados[0])

    def test_mutante_motivo_com_quarenta_letras_passa(self):
        mutante = copy.deepcopy(self.registro)
        regra_de(mutante, "cinco-etapas-com-motion")["so_ouvido"]["motivo"] = "a" * 40
        self.assertEqual([a for a in self.achados(mutante) if a.startswith("cinco-etapas-com-motion")], [])
        regra_de(mutante, "cinco-etapas-com-motion")["so_ouvido"]["motivo"] = "a" * 39 + "." * 30
        self.assertTrue([a for a in self.achados(mutante) if a.startswith("cinco-etapas-com-motion")])

    def test_mutante_regra_sem_campo_reprova_e_diz_qual(self):
        for campo in regras.CAMPOS:
            with self.subTest(campo):
                mutante = copy.deepcopy(self.registro)
                del regra_de(mutante, "sem-tela-parada")[campo]
                achados = [a for a in self.achados(mutante) if f"falta {campo}." in a]
                self.assertEqual(len(achados), 1)

    def test_mutante_id_repetido_reprova(self):
        mutante = copy.deepcopy(self.registro)
        mutante["regras"][1]["id"] = mutante["regras"][0]["id"]
        self.assertTrue([a for a in self.achados(mutante) if "id repetido" in a])

    def test_mutante_teste_citado_que_nao_existe_reprova(self):
        casos = {
            "arquivo": "scripts/video/test_nao_existe.py::Mutantes.test_mutante_x",
            "classe": f"{ESTE}::NaoExiste.test_mutante_os_tres_defeitos_reprovam",
            "função na classe": f"{ESTE}::Mutantes.test_mutante_que_nao_existe",
            "função solta": f"{ESTE}::test_mutante_que_nao_existe",
        }
        for nome, teste in casos.items():
            with self.subTest(nome):
                achados = self.com_teste(teste)
                self.assertEqual(len(achados), 1)
                self.assertIn(teste, achados[0])
                self.assertIn(f"{TRAVA}", achados[0])

    def test_mutante_funcao_que_existe_sem_o_prefixo_reprova(self):
        achados = self.com_teste(f"{ESTE}::Mutantes.setUp")
        self.assertEqual(len(achados), 1)
        self.assertIn("test_mutante_", achados[0])
        achados = self.com_teste(f"{ESTE}::RegistroDeHoje.test_o_registro_de_hoje_passa")
        self.assertEqual(len(achados), 1)

    def test_mutante_teste_fora_do_formato_ou_do_repositorio_reprova(self):
        for teste in (ESTE, f"{ESTE}::", f"{ESTE}::A.B.test_mutante_x", "../fora.py::test_mutante_x", "/etc/passwd::test_mutante_x"):
            with self.subTest(teste):
                self.assertTrue(self.com_teste(teste))

    def test_mutante_controle_teste_que_existe_passa(self):
        self.assertEqual(self.com_teste(EXISTENTE), [])
        self.assertEqual(self.com_teste(f"{ESTE}::Mutantes.test_mutante_controle_teste_que_existe_passa"), [])

    def test_mutante_trava_construida_com_teste_e_sem_issue_passa(self):
        mutante = copy.deepcopy(self.registro)
        trava = trava_de(mutante, "nada-some")
        trava.update(issue=None, teste=EXISTENTE)
        self.assertEqual(self.achados(mutante), [])

    def pasta_com_falso(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        os.makedirs(os.path.join(pasta.name, "scripts"))
        with open(os.path.join(pasta.name, "scripts", "test_falso.py"), "w", encoding="utf-8") as arquivo:
            arquivo.write(FALSO)
        return pasta.name

    def test_mutante_funcao_de_mutante_sem_assercao_reprova(self):
        pasta = self.pasta_com_falso()
        for nome in ("Falso.test_mutante_vazio", "Falso.test_mutante_so_chama", "Falso.test_mutante_so_atribui", "test_mutante_solto_vazio"):
            with self.subTest(nome):
                achados = self.com_falso(pasta, nome)
                self.assertEqual(len(achados), 2)
                for achado in achados:
                    self.assertIn("nenhuma asserção", achado)

    def test_mutante_funcao_de_mutante_com_assercao_passa(self):
        pasta = self.pasta_com_falso()
        for nome in ("Falso.test_mutante_com_assert", "Falso.test_mutante_com_self_assert", "Falso.test_mutante_com_raises", "test_mutante_solto_com_assert"):
            with self.subTest(nome):
                self.assertEqual(self.com_falso(pasta, nome), [])

    def com_falso(self, pasta, nome):
        mutante = copy.deepcopy(self.registro)
        for regra in mutante["regras"]:
            for trava in regra["travas"]:
                if trava["id"] == TRAVA:
                    trava["teste"] = f"scripts/test_falso.py::{nome}"
        achados = regras.problemas(mutante, self.tabelas, raiz=pasta)
        return [achado for achado in achados if f"/{TRAVA}:" in achado]

    def test_mutante_trava_construida_sem_mutante_reprova(self):
        achados = self.construida_sem_mutante()
        self.assertEqual(len(achados), 1)
        self.assertIn("nada-some", achados[0])
        mutante = copy.deepcopy(self.registro)
        trava_de(mutante, TRAVA)["teste"] = None
        trava_de(mutante, TRAVA)["issue"] = None
        self.assertTrue([a for a in self.achados(mutante) if "sem teste nem issue" in a])

    def test_mutante_trava_sem_linha_na_tabela_reprova(self):
        tabelas = re.sub(r"^\| `take-limpo` \(#221", "| `take-sumido` (#221", self.tabelas, flags=re.M)
        achados = self.achados(tabelas=tabelas)
        self.assertTrue([a for a in achados if a.startswith("take-limpo: sem linha")])
        self.assertTrue([a for a in achados if a.startswith("take-sumido: trava sem regra")])

    def test_mutante_linha_da_tabela_sem_teste_de_mutante_reprova(self):
        tabelas = re.sub(r"(\| `take-limpo` \(#221.*)\|[^|]*\|\s*$", r"\1| |", self.tabelas, flags=re.M)
        achados = self.achados(tabelas=tabelas)
        self.assertEqual(len(achados), 1)
        self.assertIn("take-limpo: linha sem teste de mutante", achados[0])

    def test_mutante_no_arquivo_do_registro_reprova(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = os.path.join(pasta, "docs", "video")
            shutil.copytree(os.path.join(regras.RAIZ, "docs", "video"), destino)
            caminho = os.path.join(destino, "regras", "fala.json")
            with open(caminho, encoding="utf-8") as arquivo:
                registro = json.load(arquivo)
            regra_de(registro, "ultima-palavra-inteira")["travas"] = []
            with open(caminho, "w", encoding="utf-8") as arquivo:
                json.dump(registro, arquivo)
            achados = regras.problemas(*regras.carregar(pasta), raiz=regras.RAIZ)
        self.assertEqual(len(achados), 2)
        self.assertTrue(achados[0].startswith("ultima-palavra-inteira: sem trava nem so_ouvido"))
        self.assertIn("ultima-palavra: trava sem regra", achados[1])


if __name__ == "__main__":
    unittest.main()
