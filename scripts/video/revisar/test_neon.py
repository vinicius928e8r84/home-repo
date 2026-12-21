import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.revisar import neon
from scripts.video.revisar.entrada import ErroDeRevisao

AGY_FALSO = """#!/bin/sh
printf '%s' "$2" > "$(dirname "$0")/pedido.txt"
printf '[{"t":"00:03.0","o_que":"x","conserto":"y","gravidade":"alta","tipo":"visual"}]' > "$NOTAS"
"""


class Janelas(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())

    def escrever(self, nome, dados):
        caminho = self.pasta / nome
        caminho.write_text(json.dumps(dados), encoding="utf-8")
        return caminho

    def test_margem_de_2s_junta_o_que_se_toca_e_corta_nas_pontas(self):
        arquivo = self.escrever("m.json", [{"t0": 30, "t1": 31}, {"t0": 5, "t1": 6}, {"t0": 8, "t1": 9}, {"t0": 58, "t1": 59.5}])
        self.assertEqual(neon.janelas_de(arquivo, 60), [(3, 11), (28, 33), (56, 60)])

    def test_lista_torta_e_recusada(self):
        with self.assertRaises(ErroDeRevisao):
            neon.janelas_de(self.escrever("m.json", [{"t0": 1}]), 60)

    def test_so_as_notas_das_janelas_vao_no_pedido(self):
        notas = self.escrever("n.json", [{"t": "00:05.0", "o_que": "dentro"}, {"t": "01:00.0", "o_que": "fora"}])
        self.assertEqual([n["o_que"] for n in neon.notas_das_janelas(notas, [(3, 11)])], ["dentro"])
        self.assertEqual(neon.notas_das_janelas(None, [(3, 11)]), [])

    def test_pedido_do_delta_traz_trechos_notas_e_o_que_mudou(self):
        texto = neon.pedido(neon.Rodada("v2.mp4", "out", roteiro="r.json", o_que_mudou="a legenda subiu"), [(3, 11)], ["t/trecho-01.mp4"], [{"t": "00:05.0"}])
        for esperado in ("t/trecho-01.mp4 = 3.0–11.0 s", "a legenda subiu", '"00:05.0"', "não comente fora desses trechos", "r.json"):
            self.assertIn(esperado, texto)
        self.assertNotIn("segundo passe", neon.pedido(neon.Rodada("v1.mp4", "out")))


@unittest.skipUnless(subprocess.run(["which", "ffmpeg"], capture_output=True, check=False).returncode == 0, "sem ffmpeg")
class DeVerdade(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())
        self.video = self.pasta / "v.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=12:s=160x90:r=10", "-f", "lavfi", "-i", "sine=d=12", "-g", "10", "-shortest", str(self.video)], check=True)

    def test_corte_copy_dura_a_janela(self):
        (trecho,) = neon.cortar(self.video, [(3, 8)], self.pasta / "t")
        duracao = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(trecho)], capture_output=True, text=True, check=False).stdout)
        self.assertAlmostEqual(duracao, 5, delta=1.1)

    def test_rodar_corta_chama_o_agy_e_confere_as_notas(self):
        agy = self.pasta / "h" / "bin" / "agy"
        agy.parent.mkdir(parents=True)
        agy.write_text(AGY_FALSO, encoding="utf-8")
        agy.chmod(agy.stat().st_mode | stat.S_IXUSR)
        janelas = self.pasta / "m.json"
        janelas.write_text('[{"t0": 5, "t1": 6}]', encoding="utf-8")
        pasta = self.pasta / "out"
        with mock.patch.dict(os.environ, {"AGY_HOME": str(self.pasta / "h"), "NOTAS": str(pasta / "notas.json")}):
            saida = neon.rodar(neon.Rodada(self.video, pasta, mudou_json=janelas, o_que_mudou="x"))
        self.assertEqual(json.loads(saida.read_text())[0]["gravidade"], "alta")
        self.assertTrue((pasta / "trechos" / "trecho-01.mp4").is_file())
        self.assertIn("trecho-01.mp4", (agy.parent / "pedido.txt").read_text())

    def test_sem_notas_gravadas_e_erro(self):
        agy = self.pasta / "h" / "bin" / "agy"
        agy.parent.mkdir(parents=True)
        agy.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        agy.chmod(agy.stat().st_mode | stat.S_IXUSR)
        with mock.patch.dict(os.environ, {"AGY_HOME": str(self.pasta / "h")}), self.assertRaises(ErroDeRevisao):
            neon.rodar(neon.Rodada(self.video, self.pasta / "out"))


if __name__ == "__main__":
    unittest.main()
