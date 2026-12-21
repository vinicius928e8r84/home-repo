import contextlib
import io
import json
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
        self.crew.log_decision(dict(id="D1", at=minutes_ago(dias * DIA), status="open", para="chief", worker=nome, repo="Test",
                                    question="pergunta de %s?" % nome, recommend="sim"))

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

    def painel_sumiu(self, nome, horas, evento=True):
        meta = self.add_worker(nome, pane="w8:p%d" % len(nome))
        self.herdr.panes.pop(meta["pane"])
        if evento:
            with open(self.crew.EVENTS, "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(at=minutes_ago(horas * 60), kind="gone", worker=nome)) + "\n")

    def test_painel_fechou_sem_relatorio_so_vai_para_o_arquivo_depois_de_48h(self):
        self.painel_sumiu("p47", 47)
        self.painel_sumiu("p49x", 49)
        texto = self.texto()
        self.assertIn("- **p47**", texto)
        self.assertNotIn("- **p49x**", texto)
        self.assertIn("arquivo: 1 itens", texto)
        self.assertIn("**p49x**", self.texto_com(arquivo=True))

    def test_painel_que_some_agora_com_estado_velho_nao_nasce_arquivado(self):
        self.painel_sumiu("agora", 0)
        os.utime(self.crew.read_meta("agora")["state_file"], (1, 1))
        self.assertIn("- **agora**", self.texto())

    def test_ask_novo_de_worker_fechado_ha_dias_continua_na_mesa(self):
        self.add_worker("velho", pane="w9:p1", closed=minutes_ago(9 * DIA))
        args = dict(question="pergunta nova?", recommend="sim", para="chief", worker="velho", repo=None)
        self.crew.module("crew_conversa").ask(types.SimpleNamespace(**args))
        self.assertIn("pergunta nova?", self.texto())

    def test_decisao_do_dono_sem_resposta_nunca_e_arquivada(self):
        self.add_worker("velho", pane="w9:p1", closed=minutes_ago(9 * DIA))
        self.crew.log_decision(dict(id="D9", at=minutes_ago(8 * DIA), status="open", para="dono", worker="velho", repo="Test", question="decisao velha?", recommend="x"))
        texto = self.texto()
        self.assertIn("decisao velha?", texto)
        self.assertNotIn("arquivo:", texto)

    def test_nada_e_apagado(self):
        self.worker_fechado(9)
        self.texto()
        self.assertEqual([d["status"] for d in self.crew.decisions().values()], ["open"])


if __name__ == "__main__":
    unittest.main()
