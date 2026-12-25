import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import comando, conferencia_curta


class Curta(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raiz = Path(tmp.name)
        self.P = SimpleNamespace(raiz=raiz, arq=raiz / "partes" / "parte-1-v2.json", trab=raiz / "trabalho" / "parte-1-v2", saida=raiz / "parte-1-v2-rascunho.mp4")
        self.pasta = raiz / "trabalho" / "parte-1-v2-rascunho"

    def rodar(self, codigo, teto=60):
        with mock.patch.object(conferencia_curta, "comando", return_value=[sys.executable, "-c", codigo]), mock.patch.object(conferencia_curta, "dizer") as dizer:
            conferencia_curta.rodar(self.P, teto)
        return dizer.call_args.args[0]

    def test_o_resultado_fica_onde_a_pagina_de_revisao_procura(self):
        from scripts.video.revisar import uso
        self.assertEqual(uso.trabalho_de(self.P.saida), self.pasta)
        for saiu in (0, 1, 3):
            dito = self.rodar(f"open({str(self.pasta / 'conferir.md')!r}, 'w').write('1 aviso'); raise SystemExit({saiu})")
            self.assertEqual(dito, "1 aviso")

    def test_erro_ou_demora_viram_aviso_e_nao_deixam_resultado_velho(self):
        self.pasta.mkdir(parents=True)
        for codigo, teto, motivo in (("raise SystemExit(2)", 60, "saiu com 2"), ("import time; time.sleep(60)", 0.2, "passou de 0.2 s")):
            (self.pasta / "conferir.json").write_text("{}", encoding="utf-8")
            (self.pasta / "conferir.md").write_text("velho", encoding="utf-8")
            dito = self.rodar(codigo, teto)
            self.assertIn("rascunho não conferido", dito)
            self.assertIn(motivo, dito)
            self.assertFalse((self.pasta / "conferir.json").exists())

    def test_mutante_o_teto_cresce_com_o_video_e_deixa_folga_para_a_piscada_parar_sozinha(self):
        from scripts.video.conferir import piscada
        for duracao, esperado in ((None, 600), (60, 600), (955, 955), (1800, 1800)):
            with mock.patch.object(conferencia_curta, "duracao_s", return_value=duracao or 0.0):
                self.assertEqual(conferencia_curta.teto_do(self.P), esperado)
            self.assertLessEqual(piscada.limite_do(duracao or 0).relogio_s, esperado * 0.7)

    def test_video_que_nao_abre_fica_com_o_teto_minimo(self):
        self.assertEqual(conferencia_curta.teto_do(self.P), conferencia_curta.TETO_S)

    def test_so_o_rascunho_inteiro_e_conferido_e_o_codigo_do_montar_nao_muda(self):
        for nome, opcoes, saiu, chama in (("tudo", {"depois": True, "rascunho": True}, 0, True), ("tudo", {"depois": False, "rascunho": True}, 0, False),
                                          ("tudo", {"depois": True, "rascunho": True}, 1, False), ("final", {"depois": True, "rascunho": True}, 0, False)):
            with mock.patch.object(conferencia_curta, "rodar", return_value=9) as rodar:
                self.assertEqual(comando._e_depois(self.P, nome, opcoes, saiu), saiu)
            self.assertEqual(rodar.called, chama)


if __name__ == "__main__":
    unittest.main()
