import contextlib
import io
import json
import os
import sys
import types
import unittest.mock

from scripts.test_crew import CrewCase
from scripts.test_crew_empurrar import MaquinaEmpurra


class Saida(io.StringIO):
    def reconfigure(self, **kwargs):
        pass


def cortar(estado, nome="t-torta"):
    pasta = os.path.join(estado, nome)
    os.makedirs(pasta)
    with open(os.path.join(pasta, "meta.json"), "w", encoding="utf-8") as f:
        f.write('{"name": "%s", "repo": "Test"' % nome)
    return pasta


class MetaIlegivel(CrewCase):
    def setUp(self):
        super().setUp()
        self.bom = self.add_worker(name="t-bom", pane="w4:p1")
        self.torta = cortar(self.state)

    def rodar(self, *argv):
        saida, erro, codigo = Saida(), Saida(), 0
        with unittest.mock.patch.object(sys, "argv", ["time_cli.py", *argv]), contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            try:
                self.crew.main()
            except SystemExit as e:
                codigo = e.code
        return codigo, saida.getvalue(), erro.getvalue()

    def test_status_lista_o_bom_e_avisa_do_ilegivel(self):
        codigo, saida, erro = self.rodar("status")
        self.assertEqual(codigo, 0, saida)
        self.assertEqual([w["name"] for w in json.loads(saida)["workers"]], ["t-bom"])
        self.assertIn("meta.json ilegível em", erro)
        self.assertIn("t-torta", erro)

    def test_o_aviso_sai_uma_vez_por_processo(self):
        _, _, erro = self.rodar("status")
        self.assertEqual(erro.count("meta.json ilegível"), 1)

    def test_mesa_json_lista_o_bom(self):
        codigo, saida, _ = self.rodar("mesa", "--json")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("t-bom", saida)
        self.assertNotIn("no worker named", saida)

    def test_uma_volta_do_vigia_segue_com_o_bom(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.watch()
        self.assertIn("t-bom", [e["worker"] for e in self.events()])

    def test_read_do_cortado_diz_ilegivel_com_o_caminho(self):
        codigo, saida, _ = self.rodar("read", "t-torta")
        self.assertEqual(codigo, 1)
        erro = json.loads(saida)["error"]
        self.assertIn("ilegível", erro)
        self.assertIn(os.path.join(self.torta, "meta.json"), erro)
        self.assertNotIn("no worker named", erro)

    def test_read_de_quem_nao_existe_segue_dizendo_que_nao_existe(self):
        codigo, saida, _ = self.rodar("read", "t-ninguem")
        self.assertEqual(codigo, 1)
        self.assertIn("no worker named", json.loads(saida)["error"])


class IlegivelPrecisaDeAtencao(MetaIlegivel):
    def caminho(self):
        return os.path.join(self.torta, "meta.json")

    def test_o_time_mostra_o_ilegivel_com_o_caminho_e_o_conta_na_atencao(self):
        codigo, saida, _ = self.rodar("time")
        self.assertEqual(codigo, 0, saida)
        linhas = saida.splitlines()
        self.assertEqual(linhas[0], "Time: 2 workers · 1 precisam de atenção")
        self.assertTrue(linhas[1].startswith("! t-torta"), linhas[1])
        self.assertIn("meta.json ilegível em %s" % self.caminho(), linhas[1])

    def test_a_mesa_em_texto_poe_o_ilegivel_em_com_problema(self):
        codigo, saida, _ = self.rodar("mesa")
        self.assertEqual(codigo, 0, saida)
        problemas = saida[saida.index("## Com problema (1)"):]
        self.assertIn("- **t-torta** meta.json ilegível em %s" % self.caminho(), problemas.split("\n\n")[0])

    def test_a_mesa_json_leva_o_ilegivel_em_trouble(self):
        _, saida, _ = self.rodar("mesa", "--json")
        problemas = json.loads(saida)["trouble"]
        self.assertEqual([p["name"] for p in problemas], ["t-torta"])
        self.assertEqual(problemas[0]["meta"], self.caminho())
        self.assertIn("meta.json ilegível em %s" % self.caminho(), problemas[0]["error"])

    def test_a_pagina_da_mesa_poe_o_ilegivel_nos_parados(self):
        with contextlib.redirect_stderr(io.StringIO()):
            pagina = self.crew.module("time_mesa").montar_pagina()
        parados = pagina[pagina.index("Parados"):pagina.index("Cota")]
        self.assertIn("t-torta", parados)
        self.assertIn("meta.json ilegível em", parados)


class IlegivelChegaAoBoardDaVps(MaquinaEmpurra):
    def test_o_estado_empurrado_leva_o_ilegivel_e_o_board_da_vps_o_mostra(self):
        self.add_worker("pc-job")
        torta = cortar(self.state, "pc-torta")
        with contextlib.redirect_stderr(io.StringIO()):
            self.watch()
        self.assertIn("pc-torta", self.pacotes[-1]["workers"])
        saida = io.StringIO()
        with self.na_vps(), contextlib.redirect_stdout(saida), contextlib.redirect_stderr(io.StringIO()):
            self.crew.cmd_mesa(types.SimpleNamespace(json=False))
        board = saida.getvalue()
        board = board[board.index("## PC: estado de"):]
        self.assertIn("**pc-job** [", board)
        self.assertIn("- **pc-torta** [pc] meta.json ilegível em %s" % os.path.join(torta, "meta.json"), board)


class DiscoCheio:
    def __init__(self, arquivo):
        self.arquivo = arquivo

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        self.arquivo.close()

    def write(self, texto):
        self.arquivo.write(texto[:len(texto) // 2])
        self.arquivo.flush()
        raise OSError(28, "No space left on device")


class WriteMetaAtomico(CrewCase):
    def test_falha_no_meio_deixa_o_anterior_intacto(self):
        meta = self.add_worker(name="t-bom")
        caminho = os.path.join(self.state, "t-bom", "meta.json")
        with open(caminho, encoding="utf-8") as f:
            antes = f.read()

        self.crew.open = lambda *a, **k: DiscoCheio(open(*a, **k))
        with self.assertRaises(OSError):
            self.crew.write_meta(dict(meta, closed=True))
        del self.crew.open
        with open(caminho, encoding="utf-8") as f:
            self.assertEqual(f.read(), antes)
        self.assertEqual(os.listdir(os.path.dirname(caminho)).count("meta.json"), 1)
        self.assertEqual([n for n in os.listdir(os.path.dirname(caminho)) if n.endswith(".tmp")], [])

    def test_gravacao_normal_troca_o_arquivo(self):
        meta = self.add_worker(name="t-bom")
        self.crew.write_meta(dict(meta, closed=True))
        self.assertTrue(self.crew.read_meta("t-bom")["closed"])
