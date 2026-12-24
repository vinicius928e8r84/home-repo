import fcntl
import multiprocessing
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import cv2
import numpy as np

from scripts.video.montar import cursor, dono, leve, placa, previa, video
from scripts.video.montar.base import FF, ErroDeMontagem, com_cano_largo
from scripts.video.montar.imagem import fechar_rgb, quantos_quadros
from scripts.video.montar.test_final_blocos import _com_cenas
from scripts.video.montar.test_portadas import _padrao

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


SEM_FFMPEG = unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "sem ffmpeg")


@SEM_FFMPEG
class Quadros(unittest.TestCase):
    def test_ida_e_volta_guarda_a_cor_e_o_numero_de_quadros(self):
        with tempfile.TemporaryDirectory() as tmp:
            fonte, sai = _fonte(tmp), Path(tmp) / "sai.mp4"
            entrada, saida = leve._abrir(_pd(), fonte, 0.0, 5), leve._escritor(_pd(), sai)
            while (q := leve._ler(entrada)) is not None:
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
                while leve._ler(proc) is not None:
                    lidos += 1
                fechar_rgb(proc)
                self.assertEqual(lidos, 5)

    def test_placa_e_quadro_voltam_com_a_mesma_cor(self):
        cor709 = np.full((1080, 1920, 3), (40, 120, 200), np.uint8)
        yuv = cv2.cvtColor(leve._placa_leve(cor709), cv2.COLOR_RGB2YUV_I420)
        r, g, b = 40, 120, 200
        y = 16 + 219 / 255 * (0.2126 * r + 0.7152 * g + 0.0722 * b)
        self.assertAlmostEqual(float(yuv[0, 0]), y, delta=1.5)


@SEM_FFMPEG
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


class ProcessoMorto(unittest.TestCase):
    def test_vira_erro_de_montagem_com_os_clipes_que_faltam(self):
        P = _com_cenas("a")
        P.pd.codificacao = SimpleNamespace(fios=1, memoria_clipe_mb=100)
        with tempfile.TemporaryDirectory() as tmp:
            P.clipes_dir = Path(tmp)
            fila = [({"n": 1}, Path(tmp) / "falta.mp4", ["x"])]
            with mock.patch.object(video, "_fila", return_value=(fila, fila)), mock.patch.object(video, "Andamento"), \
                    mock.patch.object(video, "_gravar_todos", side_effect=video.BrokenProcessPool()), self.assertRaisesRegex(ErroDeMontagem, "falta.mp4"):
                video.video(P)


def _gravar_placa(pasta, barreira, saida):
    P = SimpleNamespace(trab=Path(pasta), fontes={0: SimpleNamespace(video="v.mp4")}, pd=SimpleNamespace(mapa=SimpleNamespace(quadros_da_placa=1)))
    original = placa.Image.Image.save

    def salvar(self, *a, **k):
        original(self, *a, **k)
        barreira.wait(20)
    with mock.patch.object(placa, "_um_quadro", return_value=np.zeros((4, 4, 3), np.uint8)), mock.patch.object(placa.Image.Image, "save", salvar), \
            mock.patch.object(placa, "threading", SimpleNamespace(get_ident=lambda: 1)):
        try:
            placa.placa(P, {"fonte": 0, "inicio": 0.0, "fim": 1.0, "i": 0})
            saida.put("ok")
        except OSError as erro:
            saida.put(repr(erro))


class PlacaEntreProcessos(unittest.TestCase):
    def test_dois_processos_gravam_a_mesma_placa_sem_se_atropelar(self):
        c = multiprocessing.get_context("spawn")
        with tempfile.TemporaryDirectory() as tmp:
            barreira, saida = c.Barrier(2), c.Queue()
            ps = [c.Process(target=_gravar_placa, args=(tmp, barreira, saida)) for _ in range(2)]
            for p in ps:
                p.start()
            self.assertEqual([saida.get(timeout=30) for _ in ps], ["ok", "ok"])
            for p in ps:
                p.join()


FUNDO, DONO, FIM = (40, 120, 200), [1500, 700, 1800, 1080], 12
CURSOR = (1502, 800)


