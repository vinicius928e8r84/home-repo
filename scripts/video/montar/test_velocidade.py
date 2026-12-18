import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao

FPS, SR = 30, 48000


def _P(*velocidades, base=1.09):
    pd = _padrao(ritmo__velocidade=base)
    trechos = [{"i": i, "cena": 1, **({} if v is None else {"velocidade": v})} for i, v in enumerate(velocidades)]
    return SimpleNamespace(pd=pd, trechos=trechos)


def _segs(*segundos):
    t, saida = 0.0, []
    for k, d in enumerate(segundos):
        saida.append({"k": k, "t": t, "n": round(d * FPS)})
        t += d
    return saida, t


def _com_plano(P, *segundos):
    segs, total = _segs(*segundos)
    patch = mock.patch("scripts.video.montar.velocidade.plano", return_value=(segs, total))
    patch.start()
    P._fatias_de_velocidade = None
    return segs, total, patch


@exige_numpy
class Mapa(unittest.TestCase):
    def setUp(self):
        self.parar = []
        self.addCleanup(lambda: [p.stop() for p in reversed(self.parar)])

    def plano(self, P, *segundos):
        segs, total, patch = _com_plano(P, *segundos)
        self.parar.append(patch)
        return segs, total

    def test_sem_o_campo_ou_com_o_mesmo_valor_em_todos_a_velocidade_e_uma_so(self):
        from scripts.video.montar.velocidade import uniforme
        self.assertEqual(uniforme(_P(None, None)), 1.09)
        self.assertEqual(uniforme(_P(1.2, 1.2)), 1.2)
        self.assertEqual(uniforme(SimpleNamespace(pd=_padrao())), 1.09)
        self.assertIsNone(uniforme(_P(1.09, 1.25)))
        self.assertIsNone(uniforme(_P(None, 1.25)))

    def test_o_tempo_de_saida_soma_cada_trecho_a_sua_velocidade(self):
        from scripts.video.montar.velocidade import duracao, saida, velocidade_em
        P = _P(1.0, 1.25, 1.0)
        self.plano(P, 2.0, 2.0, 2.0)
        self.assertAlmostEqual(saida(P, 2.0), 2.0)
        self.assertAlmostEqual(saida(P, 3.0), 2.0 + 1.0 / 1.25)
        self.assertAlmostEqual(saida(P, 6.0), 2.0 + 2.0 / 1.25 + 2.0)
        self.assertAlmostEqual(duracao(P, 1.0, 5.0), 1.0 + 2.0 / 1.25 + 1.0)
        self.assertEqual([velocidade_em(P, t) for t in (0.0, 1.9, 2.0, 3.9, 4.0, 5.9)], [1.0, 1.0, 1.25, 1.25, 1.0, 1.0])

    def test_velocidade_uniforme_e_so_dividir_o_tempo(self):
        from scripts.video.montar.velocidade import saida
        P = _P(None, None)
        self.assertAlmostEqual(saida(P, 5.0), 5.0 / 1.09)


