import os
import subprocess
import unittest
from unittest import mock

import numpy as np

from scripts.video import transcricao_pc


class Local:
    def transcribe(self, voz, **opcoes):
        return ["local"], None


def motor():
    return transcricao_pc.MotorPC("pc", "m", "r", Local)


class TranscricaoPcTest(unittest.TestCase):
    def test_desligado_usa_o_local(self):
        with mock.patch.dict(os.environ, {transcricao_pc.VARIAVEL: ""}):
            self.assertIsInstance(transcricao_pc.escolher("m", "r", Local), Local)
        with mock.patch.dict(os.environ, {transcricao_pc.VARIAVEL: "0"}):
            self.assertIsInstance(transcricao_pc.escolher("m", "r", Local), Local)

    def test_ligado_usa_o_pc(self):
        with mock.patch.dict(os.environ, {transcricao_pc.VARIAVEL: "pc"}):
            self.assertIsInstance(transcricao_pc.escolher("m", "r", Local), transcricao_pc.MotorPC)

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

    def test_falha_do_pc_cai_no_local_com_o_mesmo_resultado(self):
        for erro in (subprocess.CalledProcessError(1, "ssh"), subprocess.TimeoutExpired("ssh", 1), OSError("x"), ValueError("lixo")):
            with mock.patch.object(transcricao_pc, "_ssh", side_effect=erro):
                self.assertEqual(motor().transcribe(np.zeros(1, np.float32))[0], ["local"])

    def test_depois_da_falha_nao_tenta_o_pc_de_novo(self):
        m = motor()
        with mock.patch.object(transcricao_pc, "_ssh", side_effect=OSError("x")) as ssh:
            m.transcribe(np.zeros(1, np.float32))
            m.transcribe(np.zeros(1, np.float32))
        self.assertEqual(ssh.call_count, 1)


if __name__ == "__main__":
    unittest.main()