def _gravacao(pasta):
    arq = Path(pasta) / "gravacao.mp4"
    claro, _ = cursor.molde(_padrao().mapa.cursor.forma)
    h, w = claro.shape
    cmd = FF + ["-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-r", "30", "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-qp", "0",
                "-preset", "ultrafast"] + COR + [str(arq)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(FIM):
        q = np.full((1080, 1920, 3), FUNDO, np.uint8)
        q[200:400, 300:900] = (220, 220, 60)
        if i % 4 == 0:
            q[620 + i:1080, 1520:1780] = (150, 90, 70)
            q[CURSOR[1]:CURSOR[1] + h, CURSOR[0]:CURSOR[0] + w] = np.where(claro[..., None], 255, 0)
        proc.stdin.write(q.tobytes())
    proc.stdin.close()
    proc.wait()
    return arq


class BuscaDoCursor(unittest.TestCase):
    def _bruta(self, img, cur):
        claro, escuro = cursor.molde(cur.forma)
        h, w = claro.shape
        brilho = (img >= cur.claro).all(axis=2)
        jan = np.lib.stride_tricks.sliding_window_view(brilho, (h, w))
        acertos, enganos = (jan & claro).sum(axis=(2, 3)), (jan & escuro).sum(axis=(2, 3))
        ys, xs = np.nonzero((acertos >= cur.acerto * claro.sum()) & (enganos <= cur.engano * escuro.sum()))
        return [[int(x), int(y), int(x) + w, int(y) + h] for y, x in zip(ys, xs)]

    def test_acha_o_mesmo_que_a_conta_completa_mesmo_com_ruido(self):
        cur, r, achados = _padrao().mapa.cursor, np.random.default_rng(7), 0
        claro, _ = cursor.molde(cur.forma)
        h, w = claro.shape
        for i in range(60):
            img = r.integers(0, (60, 256)[i % 2], (70, 90, 3)).astype(np.uint8)
            for _ in range(i % 3):
                y, x = int(r.integers(0, 70 - h)), int(r.integers(0, 90 - w))
                img[y:y + h, x:x + w] = np.where(claro[..., None], 255, 10)
            img = np.where(r.random((70, 90, 1)) < 0.03, 255 - img, img)
            esperado = self._bruta(img, cur)
            achados += len(esperado)
            self.assertEqual(cursor.achar_cursor(img, cur), esperado)
        self.assertGreater(achados, 20)


@SEM_FFMPEG
class ComposicaoReduzida(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.pasta.cleanup)
        cls.video = _gravacao(cls.pasta.name)

    def _P(self):
        pd = _padrao()
        pd.mapa.fundo, pd.mapa.sem_aviso = list(FUNDO), []
        t = {"i": 0, "cena": 1, "fonte": 0, "inicio": 0.0, "fim": FIM / 30}
        P = SimpleNamespace(pd=pd, trab=Path(self.pasta.name), cfg={}, trechos=[t], fontes={0: SimpleNamespace(video=self.video)}, cenas={1: {}}, telas={"mapa": {"zoom": "dono"}})
        P._geo = {leve.chave_do_trecho(P, t): {"dono": DONO, "zoom_ok": True, "dx": 0, "dy": 0, "nota": 1.0}}
        P._rev = {1: {"els": [{"caixa": [300, 200, 600, 400], "alfa": 1.0, "t": 100.0}]}}
        return P

    def _par(self, zoom=1.0):
        P, p = self._P(), {"k": 0, "j": 0, "cena": 1, "fonte": 0, "tela": "mapa", "zoom": zoom, "f0": 0, "n": FIM, "t": 0.0, "arq": Path("a.mp4")}
        cheio, curto = P.trab / "cheio.mp4", P.trab / "curto.mp4"
        self.assertTrue(leve.compor.gravar_mapa(P, p, cheio))
        self.assertTrue(leve._mapa_leve(P, p, curto))
        self.assertEqual(quantos_quadros(curto), FIM)
        a, b = (_yuv(x, f)[:1280 * 720].reshape(720, 1280) for x, f in ((cheio, "scale=1280:720:flags=area,"), (curto, "")))
        return a, b

    def test_revelacao_e_dono_batem_com_o_cheio_encolhido(self):
        for zoom in (1.0, 1.12):
            with self.subTest(zoom=zoom):
                a, b = self._par(zoom)
                dif = np.abs(a - b)
                self.assertLessEqual(np.median(dif), 1)
                self.assertLess((dif > 2).mean(), 0.02)
                self.assertLess((dif > 12).mean(), 0.003)

    def test_silhueta_fina_sobrevive_igual_no_tamanho_menor(self):
        P = self._P()
        grande = np.full((360, 360, 3), FUNDO, np.uint8)
        grande[90:330, 120:240] = 150
        grande[150:159, 240:300] = 150
        pequena = cv2.resize(grande, (240, 240), interpolation=cv2.INTER_AREA)
        a = dono.silhueta(grande, [30, 30, 330, 330], P.pd.mapa)
        b = dono.silhueta(pequena, [20, 20, 220, 220], leve._padrao_leve(P).mapa)
        a = cv2.resize(a.astype(np.float32), (200, 200), interpolation=cv2.INTER_AREA) > 0.5
        self.assertLess((a != b).mean(), 0.01)

    def test_fundo_pintado_e_fundo_da_gravacao_tem_a_mesma_cor(self):
        _, b = self._par()
        escondido, fora = b[150:250, 220:380], b[20:100, 220:380]
        self.assertLessEqual(abs(np.median(escondido) - np.median(fora)), 1)

    def test_cursor_perto_do_dono_some(self):
        a, b = self._par()
        x, y = (int(v / 1.5) for v in CURSOR)
        for q in (a, b):
            self.assertLessEqual(np.ptp(q[y - 4:y + 18, x:x + 10]), 3)

    def test_medidas_em_pixels_sao_encolhidas(self):
        P = self._P()
        P.pd.mapa.silhueta_mao, P.pd.mapa.silhueta_margem = 3000, 120
        m, cheio = leve._padrao_leve(P).mapa, P.pd.mapa
        self.assertEqual((m.silhueta_mao, m.silhueta_margem), (1333, 80))
        self.assertEqual(m.area_minima, round(cheio.area_minima * 4 / 9))
        self.assertEqual((m.silhueta_borda, m.silhueta_abrir), (4, 1))
        self.assertEqual(m.alcance_da_mao, 40)


class Cano(unittest.TestCase):
    def test_alarga_e_ignora_processo_sem_cano(self):
        proc = com_cano_largo(subprocess.Popen(["true"], stdout=subprocess.PIPE))
        self.assertEqual(fcntl.fcntl(proc.stdout, fcntl.F_GETPIPE_SZ), 1 << 20)
        proc.communicate()
        falso = SimpleNamespace(stdin=None, stdout=object())
        self.assertIs(com_cano_largo(falso), falso)


if __name__ == "__main__":
    unittest.main()