@exige_numpy
class NoFiltro(unittest.TestCase):
    def setUp(self):
        self.parar = []
        self.addCleanup(lambda: [p.stop() for p in reversed(self.parar)])

    def montar(self, *velocidades, duracao=2.0):
        P = _P(*velocidades)
        P.pd.quadro.amostragem = SR
        segs, total, patch = _com_plano(P, *([duracao] * len(velocidades)))
        self.parar.append(patch)
        return P, segs, total

    def test_o_video_de_um_trecho_a_1_25_corre_a_1_25_e_os_outros_a_base(self):
        from scripts.video.montar.final import _filtro_e_som
        P, segs, total = self.montar(1.09, 1.25, 1.09)
        filtro, entrada, dur = _filtro_e_som(P, segs, total, (None, None))
        self.assertIn("(1.834862+(N-60)/(30*1.25))/TB", filtro)
        self.assertIn("(3.434862+(N-120)/(30*1.09))/TB", filtro)
        self.assertIn("(0.000000+(N-0)/(30*1.09))/TB", filtro)
        self.assertIn("if(gte(N,120)", filtro)
        self.assertAlmostEqual(dur, 2.0 / 1.09 * 2 + 2.0 / 1.25, places=6)
        self.assertEqual(entrada, ["-i", "som.wav"])

    def test_trecho_a_1_25_muda_a_duracao_do_video_contra_a_base(self):
        from scripts.video.montar.final import _filtro_e_som
        P0, segs0, total0 = self.montar(1.09, 1.09, 1.09)
        dur_base = _filtro_e_som(P0, segs0, total0, (None, None))[2]
        P, segs, total = self.montar(1.09, 1.25, 1.09)
        dur = _filtro_e_som(P, segs, total, (None, None))[2]
        self.assertLess(dur, dur_base)
        self.assertAlmostEqual(dur_base - dur, 2.0 / 1.09 - 2.0 / 1.25, places=6)

    def test_velocidade_uniforme_mantem_o_filtro_de_sempre(self):
        from scripts.video.montar.final import _filtro_e_som
        P, segs, total = self.montar(None, None)
        filtro, _, dur = _filtro_e_som(P, segs, total, (None, None))
        self.assertTrue(filtro.startswith("[0:v]setpts=(PTS+0.000000/TB)/1.09,fps=30,ass="))
        self.assertAlmostEqual(dur, 4.0 / 1.09)

    def test_o_som_de_cada_trecho_leva_o_atempo_dele(self):
        from scripts.video.montar import som
        P, segs, _ = self.montar(1.09, 1.25, 1.0)
        with mock.patch.object(som, "rodar", return_value=SimpleNamespace(returncode=0)) as rodar:
            som._tratar_e_acelerar(P, (Path("a.wav"), Path("b.wav")), segs, 6 * SR)
        cmd = rodar.call_args.args[0]
        grafo = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("atrim=start_sample=0:end_sample=96000,asetpts=PTS-STARTPTS,atempo=1.09,apad=whole_len=88073,atrim=end_sample=88073,asetpts=PTS-STARTPTS[a0]", grafo)
        self.assertIn("atrim=start_sample=96000:end_sample=192000,asetpts=PTS-STARTPTS,atempo=1.25,apad=whole_len=76800,atrim=end_sample=76800,asetpts=PTS-STARTPTS[a1]", grafo)
        self.assertIn("atrim=start_sample=192000:end_sample=288000,asetpts=PTS-STARTPTS,atempo=1.0,apad=whole_len=96000,atrim=end_sample=96000,asetpts=PTS-STARTPTS[a2]", grafo)
        self.assertIn("concat=n=3:v=0:a=1[o]", grafo)
        self.assertNotIn("-af", cmd)

    def test_som_de_velocidade_uniforme_segue_com_um_atempo_so(self):
        from scripts.video.montar import som
        P, segs, _ = self.montar(None, None)
        with mock.patch.object(som, "rodar", return_value=SimpleNamespace(returncode=0)) as rodar:
            som._tratar_e_acelerar(P, (Path("a.wav"), Path("b.wav")), segs, 4 * SR)
        cmd = rodar.call_args.args[0]
        self.assertTrue(cmd[cmd.index("-af") + 1].endswith("atempo=1.09"))
        self.assertNotIn("-filter_complex", cmd)

    def test_trechos_seguidos_na_mesma_velocidade_viram_uma_fatia_so(self):
        from scripts.video.montar.velocidade import corridas
        P, segs, _ = self.montar(1.09, 1.09, 1.25, 1.25, 1.09)
        self.assertEqual([(c["v"], c["t"], c["n0"]) for c in corridas(P, segs)], [(1.09, 0.0, 0), (1.25, 4.0, 120), (1.09, 8.0, 240)])

    def test_a_lista_declara_a_mesma_velocidade_que_o_video_corre(self):
        from scripts.video.conferir import aceleracao
        from scripts.video.montar.final import _filtro_e_som
        P, segs, total = self.montar(1.09, 1.25, 1.09)
        dur = _filtro_e_som(P, segs, total, (None, None))[2]
        with mock.patch.object(aceleracao, "plano", return_value=(segs, total)):
            self.assertAlmostEqual(aceleracao.velocidade_declarada(P), total / dur, places=9)
        self.assertEqual(aceleracao.diferenca_do_video(total / dur, total / dur + 0.005, 0.01), [])


