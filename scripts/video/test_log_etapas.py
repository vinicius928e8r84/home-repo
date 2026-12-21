import contextlib
import json
import os
import tempfile
import subprocess
import sys
import unittest

from scripts.video import log_etapas


class LogEtapasTest(unittest.TestCase):
    def etapa(self, argv, falha):
        with log_etapas.medindo(argv):
            log_etapas.anotar(refeitos=3)
            if falha:
                raise RuntimeError("quebrou")

    def rodar(self, argv, falha=False):
        with tempfile.TemporaryDirectory() as pasta:
            log_etapas.ARQUIVO = os.path.join(pasta, "log", "etapas.jsonl")
            with contextlib.suppress(RuntimeError):
                self.etapa(argv, falha)
            if not os.path.exists(log_etapas.ARQUIVO):
                return []
            with open(log_etapas.ARQUIVO, encoding="utf-8") as f:
                return [json.loads(linha) for linha in f]

    def test_grava_uma_linha_com_parte_versao_e_medidas(self):
        (linha,) = self.rodar(["montar", "/x/video-dados/serie/parte-2", "--saida", "parte-2-v4.mp4"])
        self.assertEqual((linha["etapa"], linha["parte"], linha["versao"], linha["refeitos"]), ("montar", "parte-2", "parte-2-v4", 3))
        self.assertGreaterEqual(linha["relogio_s"], 0)
        self.assertGreater(linha["pico_filho_mb"], 0)

    def test_etapa_que_falha_tambem_fica_logada(self):
        self.assertEqual(len(self.rodar(["conferir", "a.mp4"], falha=True)), 1)

    def test_cpu_de_um_filho_real_entra_na_conta(self):
        def etapa(argv, falha):
            with log_etapas.medindo(argv):
                subprocess.run([sys.executable, "-c", "import time\nwhile time.process_time() < 0.5: pass"], check=True)
        self.etapa = etapa
        (linha,) = self.rodar(["montar", "a.mp4"])
        self.assertGreater(linha["cpu_s"], 0.3)

    def test_escrita_que_falha_nao_derruba_nem_esconde_a_excecao(self):
        log_etapas.ARQUIVO = "/proc/nao/da/para/escrever.jsonl"
        with self.assertRaises(RuntimeError):
            self.etapa(["montar", "a.mp4"], True)
        self.etapa(["montar", "a.mp4"], False)

    def test_argv_nao_utf8_nao_derruba_a_etapa(self):
        with tempfile.TemporaryDirectory() as pasta:
            log_etapas.ARQUIVO = os.path.join(pasta, "e.jsonl")
            self.etapa(["montar", "\udcff.mp4"], False)

    def test_versao_de_json_e_de_mp4(self):
        self.assertEqual(log_etapas.quem_e(["/x/parte-1", "partes/parte-1-v7.1c.json"]), ("parte-1", "parte-1-v7.1c"))
        self.assertEqual(log_etapas.quem_e(["parte-2-v4.mp4"])[1], "parte-2-v4")

    def test_outros_comandos_nao_logam(self):
        self.assertEqual(self.rodar(["medir", "a.mp4"]), [])


if __name__ == "__main__":
    unittest.main()
