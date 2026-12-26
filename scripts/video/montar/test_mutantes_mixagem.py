import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.parte_de_teste import parte, trecho

SR = 1000


class _ComPasta(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)

    def _P(self, **mais):
        P = parte([trecho(0, velocidade=1.0)], trab=self.raiz, raiz=self.raiz, **mais)
        P.pd.quadro.amostragem = SR
        P.pd.som.musica_faixa = "musica/faixa.wav"
        P.pd.som.musica_credito = "credito da faixa"
        P.pd.som.musica_fusao = 0.0
        return P


@exige_numpy
class Musica(_ComPasta):
    def _faixa(self, nome, valor=0.5, canais=1, n=4000):
        import numpy as np

        from scripts.video.montar.audio import gravar_wav
        (self.raiz / nome).parent.mkdir(parents=True, exist_ok=True)
        gravar_wav(self.raiz / nome, np.full((n, canais), valor, dtype=np.float32), SR)

    def _musica(self, P, dur=8.0, n=8000, medido=-35.5):
        from scripts.video.montar.som import _musica
        with mock.patch("scripts.video.montar.som.lufs", return_value=medido), contextlib.redirect_stdout(io.StringIO()) as saida:
            mus = _musica(P, dur, n)
        return mus, saida.getvalue()

    def test_a_faixa_do_padrao_entra_com_fade_nas_pontas_e_diz_o_credito(self):
        self._faixa("musica/faixa.wav")
        mus, saida = self._musica(self._P())
        self.assertEqual(saida, "musica: musica/faixa.wav; credito para a descricao: credito da faixa\n")
        self.assertEqual(mus.shape, (8000, 2))
        self.assertEqual(float(mus[0, 0]), 0.0)
        self.assertAlmostEqual(float(mus[1000, 0]), 0.25, 3)
        self.assertAlmostEqual(float(mus[4000, 1]), 0.5, 3)
        self.assertAlmostEqual(float(mus[6750, 0]), 0.25, 3)
        self.assertTrue((self.raiz / "musica.wav").exists())

    def test_o_volume_vai_ao_alvo_da_musica(self):
        self._faixa("musica/faixa.wav")
        mus, _ = self._musica(self._P(), medido=-15.5)
        self.assertAlmostEqual(float(mus[4000, 0]), 0.05, 4)

    def test_a_musica_da_lista_ganha_e_nao_repete_o_credito(self):
        self._faixa("musica/faixa.wav")
        self._faixa("minha.wav", valor=0.2, canais=2)
        mus, saida = self._musica(self._P(cfg={"musica": "minha.wav"}))
        self.assertEqual(saida, "")
        self.assertAlmostEqual(float(mus[4000, 1]), 0.2, 3)

    def test_sem_arquivo_a_musica_e_gerada_sem_o_fade(self):
        import numpy as np
        gerada = np.full((3000, 2), 0.3, dtype=np.float32)
        with mock.patch("scripts.video.montar.som.gerar_musica", return_value=gerada) as gerar:
            mus, saida = self._musica(self._P())
        self.assertEqual(gerar.call_args.args[:2], (8.0, SR))
        self.assertEqual((saida, mus.shape), ("", (8000, 2)))
        self.assertAlmostEqual(float(mus[0, 0]), 0.3, 3)
        self.assertAlmostEqual(float(mus[-1, 0]), 0.3, 3)

    def test_o_silencio_no_fim_da_faixa_nao_entra_na_volta(self):
        import numpy as np

        from scripts.video.montar.audio import gravar_wav
        (self.raiz / "musica").mkdir()
        gravar_wav(self.raiz / "musica/faixa.wav", np.concatenate([np.full(2000, 0.5), np.zeros(2000)]).astype(np.float32), SR)
        mus, _ = self._musica(self._P())
        self.assertAlmostEqual(float(mus[5000, 0]), 0.5, 3)


