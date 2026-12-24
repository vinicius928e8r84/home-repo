import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.juntar import comando
from scripts.video.juntar.test_textos import CORTES
from scripts.video.montar.exige_numpy import exige_numpy


class Filho(unittest.TestCase):
    def test_mutante_filho_morto_vira_erro_e_nao_espera(self):
        with self.assertRaisesRegex(comando.ErroDeJuntar, "morreu"):
            comando.filho(["bash", "-c", "kill -9 $$"], "teste")

    def test_filho_que_nao_acaba_e_parado(self):
        with mock.patch.object(comando, "LIMITE_S", 0.2), self.assertRaisesRegex(comando.ErroDeJuntar, "parado"):
            comando.filho(["sleep", "30"], "teste")


@exige_numpy
@unittest.skipUnless(shutil.which("ffmpeg"), "sem ffmpeg")
class Juntar(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        (self.raiz / "partes").mkdir()

    def parte(self, nome, silencio_no_fim=0.4, tamanho="64x36"):
        import numpy as np
        from scripts.video.juntar.som import SR
        from scripts.video.montar.audio import gravar_wav

        t = np.arange(3 * SR) / SR
        voz = 0.2 * np.sin(2 * np.pi * 300 * t) * ((t > 0.1) & (t < 3 - silencio_no_fim))
        musica = np.stack([0.02 * np.sin(2 * np.pi * 97 * t)] * 2, axis=1)
        trab = self.raiz / "trabalho" / nome
        trab.mkdir(parents=True)
        gravar_wav(trab / "voz-pronta.wav", voz, SR)
        gravar_wav(trab / "musica.wav", musica, SR)
        gravar_wav(trab / "som.wav", 0.5 * musica + 0.8 * voz[:, None], SR)
        gravar_wav(self.raiz / "faixa.wav", np.concatenate([musica] * 4), SR)
        (trab / "legendas.ass").write_text("[Events]\nDialogue: 0,0:00:01.00,0:00:02.00,Fala,,0,0,0,,oi\n", encoding="utf-8")
        (self.raiz / "partes" / f"{nome}.json").write_text(json.dumps({"saida": f"{nome}.mp4", "musica": "faixa.wav"}), encoding="utf-8")
        (self.raiz / f"{nome}-lista-de-cortes.md").write_text(CORTES, encoding="utf-8")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=s={tamanho}:r=30:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(self.raiz / f"{nome}.mp4")], check=True)

    def rodar(self, *mais):
        fora, erro = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(fora), contextlib.redirect_stderr(erro):
            codigo = comando.main(["tudo-v1", "a", "b", "--raiz", str(self.raiz), *mais])
        return codigo, fora.getvalue() + erro.getvalue()

    def test_junta_video_som_legenda_e_lista(self):
        self.parte("a")
        self.parte("b")
        codigo, dito = self.rodar()
        self.assertEqual(codigo, 0, dito)
        self.assertEqual(comando.sondar(self.raiz / "tudo-v1.mp4")["quadros"], 180)
        self.assertIn("0:00:04.00", (self.raiz / "trabalho/tudo-v1/legendas.ass").read_text(encoding="utf-8"))
        self.assertIn("00:04.50", (self.raiz / "tudo-v1-lista-de-cortes.md").read_text(encoding="utf-8"))

    def test_mutante_pausa_curta_na_emenda_avisa(self):
        self.parte("a", silencio_no_fim=0.1)
        self.parte("b")
        self.assertRegex(self.rodar()[1], r"aviso: emenda em 00:03.00: 0\.2\d s")

    def test_pausa_no_tamanho_nao_avisa(self):
        self.parte("a", silencio_no_fim=0.5)
        self.parte("b")
        self.assertNotIn("aviso", self.rodar()[1])

    def test_nao_sobrescreve_versao_que_existe(self):
        self.parte("a")
        self.parte("b")
        (self.raiz / "tudo-v1.mp4").write_text("do dono", encoding="utf-8")
        self.assertEqual(self.rodar()[0], 1)
        self.assertEqual((self.raiz / "tudo-v1.mp4").read_text(encoding="utf-8"), "do dono")

    def test_falha_no_meio_nao_deixa_nada_para_tras(self):
        self.parte("a")
        self.parte("b")
        with mock.patch.object(comando, "fazer_video", side_effect=comando.ErroDeJuntar("morreu")):
            self.assertEqual(self.rodar()[0], 1)
        self.assertFalse((self.raiz / "trabalho/tudo-v1").exists() or (self.raiz / "tudo-v1.mp4").exists())

    def test_formatos_diferentes_e_parte_incompleta_param_antes(self):
        self.parte("a")
        self.parte("b", tamanho="128x72")
        self.assertIn("outro formato", self.rodar()[1])
        (self.raiz / "trabalho/b/som.wav").unlink()
        self.assertIn("faltam", self.rodar()[1])

    def test_opcoes_deste_video_vem_desligadas(self):
        args = comando.ler_args(["v", "a", "b"])
        self.assertEqual((args.adianta_musica, args.timbre), (0.0, {}))

    def test_timbre_muda_so_a_parte_pedida(self):
        import numpy as np
        from scripts.video.juntar import som

        self.parte("a")
        trab = self.raiz / "trabalho/a"
        igual, _, _ = som.sem_a_musica(trab, som.SR)
        outro, _, _ = som.sem_a_musica(trab, som.SR, (6.0, -6.0))
        self.assertGreater(float(np.abs(outro - igual).max()), 0.001)
