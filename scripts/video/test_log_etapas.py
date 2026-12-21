import contextlib
import json
import os
import tempfile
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
        self.assertGreater(linha["pico_mb"], 0)

    def test_etapa_que_falha_tambem_fica_logada(self):
        self.assertEqual(len(self.rodar(["conferir", "a.mp4"], falha=True)), 1)

    def test_outros_comandos_nao_logam(self):
        self.assertEqual(self.rodar(["medir", "a.mp4"]), [])


if __name__ == "__main__":
    unittest.main()
