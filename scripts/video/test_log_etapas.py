import contextlib
import json
import os
import tempfile
import subprocess
import sys
import unittest
from unittest import mock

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

    def test_o_preparar_do_montar_fica_com_nome_proprio(self):
        (linha,) = self.rodar(["montar", "/x/partes/parte-2-v4.json", "preparar"])
        self.assertEqual((linha["etapa"], linha["versao"]), ("preparar", "parte-2-v4"))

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

    def codigo(self, argv, valor, **campos):
        def etapa(argv, falha):
            with log_etapas.medindo(argv) as saiu:
                log_etapas.anotar(**campos)
                return saiu(valor)
        self.etapa = etapa
        return self.rodar(argv)[0]

    def test_falha_por_codigo_por_excecao_e_sem_falha(self):
        self.assertEqual(self.rodar(["montar", "a.mp4"], falha=True)[0]["falha"], "RuntimeError")
        self.assertEqual(self.codigo(["conferir", "a.mp4"], 1)["falha"], "saida 1")
        self.assertIsNone(self.codigo(["conferir", "a.mp4"], 0)["falha"])

    def test_fim_clipes_e_espera_na_fila(self):
        with mock.patch.dict(os.environ, {"CREW_PESADO_ID": "abc", "CREW_PESADO_ESPERA_S": "638"}):
            linha = self.codigo(["montar", "a.mp4"], 0, clipes=164, clipes_refeitos=4)
        self.assertEqual((linha["clipes_refeitos"], linha["clipes_reusados"], linha["pedido"], linha["espera_s"]), (4, 160, "abc", 638))
        self.assertGreaterEqual(linha["fim"], linha["inicio"])

    def test_hora_liberada_ao_dono_so_quando_o_entregar_passa(self):
        self.assertIn("liberado_ao_dono", self.codigo(["entregar", "a.mp4"], 0))
        self.assertNotIn("liberado_ao_dono", self.codigo(["entregar", "a.mp4"], 1))

    def test_hora_das_notas_do_dono_vem_do_arquivo_e_a_falta_dele_nao_apaga_a_linha(self):
        with tempfile.NamedTemporaryFile() as notas:
            os.utime(notas.name, (1000, 1000))
            self.assertEqual(self.codigo(["revisar", "a.mp4", "--notas", notas.name], 0)["notas_do_dono"], log_etapas.hora(1000))
        self.assertNotIn("notas_do_dono", self.codigo(["revisar", "a.mp4", "--notas", "/nao/existe.md"], 0))

    def test_medida_quebrada_nao_apaga_a_linha(self):
        with mock.patch.object(log_etapas, "do_pedido", side_effect=ValueError("ruim")):
            self.assertEqual(self.codigo(["montar", "a.mp4"], 0)["etapa"], "montar")

    def test_outros_comandos_nao_logam(self):
        self.assertEqual(self.rodar(["medir", "a.mp4"]), [])


if __name__ == "__main__":
    unittest.main()
