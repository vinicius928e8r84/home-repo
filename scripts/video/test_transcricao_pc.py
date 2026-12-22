import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from scripts.video import transcricao_pc, transcricao_trechos


def motor():
    return transcricao_pc.MotorPC("pc", "m", "r")


class TranscricaoPcTest(unittest.TestCase):
    def setUp(self):
        transcricao_pc.estado.clear()
        self.addCleanup(transcricao_pc.estado.clear)

    def ambiente(self, valor, sonda=b""):
        return mock.patch.dict(os.environ, {transcricao_pc.VARIAVEL: valor}), mock.patch.object(transcricao_pc, "_ssh", return_value=sonda)

    def test_desligado_usa_o_local(self):
        for valor in ("", "0"):
            a, b = self.ambiente(valor)
            with a, b:
                self.assertEqual(transcricao_pc.escolher("m", "r", lambda: "local"), "local")

    def test_ligado_usa_o_pc_e_sonda_que_falha_desliga(self):
        a, b = self.ambiente("pc")
        with a, b:
            self.assertIsInstance(transcricao_pc.escolher("m", "r", lambda: "local"), transcricao_pc.MotorPC)
        transcricao_pc.estado.clear()
        with mock.patch.dict(os.environ, {transcricao_pc.VARIAVEL: "pc"}), mock.patch.object(transcricao_pc, "_ssh", side_effect=subprocess.TimeoutExpired("ssh", 1)):
            self.assertEqual(transcricao_pc.escolher("m", "r", lambda: "local"), "local")

    def test_traz_as_palavras_do_pc_e_envia_o_audio_exato(self):
        voz = np.array([0.0, 1 / 32768, -0.5], np.float32)
        enviado = {}

        def ssh(host, comando, entrada, limite):
            enviado["entrada"] = entrada
            return b'log\n[[0.5, 1.0, " oi", 0.9]]'

        with mock.patch.object(transcricao_pc, "_ssh", ssh):
            segmentos, _ = motor().transcribe(voz, language="en")
        palavra = segmentos[0].words[0]
        self.assertEqual((palavra.start, palavra.end, palavra.word, palavra.probability), (0.5, 1.0, " oi", 0.9))
        self.assertTrue(enviado["entrada"].endswith(np.array([0, 1, -16384], np.int16).tobytes()))

    def test_saida_invalida_ou_falha_vira_erro_do_pc_e_desliga(self):
        casos = [subprocess.CalledProcessError(1, "ssh"), subprocess.TimeoutExpired("ssh", 1), OSError("x"), b"", b'a\n[[1, 2', b"a\nnull"]
        for caso in casos:
            transcricao_pc.estado.clear()
            efeito = {"side_effect": caso} if isinstance(caso, Exception) else {"return_value": caso}
            with mock.patch.object(transcricao_pc, "_ssh", **efeito), self.assertRaises(transcricao_pc.ErroDoPC):
                motor().transcribe(np.zeros(1, np.float32))
            self.assertTrue(transcricao_pc.estado["desligado"])

    def test_com_volta_refaz_uma_vez_e_o_perfil_passa_a_ser_o_da_cpu(self):
        a, b = self.ambiente("pc")
        chamadas = []

        def fazer():
            chamadas.append(transcricao_pc.perfil("int8"))
            if len(chamadas) == 1:
                transcricao_pc.estado["desligado"] = True
                raise transcricao_pc.ErroDoPC("x")
            return "ok"

        with a, b:
            self.assertEqual(transcricao_pc.com_volta(fazer), "ok")
        self.assertEqual(chamadas, [transcricao_pc.PERFIL_PC, "cpu-int8"])

    def test_cache_de_trechos_separa_pc_e_cpu(self):
        a, b = self.ambiente("pc")
        with a, b:
            no_pc = transcricao_trechos.configuracao()
        with mock.patch.dict(os.environ, {transcricao_pc.VARIAVEL: ""}):
            na_cpu = transcricao_trechos.configuracao()
        self.assertNotEqual(no_pc, na_cpu)
        self.assertIn(transcricao_pc.PERFIL_PC, no_pc)

    def test_o_roteiro_termina_logo_sem_esperar_o_prazo(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "faster_whisper.py").write_text(
                "class WhisperModel:\n"
                "    def __init__(self, *a, **k): pass\n"
                "    def transcribe(self, voz, **k): return [], None\n"
            )
            Path(pasta, "huggingface_hub.py").write_text("def snapshot_download(*a, **k): return ''\n")
            pedido = b'{"repositorio": "r", "revisao": "v", "opcoes": {}, "prazo": 60}\n'
            feito = subprocess.run(
                [sys.executable, "-c", transcricao_pc.ROTEIRO.decode()], input=pedido + b"\0\0",
                capture_output=True, timeout=30, env={**os.environ, "PYTHONPATH": pasta},
            )
        self.assertEqual((feito.returncode, feito.stdout), (0, b"\n[]"))

    def test_o_pc_pede_prazo_proprio_menor_que_o_do_ssh(self):
        with mock.patch.object(transcricao_pc, "_ssh", return_value=b"a\n[]") as ssh:
            motor().transcribe(np.zeros(1, np.float32))
        self.assertIn(b'"prazo": %d' % (transcricao_pc.LIMITE_S - 15), ssh.call_args.args[2])
        self.assertLess(transcricao_pc.LIMITE_S - 15, ssh.call_args.args[3])

    def test_ambiente_padrao_liga_windows_pc_so_fora_de_teste_e_ci_e_respeita_zero(self):
        with mock.patch.object(transcricao_pc, "_em_teste", return_value=False):
            self.assertEqual(transcricao_pc.ambiente_padrao({})[transcricao_pc.VARIAVEL], "windows-pc")
            self.assertEqual(transcricao_pc.ambiente_padrao({transcricao_pc.VARIAVEL: "0"})[transcricao_pc.VARIAVEL], "0")
            self.assertEqual(transcricao_pc.ambiente_padrao({transcricao_pc.VARIAVEL: "outro"})[transcricao_pc.VARIAVEL], "outro")
            self.assertNotIn(transcricao_pc.VARIAVEL, transcricao_pc.ambiente_padrao({"CI": "true"}))
            self.assertNotIn(transcricao_pc.VARIAVEL, transcricao_pc.ambiente_padrao({"PYTEST_CURRENT_TEST": "t"}))
        self.assertNotIn(transcricao_pc.VARIAVEL, transcricao_pc.ambiente_padrao({}))

    def test_origem_diz_o_motor_que_transcreveu_e_nao_a_sonda(self):
        a, b = self.ambiente("windows-pc")
        with a, b:
            usados = []
            transcricao_pc.MotorAnotado(SimpleNamespace(transcribe=lambda voz: ([], None)), usados)
            self.assertIn("nenhuma", transcricao_pc.origem(usados))
            transcricao_pc.MotorAnotado(SimpleNamespace(transcribe=lambda voz: ([], None)), usados).transcribe(None)
            self.assertEqual(transcricao_pc.origem(usados), "cpu")
            pc = transcricao_pc.MotorPC("windows-pc", "r", "v")
            with mock.patch.object(pc, "remoto", return_value=([], None)):
                transcricao_pc.MotorAnotado(pc, usados).transcribe(None)
            self.assertEqual(transcricao_pc.origem(usados), "pc (windows-pc, cuda-float16)")


if __name__ == "__main__":
    unittest.main()
