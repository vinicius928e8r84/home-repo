import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.video.montar.exige_numpy import exige_numpy

RAIZ = Path(__file__).resolve().parents[3]
SILENCIO = '{"ditas": 0, "palavras": [], "erro_acustico": null, "frases": []}'
GRUPOS = "compressao,som,fundo,revelacao,dono,regras,estilo"


def rodar(video, pasta, paralelo):
    Path(pasta, "ouvido.json").write_text(SILENCIO, encoding="utf-8")
    saida, relatorio = os.path.join(pasta, f"{paralelo}.json"), os.path.join(pasta, f"{paralelo}.md")
    cmd = [sys.executable, "-m", "scripts.video", "conferir", video, "--so", GRUPOS, "--paralelo", str(paralelo), "--saida", saida, "--relatorio", relatorio, "--cache", os.path.join(pasta, f"cache{paralelo}"), "--ouvido", os.path.join(pasta, "ouvido.json")]
    feito = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, check=False, env={**os.environ, "PYTHONPATH": str(RAIZ)})
    return feito.returncode, feito.stdout, Path(saida).read_text(encoding="utf-8"), Path(relatorio).read_text(encoding="utf-8")


@exige_numpy
@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "precisa do ffmpeg")
class RelatorioIgual(unittest.TestCase):
    def test_em_paralelo_sai_o_mesmo_relatorio_que_em_sequencia(self):
        with tempfile.TemporaryDirectory() as pasta:
            video = os.path.join(pasta, "v.mp4")
            ruido = "anoisesrc=d=3:c=white:r=48000:a=0.36:seed=1"
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=1920x1080:r=30:d=3", "-f", "lavfi", "-i", ruido, "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", video], check=True)
            em_sequencia, em_paralelo = rodar(video, pasta, 1), rodar(video, pasta, 3)
        self.assertEqual(em_sequencia, em_paralelo)
        self.assertIn("## estilo", em_paralelo[3])
        itens = [(i["grupo"], i["nome"]) for i in json.loads(em_paralelo[2])["itens"]]
        self.assertEqual(len(itens), len(set(itens)))


if __name__ == "__main__":
    unittest.main()
