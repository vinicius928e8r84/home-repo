import contextlib
import functools
import io
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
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


PASTA_DOS_VIDEOS = tempfile.TemporaryDirectory()


def tearDownModule():
    PASTA_DOS_VIDEOS.cleanup()


@functools.cache
def video_de_teste(tamanho):
    destino = Path(PASTA_DOS_VIDEOS.name) / f"{tamanho}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=s={tamanho}:r=30:d=3", "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-pix_fmt", "yuv420p", str(destino)], check=True)
    return destino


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
        voz = sum(0.07 * np.sin(2 * np.pi * f * t) for f in (60, 300, 9000)) * ((t > 0.1) & (t < 3 - silencio_no_fim))
        musica = np.stack([0.02 * np.sin(2 * np.pi * 97 * t)] * 2, axis=1)
        trab = self.raiz / "trabalho" / nome
        trab.mkdir(parents=True)
        gravar_wav(trab / "voz-pronta.wav", voz, SR)
        gravar_wav(trab / "musica.wav", musica, SR)
        gravar_wav(trab / "som.wav", 0.5 * musica + 0.8 * voz[:, None], SR)
        gravar_wav(self.raiz / "faixa.wav", self.faixa(np.arange(12 * SR) / SR), SR)
        (trab / "legendas.ass").write_text("[Events]\nDialogue: 0,0:00:01.00,0:00:02.00,Fala,,0,0,0,,oi\n", encoding="utf-8")
        (self.raiz / "partes" / f"{nome}.json").write_text(json.dumps({"saida": f"{nome}.mp4", "musica": "faixa.wav"}), encoding="utf-8")
        (self.raiz / f"{nome}-lista-de-cortes.md").write_text(CORTES, encoding="utf-8")
        shutil.copy(video_de_teste(tamanho), self.raiz / f"{nome}.mp4")

    def faixa(self, t):
        import numpy as np

        return np.stack([0.2 * np.sin(2 * np.pi * (400 + 40 * t) * t)] * 2, axis=1)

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

    def nada_sobrou(self):
        return [p.name for p in self.raiz.rglob("*tudo-v1*")] == []

    def test_mutante_medidor_de_volume_morto_para_a_juncao(self):
        from scripts.video.montar import audio

        self.parte("a")
        self.parte("b")
        ate_a_metade = subprocess.CompletedProcess([], -9, "", "[Parsed_ebur128] t: 0.1  M: -30 S: -30  I: -28.0 LUFS  LRA: 0.0 LU")
        with mock.patch.object(audio, "rodar", return_value=ate_a_metade):
            codigo, dito = self.rodar()
        self.assertEqual((codigo, self.nada_sobrou()), (1, True), dito)
        self.assertIn("volume", dito)

    def test_mutante_pico_acima_do_teto_do_montar_e_recusado(self):
        import numpy as np
        from scripts.video.juntar.som import SR
        from scripts.video.montar.audio import gravar_wav, ler_wav

        self.parte("a")
        self.parte("b")
        som = ler_wav(self.raiz / "trabalho/b/som.wav").astype(np.float64) * 0.2
        som[SR:SR + 20] = 0.9
        gravar_wav(self.raiz / "trabalho/b/som.wav", som, SR)
        codigo, dito = self.rodar()
        self.assertEqual((codigo, self.nada_sobrou()), (1, True), dito)
        self.assertIn("pico", dito)

    def test_mutante_lista_de_cortes_vazia_para_antes(self):
        self.parte("a")
        self.parte("b")
        (self.raiz / "b-lista-de-cortes.md").write_text("", encoding="utf-8")
        codigo, dito = self.rodar()
        self.assertEqual((codigo, self.nada_sobrou()), (1, True), dito)
        self.assertIn("lista de cortes de b", dito)

    def test_mutante_video_so_ganha_o_nome_depois_da_lista(self):
        self.parte("a")
        self.parte("b")
        for arquivo in ("tudo-v1-lista-de-cortes.md", "tudo-v1.mp4"):
            def falha(de, para, alvo=arquivo, renomear=Path.rename):
                if Path(para).name == alvo:
                    raise OSError("disco cheio")
                return renomear(de, para)

            with self.subTest(arquivo), mock.patch.object(Path, "rename", falha):
                codigo, dito = self.rodar()
                self.assertEqual((codigo, self.nada_sobrou()), (1, True), dito)
        self.assertEqual(self.rodar()[0], 0)

    def test_mutante_som_de_outro_tamanho_que_o_video_e_recusado(self):
        from scripts.video.juntar.som import SR
        from scripts.video.montar.audio import gravar_wav, ler_wav

        self.parte("a")
        self.parte("b")
        for nome in ("som.wav", "musica.wav", "voz-pronta.wav"):
            arquivo = self.raiz / "trabalho/b" / nome
            inteiro = ler_wav(arquivo)
            for quadros, codigo in ((-3, 1), (-1, 0)):
                with self.subTest(nome, quadros=quadros):
                    gravar_wav(arquivo, inteiro[:quadros * SR // 30], SR)
                    feito, dito = self.rodar()
                    self.assertEqual(feito, codigo, dito)
                    self.assertTrue(codigo == 0 or nome in dito, dito)
            gravar_wav(arquivo, inteiro, SR)
            (self.raiz / "tudo-v1.mp4").unlink()
            (self.raiz / "tudo-v1-lista-de-cortes.md").unlink()
            shutil.rmtree(self.raiz / "trabalho/tudo-v1")

    def som_pronto(self, *opcoes):
        from scripts.video.montar.audio import ler_wav

        self.parte("a")
        self.parte("b")
        codigo, dito = self.rodar(*opcoes)
        self.assertEqual(codigo, 0, dito)
        return ler_wav(self.raiz / "trabalho/tudo-v1/som.wav")[:, 0]

    def pesos(self, som, adianta=0.0):
        import numpy as np
        from scripts.video.juntar.som import SR
        from scripts.video.montar.audio import ler_wav

        t = np.arange(6 * SR) / SR
        voz = np.concatenate([ler_wav(self.raiz / "trabalho" / n / "voz-pronta.wav")[:, 0] for n in "ab"])
        musica = self.faixa(t + adianta)[:, 0] * np.clip(t / 2, 0, 1) * np.clip((6 - t) / 2, 0, 1)
        velha = np.sin(2 * np.pi * 97 * t)
        colunas = np.stack([voz, musica, velha], axis=1)
        pesos = np.linalg.lstsq(colunas, som, rcond=None)[0]
        return pesos, float(np.sqrt(np.mean((som - colunas @ pesos) ** 2)))

    def test_mutante_som_pronto_sem_opcao_nao_tem_adiantamento_nem_timbre(self):
        from scripts.video.montar.audio import lufs

        som = self.som_pronto()
        (voz, musica, velha), resto = self.pesos(som)
        self.assertLess(resto, 0.0003)
        self.assertAlmostEqual(musica * 0.2 / voz, 0.0125, delta=0.0005)
        self.assertLess(abs(velha), 0.0003)
        self.assertAlmostEqual(lufs(self.raiz / "trabalho/tudo-v1/som.wav"), -14.0, delta=0.2)

    def test_mutante_adiantamento_pedido_anda_so_a_musica(self):
        som = self.som_pronto("--adianta-musica", "0.75")
        self.assertLess(self.pesos(som, 0.75)[1], 0.0003)
        self.assertGreater(self.pesos(som)[1], 0.001)

    def test_mutante_timbre_pedido_mexe_no_agudo_e_no_grave_da_parte_certa(self):
        import numpy as np

        som = self.som_pronto("--timbre", "b=6,-6")
        partes = [np.abs(np.fft.rfft(som[k * 48000:(k + 1) * 48000])) for k in (1, 4)]
        agudo, grave = ([p[f] / p[300] for p in partes] for f in (9000, 60))
        self.assertAlmostEqual(agudo[1] / agudo[0], 10 ** (6 / 20), delta=0.35)
        self.assertAlmostEqual(grave[1] / grave[0], 10 ** (-6 / 20), delta=0.1)

    def test_mutante_musica_mais_longa_que_o_video_nao_volta_ao_comeco(self):
        self.assertLess(self.pesos(self.som_pronto("--adianta-musica", "0.0333333333"), 1600 / 48000)[1], 0.0003)

    def test_mutante_som_do_video_junto_passa_na_conferencia_de_compressao(self):
        import numpy as np
        from scripts.video.conferir.base import sondar
        from scripts.video.conferir.compressao import problemas_do_som
        from scripts.video.juntar.som import SR
        from scripts.video.montar.audio import gravar_wav

        self.parte("a")
        som, video = self.raiz / "chiado.wav", self.raiz / "junto.mp4"
        gravar_wav(som, np.random.default_rng(5).uniform(-0.3, 0.3, (6 * SR, 2)), SR)
        comando.fazer_video([comando.sondar(self.raiz / "a.mp4") | {"video": self.raiz / "a.mp4"}] * 2, som, video, self.raiz)
        self.assertEqual(problemas_do_som(sondar(video), video), [])

    def test_opcoes_vem_desligadas_na_linha_de_comando(self):
        args = comando.ler_args(["v", "a", "b"])
        self.assertEqual((args.adianta_musica, args.timbre), (0.0, {}))

    def test_parte_sem_musica_propria_diz_o_que_falta(self):
        self.parte("a")
        self.parte("b")
        (self.raiz / "partes/b.json").write_text(json.dumps({"saida": "b.mp4", "musica": None}), encoding="utf-8")
        codigo, dito = self.rodar()
        self.assertEqual(codigo, 1)
        self.assertIn("b nao tem musica", dito)

    def test_mutante_sigterm_no_meio_limpa_a_pasta(self):
        self.parte("a")
        self.parte("b")

        def morrer(*_):
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(5)

        with mock.patch.object(comando, "fazer_video", side_effect=morrer), self.assertRaises(SystemExit):
            self.rodar()
        self.assertTrue(self.nada_sobrou())
