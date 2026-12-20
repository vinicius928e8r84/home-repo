import unittest
import unittest.mock
from types import SimpleNamespace

import numpy as np

from scripts.video.montar import efeitos
from scripts.video.montar.audio import repetir, sem_silencio_no_fim
from scripts.video.montar.exige_numpy import exige_numpy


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
        efeitos._na(mix, np.ones(5, dtype=np.float32), 50, 0.25)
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
class SomAFim(unittest.TestCase):
    def test_efeito_antes_do_comeco_ou_alem_do_fim_e_cortado_sem_erro(self):
        mix = np.zeros((10, 2), dtype=np.float32)
        efeitos._na(mix, np.ones(5, dtype=np.float32), -3, 1.0)
        self.assertEqual(float(mix[0, 0]), 1.0)
        efeitos._na(mix, np.ones(5, dtype=np.float32), 8, 1.0)
        self.assertEqual(float(mix[9, 0]), 1.0)
        self.assertEqual(float(mix[7, 0]), 0.0)

    def test_som_reamostrado_muda_o_tamanho_na_proporcao_da_taxa(self):
        import wave
        with wave.open(str(efeitos.SONS / "open_003.wav")) as w:
            origem, n = w.getframerate(), w.getnframes()
        self.assertEqual(len(efeitos._som("open_003.wav", origem)), n)
        self.assertEqual(len(efeitos._som("open_003.wav", origem // 2)), round(n / 2))

    def test_trocas_de_cena_e_pecas_com_chave_recebem_som_alternando_os_dois(self):
        from unittest import mock
        ef = SimpleNamespace(cena_db=-20.0, cena_antes=0.5, abre=1.0, papel=1.0, peca_db=-20.0, peca_antes=0.0, intervalo=1.2)
        P = SimpleNamespace(pd=SimpleNamespace(som=SimpleNamespace(efeitos=ef, voz_no_mix=1.0), quadro=SimpleNamespace(amostragem=1000)))
        pal = [{"t": 2.0, "chave": True}, {"t": 4.0, "chave": False}, {"t": 6.0, "chave": True}, {"t": 8.0, "chave": True}]
        mix = np.zeros((10000, 2), dtype=np.float32)
        voz = np.full(10000, 0.1, dtype=np.float32)
        sons = {"open_003.wav": np.ones(50, dtype=np.float32), "scratch_002.wav": np.full(20, 0.5, dtype=np.float32), "drop_002.wav": np.full(20, -0.5, dtype=np.float32)}
        with mock.patch.object(efeitos, "_som", side_effect=lambda nome, sr: sons[nome]), \
                mock.patch.object(efeitos, "gerar_papel", return_value=np.zeros((10, 2), dtype=np.float32)), \
                mock.patch.object(efeitos, "inicio_das_cenas", return_value={1: 0.0, 2: 3.0, 3: 7.0}), \
                mock.patch.object(efeitos, "saida", side_effect=lambda P, t: t):
            trocas, pecas = efeitos.aplicar(P, [], mix, (voz, pal))
        self.assertEqual(trocas, [3.0, 7.0])
        self.assertEqual(pecas, [2.0, 6.0, 8.0])
        self.assertGreater(float(mix[2500, 0]), 0.0)
        self.assertEqual(float(mix[100, 0]), 0.0)
        self.assertGreater(float(mix[2000, 0]), 0.0)
        self.assertEqual(float(mix[4000, 0]), 0.0)
        self.assertLess(float(mix[6000, 0]), 0.0)
        self.assertGreater(float(mix[8000, 0]), 0.0)

    def test_com_entradas_do_mapa_as_pecas_seguem_elas_e_nao_as_palavras(self):
        ef = SimpleNamespace(cena_db=-20.0, cena_antes=0.0, abre=1.0, papel=1.0, peca_db=-20.0, peca_antes=0.0, intervalo=1.2)
        P = SimpleNamespace(pd=SimpleNamespace(som=SimpleNamespace(efeitos=ef, voz_no_mix=1.0), quadro=SimpleNamespace(amostragem=1000)))
        pal = [{"t": 2.0, "chave": True}]
        with unittest.mock.patch.object(efeitos, "_som", return_value=np.ones(5, dtype=np.float32)), \
                unittest.mock.patch.object(efeitos, "gerar_papel", return_value=np.zeros((10, 2), dtype=np.float32)), \
                unittest.mock.patch.object(efeitos, "inicio_das_cenas", return_value={1: 0.0}), \
                unittest.mock.patch.object(efeitos, "saida", side_effect=lambda P, t: t):
            _, pecas = efeitos.aplicar(P, [], np.zeros((6000, 2), dtype=np.float32), (np.full(6000, 0.1, dtype=np.float32), pal), [1.0, 1.5, 3.0])
        self.assertEqual(pecas, [1.0, 3.0])

    def test_papel_real_estereo_entra_no_efeito_de_cena(self):
        ef = SimpleNamespace(cena_db=-20.0, cena_antes=0.0, abre=1.0, papel=1.0, peca_db=-20.0, peca_antes=0.0, intervalo=1.2)
        P = SimpleNamespace(pd=SimpleNamespace(som=SimpleNamespace(efeitos=ef, voz_no_mix=1.0), quadro=SimpleNamespace(amostragem=1000)))
        mix = np.zeros((6000, 2), dtype=np.float32)
        with unittest.mock.patch.object(efeitos, "_som", return_value=np.ones(50, dtype=np.float32)), \
                unittest.mock.patch.object(efeitos, "inicio_das_cenas", return_value={1: 0.0, 2: 3.0}), \
                unittest.mock.patch.object(efeitos, "saida", side_effect=lambda P, t: t):
            efeitos.aplicar(P, [], mix, (np.full(6000, 0.1, dtype=np.float32), []))
        self.assertGreater(float(np.abs(mix[3000:3300]).max()), 0.0)

    def test_musica_sem_o_silencio_do_fim_e_com_limiar_inclusivo_so_acima(self):
        x = np.zeros((10, 2), dtype=np.float32)
        x[3, 0] = 0.5
        x[6, 1] = 0.002
        self.assertEqual(len(sem_silencio_no_fim(x)), 4)
        x[6, 1] = 0.003
        self.assertEqual(len(sem_silencio_no_fim(x)), 7)
        mono = np.zeros(10, dtype=np.float32)
        mono[4] = 0.5
        self.assertEqual(len(sem_silencio_no_fim(mono)), 5)
        self.assertEqual(len(sem_silencio_no_fim(np.zeros(10, dtype=np.float32))), 10)

    def test_som_sem_efeitos_ativos_usa_so_o_papel_de_antes(self):
        from unittest import mock

        from scripts.video.montar import som as modulo
        P = SimpleNamespace(pd=SimpleNamespace(som=SimpleNamespace(efeitos=SimpleNamespace(ativo=False))))
        with mock.patch.object(modulo, "_whooshes", return_value=["w"]) as w:
            self.assertEqual(modulo._efeitos(P, [], None, None), ["w"])
        w.assert_called_once()

    def test_musica_emendada_sem_o_silencio_do_fim(self):
        from unittest import mock

        from scripts.video.montar import som as modulo
        sm = SimpleNamespace(musica_faixa="x.mp3", musica_credito="c", musica_fusao=3.0, musica=SimpleNamespace(entra=1.0, sai=1.0), lufs_musica=-20.0)
        P = SimpleNamespace(pd=SimpleNamespace(som=sm, quadro=SimpleNamespace(amostragem=100)), cfg={"musica": "x.mp3"}, raiz=".", trab=None)
        x = np.concatenate([np.ones(300), np.zeros(100)])[:, None].repeat(2, axis=1).astype(np.float32)
        with mock.patch.object(modulo, "ler_musica", return_value=x), mock.patch.object(modulo, "repetir", side_effect=lambda m, n, sr, f: np.zeros((n, 2), dtype=np.float32)) as rep, \
                mock.patch.object(modulo, "gravar_wav"), mock.patch.object(modulo, "lufs", return_value=-20.0), mock.patch.object(modulo, "caminho_de"):
            P.trab = type("T", (), {"__truediv__": lambda s, o: o})()
            modulo._musica(P, 4.0, 400)
        self.assertEqual(len(rep.call_args[0][0]), 300)
        self.assertEqual(rep.call_args[0][3], 3.0)


if __name__ == "__main__":
    unittest.main()