@exige_numpy
class PlanoPedeAVelocidade(unittest.TestCase):
    def _plano_com(self, animar):
        from scripts.video.montar.plano import plano
        P = _P(1.0, 1.2)
        segs, total = _segs(2.0, 2.0)
        com = (mock.patch("scripts.video.montar.plano._pecas_do_trecho", side_effect=lambda _, k, t: [segs[k]]),
               mock.patch("scripts.video.montar.plano._zoom_e_tempo", return_value=total),
               mock.patch("scripts.video.montar.cobertura.cobrir"),
               mock.patch("scripts.video.montar.motion_plano.animar", animar))
        for c in com:
            c.start()
            self.addCleanup(c.stop)
        return P, plano

    def test_o_motion_pergunta_a_velocidade_no_meio_do_plano_sem_dar_voltas(self):
        from scripts.video.montar.velocidade import velocidade_em
        visto = []
        P, plano = self._plano_com(lambda P_, segs: visto.append(velocidade_em(P_, 3.0)))
        try:
            plano(P)
        except RecursionError:
            self.fail("o plano pediu a velocidade enquanto se montava e voltou a se montar sem fim")
        self.assertEqual(visto, [1.2])

    def test_plano_que_falha_no_motion_nao_fica_guardado(self):
        def quebrar(P_, segs):
            raise ValueError("motion quebrado")
        P, plano = self._plano_com(quebrar)
        with self.assertRaises(ValueError):
            plano(P)
        self.assertIsNone(P._plano)


@exige_numpy
@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "precisa do ffmpeg")
class NoFfmpeg(unittest.TestCase):
    def duracao(self, arquivo):
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", arquivo], capture_output=True, text=True, check=True)
        return float(r.stdout)

    def test_o_grafo_gerado_roda_e_da_a_duracao_da_soma_dos_trechos(self):
        from scripts.video.montar import velocidade
        P = _P(1.0, 1.25, 1.0)
        P.pd.quadro.amostragem = SR
        P.pd.som.tratar = "anull"
        segs, total, patch = _com_plano(P, 2.0, 2.0, 2.0)
        self.addCleanup(patch.stop)
        esperado = 4.0 + 2.0 / 1.25
        with tempfile.TemporaryDirectory() as pasta:
            video, voz = f"{pasta}/v.mp4", f"{pasta}/a.wav"
            fonte = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi"]
            subprocess.run(fonte + ["-i", f"testsrc=s=160x90:r={FPS}:d=6", "-filter_complex", f"[0:v]{velocidade.setpts_da_saida(P, segs)},fps={FPS}[v]", "-map", "[v]", "-c:v", "libx264", video], check=True)
            subprocess.run(fonte + ["-i", f"sine=d=6:r={SR}", "-filter_complex", velocidade.filtro_de_voz(P, segs, 6 * SR), "-map", "[o]", voz], check=True)
            self.assertAlmostEqual(self.duracao(video), esperado, delta=0.05)
            self.assertAlmostEqual(self.duracao(voz), esperado, delta=0.05)

    def test_cada_fatia_sai_com_o_tamanho_exato_e_a_voz_nao_anda_em_relacao_a_imagem(self):
        from scripts.video.montar import velocidade
        velocidades = [1.0, 1.117, 1.05, 1.167, 1.0, 1.1, 1.05, 1.117] * 3
        P = _P(*velocidades)
        P.pd.quadro.amostragem = SR
        P.pd.som.tratar = "anull"
        segs, total, patch = _com_plano(P, *([1.3] * len(velocidades)))
        self.addCleanup(patch.stop)
        esperado = sum(1.3 / v for v in velocidades)
        with tempfile.TemporaryDirectory() as pasta:
            voz = f"{pasta}/a.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=d={total}:r={SR}", "-filter_complex", velocidade.filtro_de_voz(P, segs, round(total * SR)), "-map", "[o]", voz], check=True)
            self.assertAlmostEqual(self.duracao(voz), esperado, delta=0.003)
