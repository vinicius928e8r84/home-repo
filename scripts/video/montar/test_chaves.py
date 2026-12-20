import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.base import final_video
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao
from scripts.video.montar.test_velocidade import _com_plano

TEM_FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


def _P(*velocidades):
    pd = _padrao()
    return SimpleNamespace(pd=pd, trechos=[{"i": i, "cena": 1, "velocidade": v} for i, v in enumerate(velocidades)])


def chaves_do_arquivo(arq):
    r = subprocess.run(["ffprobe", "-v", "error", "-skip_frame", "nokey", "-select_streams", "v:0", "-show_entries", "frame=pts_time", "-of", "default=nw=1:nk=1", str(arq)],
                       capture_output=True, text=True, check=True)
    return [float(x) for x in r.stdout.split()]


def comeco_sem_chave(arq, comecos, fps=30):
    chaves = chaves_do_arquivo(arq)
    return [t for t in comecos if not any(abs(c - t) <= 0.5 / fps + 1e-6 for c in chaves)]


def codificar(destino, comecos, com_chaves, P):
    from scripts.video.montar.final import chaves_das_pecas
    extra = chaves_das_pecas(P, [{"t": t} for t in comecos]) if com_chaves else []
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=30:duration=12"]
    cmd += ["-vf", "format=yuv420p"] + final_video(P.pd)[:4] + ["-crf", "30", "-pix_fmt", "yuv420p", "-threads", "1"] + extra + [str(destino)]
    subprocess.run(cmd, check=True)


@exige_numpy
class ChavesDasPecas(unittest.TestCase):
    def setUp(self):
        self.parar = []
        self.addCleanup(lambda: [p.stop() for p in reversed(self.parar)])

    def plano(self, P, *segundos):
        segs, total, patch = _com_plano(P, *segundos)
        self.parar.append(patch)
        return segs, total

    def test_o_padrao_nao_forca_intervalo_fixo_entre_chaves(self):
        self.assertNotIn("-g", final_video(_padrao()))

    def test_uma_chave_no_comeco_de_cada_peca_na_hora_da_saida(self):
        from scripts.video.montar.final import chaves_das_pecas
        P = _P(1.0, 1.25, 1.0)
        segs, _ = self.plano(P, 2.0, 2.0, 2.0)
        cmd = chaves_das_pecas(P, segs)
        self.assertEqual(cmd[0], "-force_key_frames")
        tempos = [float(x) for x in cmd[1].split(",")]
        esperado = [0.0, 2.0, 2.0 + 2.0 / 1.25]
        for t, e in zip(tempos, esperado):
            self.assertAlmostEqual(t, max(e - 0.5 / 30, 0.0), places=3)
        self.assertEqual(len(tempos), 3)

    def test_na_amostra_os_tempos_contam_a_partir_do_inicio_da_janela(self):
        from scripts.video.montar.final import chaves_das_pecas
        P = _P(1.0, 1.0, 1.0)
        segs, _ = self.plano(P, 2.0, 2.0, 2.0)
        tempos = [float(x) for x in chaves_das_pecas(P, segs[1:], 2.0)[1].split(",")]
        self.assertAlmostEqual(tempos[0], 0.0, places=3)
        self.assertAlmostEqual(tempos[1], 2.0 - 0.5 / 30, places=3)

    def test_o_comando_do_final_leva_as_chaves(self):
        from scripts.video.montar import final as modulo
        P = _P(1.0, 1.0)
        segs, total = self.plano(P, 2.0, 2.0)
        with tempfile.TemporaryDirectory() as d:
            P.trab, P.saida = Path(d), Path(d) / "s" / "p.mp4"
            (P.trab / "legendas.ass").write_text("x")
            (P.trab / "som.wav").write_text("x")
            for p in segs:
                p["arq"] = P.trab / "c.mp4"
            with mock.patch.object(modulo, "plano", return_value=(segs, total)), mock.patch.object(modulo, "_clipes_da_saida", return_value=segs), \
                    mock.patch.object(modulo, "rodar", return_value=SimpleNamespace(returncode=1)) as rodar:
                with self.assertRaises(modulo.ErroDeMontagem):
                    modulo.final(P, 0.0, 4.0)
        cmd = rodar.call_args.args[0]
        self.assertIn("-force_key_frames", cmd)
        self.assertLess(cmd.index("-force_key_frames"), cmd.index("-movflags"))


@unittest.skipUnless(TEM_FFMPEG, "sem ffmpeg")
@exige_numpy
class ChavesNoArquivo(unittest.TestCase):
    COMECOS = [3.2, 5.7, 8.45]

    def test_cada_comeco_de_peca_e_um_quadro_chave_no_arquivo(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "a.mp4"
            codificar(arq, self.COMECOS, True, _P(1.0))
            self.assertEqual(comeco_sem_chave(arq, self.COMECOS), [])

    def test_comeco_fora_da_grade_de_milissegundos_tem_chave(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "a.mp4"
            codificar(arq, [3.2171], True, _P(1.0))
            self.assertEqual(comeco_sem_chave(arq, [3.2171]), [])

    def test_mutante_sem_chave_no_comeco_da_peca_e_pego(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "m.mp4"
            codificar(arq, self.COMECOS, False, _P(1.0))
            self.assertEqual(comeco_sem_chave(arq, self.COMECOS), self.COMECOS)

    def test_mutante_chave_so_na_primeira_peca_e_pego(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "m.mp4"
            codificar(arq, self.COMECOS[:1], True, _P(1.0))
            self.assertEqual(comeco_sem_chave(arq, self.COMECOS), self.COMECOS[1:])