@exige_numpy
class EfeitosDeCena(_ComPasta):
    def _segs(self):
        return [{"k": 0, "cena": 1, "t": 0.0, "n": 90}, {"k": 0, "cena": 2, "t": 3.0, "n": 90}, {"k": 0, "cena": 3, "t": 6.0, "n": 90}]

    def _mix(self, P, n=7000, funcao="_whooshes", v=None):
        import numpy as np

        from scripts.video.montar import som
        mix = np.zeros((n, 2), dtype=np.float32)
        args = (P, self._segs(), mix) if funcao == "_whooshes" else (P, self._segs(), mix, v)
        with mock.patch.object(som, "gerar_papel", return_value=np.ones((100, 2), dtype=np.float32)), \
                mock.patch.object(som, "gerar_whoosh", return_value=np.ones((100, 2), dtype=np.float32)):
            return getattr(som, funcao)(*args), mix

    def test_o_papel_entra_um_pouco_antes_de_cada_troca_de_cena(self):
        import numpy as np
        trocas, mix = self._mix(self._P())
        self.assertEqual(trocas, [3.0, 6.0])
        cheias = np.flatnonzero(mix[:, 0])
        self.assertEqual((int(cheias[0]), int(cheias[99]), int(cheias[100]), len(cheias)), (2900, 2999, 5900, 200))
        self.assertAlmostEqual(float(mix[2900, 1]), 0.07)

    def test_o_whoosh_tem_o_proprio_adiantamento_e_nivel_e_cabe_no_fim(self):
        import numpy as np
        P = self._P()
        P.pd.som.efeito_de_cena = "whoosh"
        _, mix = self._mix(P, n=5750)
        cheias = np.flatnonzero(mix[:, 0])
        self.assertEqual((int(cheias[0]), int(cheias[-1]), len(cheias)), (2700, 5749, 150))
        self.assertAlmostEqual(float(mix[2700, 0]), 0.22)

    def test_o_som_soma_ao_que_ja_havia_e_nao_fica_negativo_no_comeco(self):
        P = self._P()
        P.pd.som.papel_antes = 9.0
        _, mix = self._mix(P)
        self.assertAlmostEqual(float(mix[0, 0]), 0.14)

    def test_efeitos_desligados_usam_so_as_trocas_de_cena(self):
        P = self._P()
        P.pd.som.efeitos.ativo = False
        trocas, mix = self._mix(P, funcao="_efeitos")
        self.assertEqual(trocas, [3.0, 6.0])
        self.assertGreater(float(mix.max()), 0)

    def test_efeitos_ligados_passam_palavras_e_entradas_do_mapa(self):
        P = self._P()
        with mock.patch("scripts.video.montar.plano.palavras_no_corte", return_value=["p"]), mock.patch("scripts.video.montar.chave_do_mapa.marcar") as marcar, \
                mock.patch("scripts.video.montar.chave_do_mapa.entradas_do_mapa", return_value=[1.5]), \
                mock.patch("scripts.video.montar.efeitos.aplicar", return_value=([1, 2], [3, 4, 5])) as aplicar, contextlib.redirect_stdout(io.StringIO()) as saida:
            trocas, _ = self._mix(P, funcao="_efeitos", v="voz")
        self.assertEqual(trocas, [1, 2])
        marcar.assert_called_once_with(P, ["p"])
        self.assertEqual(aplicar.call_args.args[3], ("voz", ["p"], [1.5]))
        self.assertEqual(saida.getvalue(), "som A: 2 trocas de cena e 3 pecas do mapa com efeito\n")


@exige_numpy
class SomInteiro(_ComPasta):
    def _som(self, voz=0.4, musica=0.1, medido=(-20.0, -14.0), velocidade=1.0):
        import numpy as np

        from scripts.video.montar import som
        P = self._P()
        P.trab = self.raiz / "a" / "b"
        P.trechos[0]["velocidade"] = velocidade
        chamadas = iter([medido[0], medido[1]])
        with mock.patch.object(som, "plano", return_value=([], 4.0)), \
                mock.patch.object(som, "_voz_cortada", return_value=("voz", {0: -2.0, 1: 3.0})), \
                mock.patch.object(som, "_voz_pronta", side_effect=lambda P_, v, n, s: np.full(n, voz, dtype=np.float32)) as pronta, \
                mock.patch.object(som, "_musica", side_effect=lambda P_, dur, n: np.full((n, 2), musica, dtype=np.float32)) as mus, \
                mock.patch.object(som, "_efeitos", return_value=[1, 2, 3]), \
                mock.patch.object(som, "lufs", side_effect=lambda arq: next(chamadas)), contextlib.redirect_stdout(io.StringIO()) as saida:
            som.som(P)
        return P, saida.getvalue(), mus, pronta

    def test_mistura_voz_e_musica_e_acerta_o_volume_final(self):
        from scripts.video.montar.audio import ler_wav
        P, saida, _, _ = self._som()
        x = ler_wav(P.trab / "som.wav")
        self.assertEqual(x.shape, (4000, 2))
        self.assertAlmostEqual(float(x[10, 0]), (0.4 * 0.7071 + 0.1) * 10 ** (6 / 20), 3)
        self.assertAlmostEqual(float(x[10, 1]), float(x[10, 0]))
        self.assertIn("som.wav: 4.00 s, 3 whooshes, pico -2.3 dBFS, -14.0 LUFS; ganho por tomada de -2.0 a +3.0 dB", saida)

    def test_a_duracao_e_a_da_saida_acelerada(self):
        P, saida, mus, pronta = self._som(velocidade=1.6)
        self.assertEqual(mus.call_args.args[1:], (2.5, 2500))
        self.assertEqual(pronta.call_args.args[2], 2500)

    def test_pico_acima_do_maximo_para_de_um_lado_ou_do_outro(self):
        from scripts.video.montar.base import ErroDeMontagem
        for voz in (0.9, -0.9):
            with self.assertRaisesRegex(ErroDeMontagem, "pico .*: o limitador da voz nao segurou"):
                self._som(voz=voz, medido=(-20.0, -14.0))
        with self.assertRaises(ErroDeMontagem):
            self._som(voz=0.89 / 0.7071 / 10 ** (6 / 20) + 1e-4, musica=0.0)


if __name__ == "__main__":
    unittest.main()
