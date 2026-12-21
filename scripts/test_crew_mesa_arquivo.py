import contextlib
import io
import os
import types
import unittest

from scripts.test_crew import minutes_ago
from scripts.test_crew_dono import DonoCase, LINK_PC, sessao

DIA = 24 * 60


class MesaArquivo(DonoCase):
    def texto_com(self, **opcoes):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            self.crew.cmd_mesa(types.SimpleNamespace(json=False, **opcoes))
        return saida.getvalue()

    def worker_fechado(self, dias, nome="velho"):
        self.add_worker(nome, pane="w9:p1", closed=minutes_ago(dias * DIA))
        args = dict(question="pergunta de %s?" % nome, recommend="sim", para="chief", worker=nome, repo=None)
        self.crew.module("crew_conversa").ask(types.SimpleNamespace(**args))

    def test_pagina_repetida_aparece_uma_vez(self):
        self.paginas_na_vps(sessao("a/votacao.html", LINK_PC))
        os.environ["LAVISH_AXI_STATE_DIR"] = self.lavish
        self.paginas_no_pc(sessao("a/votacao.html", LINK_PC))
        self.assertEqual(self.texto().count("votacao"), 1)

    def test_ask_de_worker_fechado_ha_mais_de_3_dias_vai_para_o_arquivo(self):
        self.worker_fechado(4)
        texto = self.texto()
        self.assertNotIn("pergunta de velho?", texto)
        self.assertIn("arquivo: 1 itens (crew.py mesa --arquivo)", texto)
        self.assertIn("pergunta de velho?", self.texto_com(arquivo=True))

    def test_ask_de_worker_fechado_ha_menos_de_3_dias_continua_na_mesa(self):
        self.worker_fechado(2)
        texto = self.texto()
        self.assertIn("pergunta de velho?", texto)
        self.assertNotIn("arquivo:", texto)

    def test_painel_fechou_sem_relatorio_so_vai_para_o_arquivo_depois_de_48h(self):
        for nome, horas in (("novo", 10), ("antigo", 60)):
            meta = self.add_worker(nome, pane="w8:p%d" % horas, started=minutes_ago(horas * 60))
            self.herdr.panes.pop(meta["pane"])
            os.utime(meta["state_file"], (1, 1) if horas > 48 else None)
        texto = self.texto()
        self.assertIn("- **novo**", texto)
        self.assertNotIn("- **antigo**", texto)
        self.assertIn("arquivo: 1 itens", texto)
        self.assertIn("**antigo**", self.texto_com(arquivo=True))

    def test_nada_e_apagado(self):
        self.worker_fechado(9)
        self.texto()
        self.assertEqual([d["status"] for d in self.crew.decisions().values()], ["open"])


if __name__ == "__main__":
    unittest.main()
