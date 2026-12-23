import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import cv2
import numpy as np

from scripts.video.montar import leve, previa, video
from scripts.video.montar.base import FF, ErroDeMontagem, com_cano_largo
from scripts.video.montar.imagem import fechar_rgb, quantos_quadros
from scripts.video.montar.test_final_blocos import _com_cenas

COR = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]


def _pd():
    return SimpleNamespace(quadro=SimpleNamespace(largura=1920, altura=1080, fps=30), codificacao=SimpleNamespace(cor=COR))


def _fonte(pasta, tamanho="1920x1080", quadros=5):
    arq = Path(pasta) / f"{tamanho}.mp4"
    subprocess.run(FF + ["-y", "-f", "lavfi", "-i", f"testsrc2=s={tamanho}:r=30", "-frames:v", str(quadros), "-pix_fmt", "yuv420p"] + COR + [str(arq)], check=True)
    return arq


def _yuv(arq, filtro):
    r = subprocess.run(FF + ["-i", str(arq), "-frames:v", "1", "-vf", filtro + "format=yuv420p", "-f", "rawvideo", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.uint8).astype(int)


class Pasta(unittest.TestCase):
    def _aplicada(self, cenas):
        P = _com_cenas("a")
        P.saida, P.trab, P.clipes_dir, P.cenas = Path("/x/v.mp4"), Path("/t"), Path("/t/clipes"), cenas
        previa.aplicar(P)
        return P

    def test_clipe_leve_nunca_cai_na_pasta_do_final(self):
        P = self._aplicada({1: {}})
        self.assertTrue(leve.vale(P))
        self.assertEqual(P.clipes_dir, Path("/t/clipes-rascunho"))

    def test_cena_com_camada_segue_nos_clipes_cheios(self):
        P = self._aplicada({1: {"camada": "x"}})
        self.assertFalse(leve.vale(P))
        self.assertEqual(P.clipes_dir, Path("/t/clipes"))

    def test_sem_rascunho_nada_e_leve(self):
        self.assertFalse(leve.vale(_com_cenas("a")))


class Comando(unittest.TestCase):
    P = SimpleNamespace(pd=_pd())

    def test_encolhe_no_fim_do_filtro_e_troca_a_codificacao(self):
        cmd = leve._comando(self.P, ["ffmpeg", "-filter_complex", "[0:v]crop=1:1,format=yuv420p[v]", "-map", "[v]", "-crf", "0"])
        self.assertEqual(cmd[2], "[0:v]crop=1:1,scale=1280:720:flags=fast_bilinear,format=yuv420p[v]")
        self.assertNotIn("0", cmd)
        self.assertIn("ultrafast", cmd)

    def test_filtro_desconhecido_para_em_vez_de_sair_errado(self):
        with self.assertRaises(ErroDeMontagem):
            leve._comando(self.P, ["ffmpeg", "-filter_complex", "[0:v]null[v]", "-map", "[v]"])


class Quadros(unittest.TestCase):
    def test_ida_e_volta_guarda_a_cor_e_o_numero_de_quadros(self):
        with tempfile.TemporaryDirectory() as tmp:
            fonte, sai = _fonte(tmp), Path(tmp) / "sai.mp4"
            entrada, saida = leve._abrir(_pd(), fonte, 0.0, 5), leve._escritor(_pd(), sai)
            while (q := leve._ler(entrada, leve.TAMANHO)) is not None:
                saida.stdin.write(cv2.cvtColor(q, cv2.COLOR_RGB2YUV_I420))
            saida.stdin.close()
            fechar_rgb(entrada)
            self.assertEqual(saida.wait(), 0)
            self.assertEqual(quantos_quadros(sai), 5)
            self.assertLess(np.abs(_yuv(sai, "") - _yuv(fonte, "scale=1280:720,")).mean(), 4)

    def test_fonte_que_nao_e_1080p_nao_embaralha(self):
        with tempfile.TemporaryDirectory() as tmp:
            grande, pequena = (_fonte(tmp, t) for t in ("1920x1080", "2560x1440"))
            for arq in (grande, pequena):
                proc = leve._abrir(_pd(), arq, 0.0, 5)
                lidos = 0
                while leve._ler(proc, leve.TAMANHO) is not None:
                    lidos += 1
                fechar_rgb(proc)
                self.assertEqual(lidos, 5)

    def test_placa_e_quadro_voltam_com_a_mesma_cor(self):
        cor709 = np.full((1080, 1920, 3), (40, 120, 200), np.uint8)
        yuv = cv2.cvtColor(leve._placa_leve(cor709), cv2.COLOR_RGB2YUV_I420)
        r, g, b = 40, 120, 200
        y = 16 + 219 / 255 * (0.2126 * r + 0.7152 * g + 0.0722 * b)
        self.assertAlmostEqual(float(yuv[0, 0]), y, delta=1.5)


class Gravar(unittest.TestCase):
    def test_clipe_cheio_pronto_e_so_encolhido(self):
        with tempfile.TemporaryDirectory() as tmp:
            P = SimpleNamespace(pd=_pd(), trab=Path(tmp))
            (P.trab / "clipes").mkdir()
            cheio = P.trab / "clipes" / "a.mp4"
            _fonte(tmp).rename(cheio)
            sai = Path(tmp) / "sai.mp4"
            with mock.patch.object(leve, "_mapa_leve", side_effect=AssertionError):
                self.assertTrue(leve.gravar(P, ({"n": 5}, Path("/outra/a.mp4"), None), sai))
            self.assertEqual(quantos_quadros(sai), 5)

    def test_mapa_com_motion_sai_inteiro_e_nao_deixa_o_grande(self):
        with tempfile.TemporaryDirectory() as tmp:
            P, sai = SimpleNamespace(pd=_pd(), trab=Path(tmp)), Path(tmp) / "sai.mp4"

            def cheio(_P, _p, destino):
                _fonte(tmp).rename(destino)
                return True
            with mock.patch.object(leve.compor, "gravar_mapa", cheio):
                self.assertTrue(leve.gravar(P, ({"n": 5, "mot": 1}, Path("a.mp4"), None), sai))
            self.assertEqual([a.name for a in Path(tmp).glob("*.mp4")], ["sai.mp4"])


def _finge(P, item):
    return "ruim" if item[0]["n"] == 2 else None


class Processos(unittest.TestCase):
    def test_devolve_so_os_que_falharam_e_anda_em_todos(self):
        feitos = []
        with mock.patch.object(video, "ProcessPoolExecutor", _NoMesmo), mock.patch.object(video, "_gravar_um", _finge), mock.patch.dict(video._DO_PROCESSO, P="P"):
            ruins = video._gravar_todos("P", [({"n": n}, None, ["x"]) for n in (1, 2, 3)], 2, lambda: feitos.append(1))
        self.assertEqual((ruins, len(feitos)), (["ruim"], 3))


class _NoMesmo:
    def __init__(self, _n, mp_context, initializer, initargs):
        del mp_context, initializer, initargs

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def submit(self, f, item):
        from concurrent.futures import Future
        r = Future()
        r.set_result(f(item))
        return r


class Cano(unittest.TestCase):
    def test_alarga_e_ignora_processo_sem_cano(self):
        proc = com_cano_largo(subprocess.Popen(["true"], stdout=subprocess.PIPE))
        proc.communicate()
        self.assertEqual(proc.returncode, 0)
        falso = SimpleNamespace(stdin=None, stdout=object())
        self.assertIs(com_cano_largo(falso), falso)


if __name__ == "__main__":
    unittest.main()
