import contextlib
import io
import unittest
from pathlib import Path
from unittest import mock

from scripts.freios import de_fora, principal
from scripts.freios.apoio_de_teste import RepositorioTemporario
from scripts.freios.contexto import carregar_json

SLUG = "dono/alvo"
LISTA = {"para_todos": {"tamanho": [{"glob": "yarn.lock", "motivo": "x"}]},
         "repos": {SLUG: {"ligado": True, "excecoes": {"comentarios": [{"glob": "velho.py", "motivo": "x"}]}}}}


class ConfiguracaoDeFora(unittest.TestCase):
    def test_as_ferramentas_usam_a_configuracao_da_fabrica_e_nunca_a_do_projeto(self):
        config = de_fora.configuracao_de_fora(SLUG, "origin/main", "tudo")
        for ferramenta in config.limites["ferramentas"]:
            with self.subTest(ferramenta=ferramenta["nome"]):
                caminhos = [p for p in ferramenta["comando"] + ferramenta["quando_existe"] if "/" in p]
                self.assertTrue(caminhos)
                self.assertTrue(all(Path(c).is_absolute() for c in caminhos), caminhos)

    def test_o_repo_recebe_as_excecoes_de_todos_e_as_dele_mas_nao_as_do_home(self):
        excecoes = de_fora.excecoes_do_repo(SLUG, LISTA)
        self.assertEqual([e["glob"] for e in excecoes["tamanho"]], ["yarn.lock"])
        self.assertEqual([e["glob"] for e in excecoes["comentarios"]], ["velho.py"])

    def test_repo_fora_da_lista_nao_ganha_excecao_propria(self):
        self.assertEqual(set(de_fora.excecoes_do_repo("dono/outro", LISTA)), {"tamanho"})

    def test_o_home_repo_usa_as_excecoes_dele(self):
        self.assertEqual(de_fora.excecoes_do_repo(de_fora.DONO_DA_FABRICA, LISTA), carregar_json("excecoes.json"))

    def test_toda_excecao_da_lista_tem_motivo(self):
        lista = de_fora.ler_lista()
        grupos = [lista["para_todos"], *(dados["excecoes"] for dados in lista["repos"].values())]
        for item in (item for grupo in grupos for itens in grupo.values() for item in itens):
            self.assertGreater(len(item["motivo"]), 10, item)


class FreiosDeFora(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)

    def rodar(self):
        with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(de_fora, "ler_lista", return_value=LISTA):
            return principal.main(["--tudo", "--so", "comentarios", "--raiz", str(self.repo.raiz), "--repo", SLUG,
                                   "--base", "nenhuma"])

    def test_barra_o_comentario_num_repo_sem_nenhum_arquivo_da_fabrica(self):
        self.repo.adicionar("a.py", "x = 1  # nota\n")
        self.assertEqual(self.rodar(), 1)

    def test_a_excecao_do_repo_vale_so_para_o_arquivo_dela(self):
        self.repo.adicionar("velho.py", "x = 1  # nota\n")
        self.assertEqual(self.rodar(), 0)

    def test_o_projeto_nao_afrouxa_a_trava_com_arquivo_proprio(self):
        self.repo.adicionar("a.py", "x = 1  # nota\n")
        self.repo.adicionar("scripts/freios/excecoes.json", '{"comentarios": [{"glob": "a.py", "motivo": "x"}]}')
        self.repo.adicionar("scripts/fabrica/lista.json", "{}")
        self.assertEqual(self.rodar(), 1)


if __name__ == "__main__":
    unittest.main()
