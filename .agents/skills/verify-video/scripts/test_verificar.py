import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jornada
import verificar


class Portas(unittest.TestCase):
    def test_a_porta_escolhida_nunca_e_do_dono(self):
        with mock.patch("verificar.socket.socket") as soquete:
            soquete.return_value.__enter__.return_value.getsockname.side_effect = [("127.0.0.1", 4388), ("127.0.0.1", 8446), ("127.0.0.1", 41000)]
            self.assertEqual(verificar.porta_livre(), 41000)

    def test_recusa_porta_do_dono(self):
        for porta in jornada.VIVAS:
            with self.assertRaises(SystemExit):
                jornada.recusar_porta_viva(porta)
        jornada.recusar_porta_viva(41000)

    def test_porta_real_e_livre(self):
        self.assertNotIn(verificar.porta_livre(), jornada.VIVAS)


class Corrida(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        patcher = mock.patch.object(verificar, "RAIZ", Path(self.pasta.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.pasta.cleanup)

    def corrida_com_servidor(self):
        raiz = Path(self.pasta.name) / "c1"
        (raiz / "evidencias").mkdir(parents=True)
        (raiz / "evidencias" / "prova.png").write_bytes(b"x")
        (raiz / "kit").mkdir()
        filho = subprocess.Popen(["sleep", "60"], start_new_session=True)
        self.addCleanup(lambda: filho.poll() is None and os.killpg(filho.pid, signal.SIGKILL))
        verificar.gravar({"corrida": "c1", "raiz": str(raiz), "portas": {"lavish": 41001}, "pids": {"kit": filho.pid}})
        return raiz, filho

    def test_subir_recusa_corrida_que_ja_existe(self):
        (Path(self.pasta.name) / "c1").mkdir()
        with self.assertRaises(SystemExit) as erro:
            verificar.subir("c1", Path("."))
        self.assertIn("já existe", str(erro.exception))

    def test_limpar_mata_o_que_subiu_e_guarda_a_evidencia(self):
        raiz, filho = self.corrida_com_servidor()
        with mock.patch.object(verificar, "parar_lavish") as parar:
            self.assertEqual(verificar.limpar("c1"), 0)
        parar.assert_called_once()
        filho.wait(timeout=5)
        self.assertFalse((raiz / "kit").exists())
        self.assertTrue((raiz / "evidencias" / "prova.png").is_file())

    def test_limpar_nao_para_o_lavish_do_dono(self):
        raiz, _ = self.corrida_com_servidor()
        verificar.gravar({"corrida": "c1", "raiz": str(raiz), "portas": {"lavish": 4388}, "pids": {}})
        with mock.patch.object(verificar, "parar_lavish") as parar:
            verificar.limpar("c1")
        parar.assert_not_called()

    def test_ler_corrida_que_nao_existe_diz_o_conserto(self):
        with self.assertRaises(SystemExit) as erro:
            verificar.ler("nada")
        self.assertIn("subir nada", str(erro.exception))


class Ambiente(unittest.TestCase):
    def test_o_lavish_e_os_dados_vao_para_a_pasta_da_corrida(self):
        env = jornada.ambiente_da_corrida({"raiz": "/tmp/verify-video/x", "portas": {"lavish": 41002}})
        self.assertEqual(env["LAVISH_AXI_PORT"], "41002")
        self.assertTrue(env["LAVISH_AXI_STATE_DIR"].startswith("/tmp/verify-video/x/"))
        self.assertTrue(env["VIDEO_DADOS"].startswith("/tmp/verify-video/x/"))

    def test_treino_so_existe_onde_o_codigo_existe(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertFalse(verificar.tem_treino(pasta))
            servidor = Path(pasta) / "scripts" / "video" / "prototipo_treino3" / "servidor.py"
            servidor.parent.mkdir(parents=True)
            servidor.write_text("")
            self.assertTrue(verificar.tem_treino(pasta))


if __name__ == "__main__":
    unittest.main()
