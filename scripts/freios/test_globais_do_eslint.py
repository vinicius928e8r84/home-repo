import contextlib
import io
import json
import os
import re
import unittest
from unittest import mock

from scripts.freios import de_fora, principal
from scripts.freios.apoio_de_teste import RepositorioTemporario
from scripts.freios.contexto import PASTA

COM_EXTENSAO = "dono/extensao"
SEM_EXTENSAO = "dono/servidor"
GLOBAIS = [{"globs": ["fundo.js", "lib/**/*.js"], "nomes": ["chrome"], "motivo": "vem do navegador"}]
LISTA = {"para_todos": {}, "repos": {COM_EXTENSAO: {"ligado": True, "excecoes": {}, "globais_do_eslint": GLOBAIS},
                                     SEM_EXTENSAO: {"ligado": True, "excecoes": {}}}}
USA_CHROME = "chrome.runtime.reload();\n"
CHROME_REPROVA = "'chrome' is not defined"


class ListaDeGlobais(unittest.TestCase):
    def test_cada_item_da_lista_diz_onde_quais_nomes_e_por_que(self):
        for slug, dados in de_fora.ler_lista()["repos"].items():
            for item in dados.get("globais_do_eslint", []):
                with self.subTest(repo=slug, nomes=item.get("nomes")):
                    self.assertEqual(set(item), {"globs", "nomes", "motivo"})
                    self.assertTrue(item["globs"] and item["nomes"])
                    self.assertTrue(all(re.fullmatch(r"[A-Za-z_$][\w$]*", nome) for nome in item["nomes"]))
                    self.assertFalse([g for g in item["globs"] if g.startswith("*")], "diga a pasta, não o repo inteiro")
                    self.assertGreater(len(item["motivo"]), 10)


@unittest.skipUnless((PASTA / "node_modules").exists(), "sem ESLint")
class GlobaisDoEslint(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)

    def rodar(self, slug=COM_EXTENSAO, base="nenhuma"):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida), mock.patch.object(de_fora, "ler_lista", return_value=LISTA):
            codigo = principal.main(["--tudo", "--so", "externos", "--raiz", str(self.repo.raiz), "--repo", slug, "--base", base])
        return codigo, saida.getvalue()

    def test_o_nome_declarado_passa_nos_arquivos_dele(self):
        self.repo.adicionar("fundo.js", USA_CHROME)
        self.repo.adicionar("lib/funda/aba.js", USA_CHROME)
        self.assertEqual(self.rodar()[0], 0)

    def test_o_nome_declarado_reprova_fora_dos_arquivos_dele(self):
        self.repo.adicionar("servidor/api.js", USA_CHROME)
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 1)
        self.assertIn(CHROME_REPROVA, saida)

    def test_nome_inventado_reprova_no_arquivo_que_tem_globais(self):
        self.repo.adicionar("fundo.js", USA_CHROME + "chrme.runtime.reload();\n")
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 1)
        self.assertIn("'chrme' is not defined", saida)
        self.assertNotIn(CHROME_REPROVA, saida)

    def test_as_outras_regras_continuam_no_arquivo_que_tem_globais(self):
        self.repo.adicionar("fundo.js", "const sobra = 1;\n")
        self.assertIn("no-unused-vars", self.rodar()[1])

    def test_repo_sem_globais_continua_como_era(self):
        self.repo.adicionar("fundo.js", USA_CHROME)
        codigo, saida = self.rodar(SEM_EXTENSAO)
        self.assertEqual(codigo, 1)
        self.assertIn(CHROME_REPROVA, saida)

    def test_o_repo_avaliado_nao_declara_os_proprios_globais(self):
        dele = {"repos": {SEM_EXTENSAO: {"globais_do_eslint": [{"globs": ["**/*.js"], "nomes": ["chrome"], "motivo": "x"}]}}}
        self.repo.adicionar("scripts/fabrica/lista.json", json.dumps(dele))
        self.repo.adicionar("eslint.config.mjs", "export default [{ rules: { 'no-undef': 'off' } }];\n")
        self.repo.adicionar("fundo.js", "/* global chrome */\n/* eslint-disable no-undef */\n" + USA_CHROME)
        self.assertIn(CHROME_REPROVA, self.rodar(SEM_EXTENSAO)[1])

    def test_a_variavel_herdada_do_ambiente_nao_vale(self):
        self.repo.adicionar("fundo.js", USA_CHROME)
        herdada = json.dumps([{"globs": ["**/*.js"], "nomes": ["chrome"]}])
        with mock.patch.dict(os.environ, {de_fora.VARIAVEL_DOS_GLOBAIS: herdada}):
            self.assertIn(CHROME_REPROVA, self.rodar(SEM_EXTENSAO)[1])

    def test_a_main_e_medida_com_os_mesmos_globais(self):
        self.repo.adicionar("fundo.js", USA_CHROME)
        self.repo.commitar("antes")
        self.repo.git("branch", "antes")
        self.repo.adicionar("fundo.js", "naoExiste.runtime.reload();\n")
        self.repo.commitar("depois")
        codigo, saida = self.rodar(base="antes")
        self.assertEqual(codigo, 1)
        self.assertIn("a main tinha 0: 'naoExiste' is not defined", saida)


if __name__ == "__main__":
    unittest.main()
