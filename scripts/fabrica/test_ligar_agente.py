import base64
import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.fabrica import __main__ as comando
from scripts.fabrica import ligar_agente, lista_local
from scripts.freios.instalar import RAIZ, Falha

REPO = "dono/projeto-secreto"
FLUXO = (RAIZ / ".github/workflows/agente.yml").read_text(encoding="utf-8")


class RepoDeMentira:
    def __init__(self, login=True, permissao=True, rotulo=True, chamada=None):
        nomes = ["OUTRO"] + ([ligar_agente.LOGIN] if login else [])
        self.respostas = {
            "actions/secrets?per_page=100": {"secrets": [{"name": n} for n in nomes]},
            "actions/permissions/workflow": {"can_approve_pull_request_reviews": permissao},
        }
        if rotulo:
            self.respostas[f"labels/{ligar_agente.ROTULO}"] = {"name": ligar_agente.ROTULO}
        if chamada is not None:
            conteudo = base64.encodebytes(chamada.encode("utf-8")).decode("ascii")
            self.respostas[f"contents/{ligar_agente.CHAMADA}"] = {"content": conteudo}
        self.pedidos = []

    def rodar(self, pedido, **opcoes):
        self.pedidos.append((pedido, opcoes))
        caminho = pedido[-1].removeprefix(f"repos/{REPO}/")
        if caminho not in self.respostas:
            raise Falha(f"gh api {pedido[-1]} falhou: gh: Not Found (HTTP 404)")
        if isinstance(self.respostas[caminho], Falha):
            raise self.respostas[caminho]
        return json.dumps(self.respostas[caminho])


class LigarAgente(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        arquivo = Path(pasta.name) / "lista-local.json"
        arquivo.write_text(json.dumps({"repos": {REPO: {"ligado": True, "excecoes": {}}}}), encoding="utf-8")
        ambiente = mock.patch.dict(os.environ, {lista_local.VARIAVEL: str(arquivo)})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def ensaiar(self, repo, *extras):
        saida, erro = io.StringIO(), io.StringIO()
        with mock.patch.object(ligar_agente, "rodar", repo.rodar), \
                contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            codigo = comando.main(["ligar", REPO, "--agente", *extras])
        self.assertTrue(repo.pedidos)
        for pedido, opcoes in repo.pedidos:
            self.assertEqual((pedido[:2], len(pedido), opcoes), (["gh", "api"], 3, {}), "só leitura: gh api <caminho>")
        self.assertNotIn("projeto-secreto", saida.getvalue() + erro.getvalue())
        return codigo, saida.getvalue(), erro.getvalue()

    def test_sem_login_mostra_tudo_para_e_diz_em_portugues(self):
        codigo, saida, erro = self.ensaiar(RepoDeMentira(login=False))
        self.assertEqual(codigo, 1)
        self.assertIn("agente.yml@v0\n", saida)
        self.assertIn("falta: o login do agente", saida)
        self.assertIn("não há login do agente guardado", erro)
        self.assertIn("nada foi mudado", erro)

    def test_com_login_mostra_o_arquivo_e_nao_ha_falta(self):
        codigo, saida, erro = self.ensaiar(RepoDeMentira())
        self.assertEqual((codigo, erro), (0, ""))
        self.assertIn(f"entraria {ligar_agente.CHAMADA}", saida)
        self.assertIn("agente.yml@v0\n", saida)
        self.assertNotIn("falta:", saida)
        self.assertIn("nada foi mudado", saida)

    def test_ja_ligado_diz_que_nada_mudou(self):
        codigo, saida, _ = self.ensaiar(RepoDeMentira(chamada=ligar_agente.texto_da_chamada("v0")))
        self.assertEqual(codigo, 0)
        self.assertRegex(saida, r"^em dia: .*nada mudou\n$")

    def test_sem_a_permissao_diz_que_falta_ate_com_o_arquivo_la(self):
        for chamada in (None, ligar_agente.texto_da_chamada("v0")):
            with self.subTest(chamada=bool(chamada)):
                codigo, saida, _ = self.ensaiar(RepoDeMentira(permissao=False, chamada=chamada))
                self.assertEqual(codigo, 0)
                self.assertIn("falta: a permissão para o Actions abrir PR", saida)
                self.assertNotIn("em dia", saida)

    def test_sem_a_etiqueta_diz_que_falta(self):
        saida = self.ensaiar(RepoDeMentira(rotulo=False))[1]
        self.assertIn("falta: a etiqueta ready-for-agent", saida)

    def test_chamada_de_outra_versao_seria_trocada(self):
        saida = self.ensaiar(RepoDeMentira(chamada=ligar_agente.texto_da_chamada("v0")), "--etiqueta", "v1")[1]
        self.assertIn(f"trocaria {ligar_agente.CHAMADA}", saida)
        self.assertIn("agente.yml@v1\n", saida)

    def test_leitura_recusada_nao_vira_falta_de_login(self):
        repo = RepoDeMentira()
        repo.respostas["actions/secrets?per_page=100"] = Falha(f"gh api repos/{REPO} falhou: (HTTP 403)")
        codigo, _, erro = self.ensaiar(repo)
        self.assertEqual(codigo, 1)
        self.assertIn("HTTP 403", erro)
        self.assertNotIn("não há login", erro)

    def test_a_chamada_combina_com_o_fluxo_do_agente(self):
        chamada = ligar_agente.texto_da_chamada("v0")
        self.assertIn(f"default: {ligar_agente.ROTULO}\n", FLUXO)
        self.assertIn("types: [labeled]", chamada)
        self.assertIn(f"{ligar_agente.LOGIN}: ${{{{ secrets.{ligar_agente.LOGIN} }}}}", chamada)
        self.assertIn(f"      {ligar_agente.LOGIN}:\n", FLUXO)
        for permissao in re.findall(r"(?m)^      (\S+: write)$", FLUXO):
            self.assertIn(permissao, chamada)


if __name__ == "__main__":
    unittest.main()
