import importlib.util
import unittest

from scripts.video.montar.exige_numpy import NO_CI

TEM = all(importlib.util.find_spec(m) for m in ("numpy", "cv2", "PIL"))

if TEM or NO_CI:
    import cv2
    import numpy as np

    from scripts.video.mapa import sem_aviso

FUNDO = 12


def quadro(forma=(1080, 1920)):
    return np.full(forma, FUNDO, np.uint8)


def com_aviso(base, x, y):
    aviso = sem_aviso.modelo()
    base = base.copy()
    h, w = aviso.shape
    base[y:y + h, x:x + w] = aviso
    return base


def mapa_sem_aviso():
    rng = np.random.default_rng(7)
    q = quadro()
    for _ in range(40):
        x, y = int(rng.integers(0, 1700)), int(rng.integers(0, 950))
        q[y:y + 60, x:x + int(rng.integers(30, 200))] = int(rng.integers(120, 250))
    return q


@unittest.skipUnless(TEM or NO_CI, "precisa de numpy, opencv e pillow (use o venv do vídeo)")
class Conferir(unittest.TestCase):
    def nota(self, q):
        return sem_aviso.pontuacao(q, sem_aviso.modelo())

    def test_mutante_aviso_reescalado_como_no_video_reprova(self):
        q = com_aviso(mapa_sem_aviso(), 1819, 1044)
        q = cv2.resize(cv2.resize(q, (1280, 720)), (1920, 1080))
        self.assertGreaterEqual(self.nota(q), sem_aviso.LIMIAR)

    def test_o_modelo_e_o_aviso_do_tldraw_recortado_dos_quadros_da_v5(self):
        self.assertEqual(sem_aviso.modelo().shape, (30, 94))

    def test_quadro_de_mapa_sem_o_aviso_passa(self):
        for q in (quadro(), mapa_sem_aviso()):
            self.assertLess(self.nota(q), sem_aviso.LIMIAR)

    def test_mutante_aviso_no_canto_de_sempre_reprova(self):
        self.assertGreaterEqual(self.nota(com_aviso(mapa_sem_aviso(), 1819, 1044)), sem_aviso.LIMIAR)

    def test_mutante_aviso_em_qualquer_lugar_do_quadro_reprova(self):
        for x, y in ((0, 0), (900, 500), (100, 1000)):
            with self.subTest(x=x, y=y):
                self.assertGreaterEqual(self.nota(com_aviso(mapa_sem_aviso(), x, y)), sem_aviso.LIMIAR)

    def test_varrer_acha_so_os_quadros_com_o_aviso_e_conta_todos(self):
        limpo, sujo = mapa_sem_aviso(), com_aviso(mapa_sem_aviso(), 1819, 1044)
        total, achados = sem_aviso.varrer(iter([limpo, limpo, sujo, sujo, limpo]))
        self.assertEqual((total, [n for n, _ in achados]), (5, [2, 3]))

    def test_tem_aviso_aceita_o_quadro_em_rgb(self):
        rgb = np.stack([com_aviso(mapa_sem_aviso(), 1819, 1044)] * 3, axis=-1)
        self.assertGreaterEqual(sem_aviso.tem_aviso(rgb), sem_aviso.LIMIAR)
        self.assertLess(sem_aviso.tem_aviso(np.stack([mapa_sem_aviso()] * 3, axis=-1)), sem_aviso.LIMIAR)


if __name__ == "__main__":
    unittest.main()
