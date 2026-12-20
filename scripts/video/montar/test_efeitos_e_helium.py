import unittest
from types import SimpleNamespace

import numpy as np

from scripts.video.montar import efeitos, helium
from scripts.video.montar.audio import sem_silencio_no_fim, repetir
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao


@exige_numpy
class SomA(unittest.TestCase):
    def test_peca_so_a_cada_intervalo_minimo(self):
        ef = SimpleNamespace(intervalo=1.2)
        self.assertEqual(efeitos.momentos_das_pecas([5.0, 1.0, 1.5, 2.3, 2.4, 4.0], ef), [1.0, 2.3, 4.0])

    def test_nivel_da_voz_ignora_o_silencio(self):
        v = np.concatenate([np.zeros(100), np.full(100, 0.1)]).astype(np.float32)
        self.assertAlmostEqual(efeitos.nivel_da_voz(v), 0.1, places=5)

    def test_efeito_entra_antes_do_tempo_com_o_ganho_pedido(self):
        mix = np.zeros((100, 2), dtype=np.float32)
        efeitos._na(mix, np.ones(5, dtype=np.float32), 0.5, 100, 0.25)
        self.assertEqual(float(mix[50, 0]), 0.25)
        self.assertEqual(float(mix[49, 0]), 0.0)
        self.assertEqual(float(mix[55, 0]), 0.0)

    def test_sons_do_kenney_estao_no_repositorio_e_sao_reamostrados(self):
        for nome in ("open_003.wav", "drop_002.wav", "scratch_002.wav"):
            self.assertGreater(len(efeitos._som(nome, 48000)), 5000)

    def test_a_musica_que_acaba_em_silencio_emenda_sem_buraco(self):
        sr = 100
        x = np.concatenate([np.ones(600), np.zeros(200)])[:, None].astype(np.float32)
        y = repetir(sem_silencio_no_fim(x), 1500, sr, 2.0)
        self.assertGreater(float(np.abs(y).min()), 0.0)


@exige_numpy
class Helium(unittest.TestCase):
    def test_cinco_eventos_com_numero_barra_chapeu_titulo_e_regua(self):
        P = SimpleNamespace(pd=_padrao())
        ev = helium.eventos(P, (1.0, 4.0), ("01", "What it is"))
        self.assertEqual(len(ev), 5)
        self.assertTrue(ev[0].endswith("}01"))
        self.assertTrue(ev[2].endswith("}CHAPTER"))
        self.assertTrue(ev[3].endswith("}What it is"))
        self.assertIn("\\p1", ev[1])
        self.assertIn("\\p1", ev[4])
        self.assertIn("0:00:01.00,0:00:04.00", ev[0])

    def test_emblema_nao_chega_na_legenda_nem_na_camera(self):
        pd = _padrao()
        h = pd.etiqueta.helium
        self.assertEqual(pd.etiqueta.modo, "helium")
        self.assertLess(h.y + 108 + h.regua_traco, 1080 - pd.legenda.margem_baixo - 46 - 20)

    def test_barra_vertical_tem_a_altura_pedida(self):
        pontos = [tuple(map(float, p.split())) for p in helium.barra(80, 5, 2.3)[2:].split(" l ")]
        ys = [y for _, y in pontos]
        self.assertEqual((min(ys), max(ys)), (0.0, 80.0))


if __name__ == "__main__":
    unittest.main()
