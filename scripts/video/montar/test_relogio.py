import unittest
from types import SimpleNamespace

from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.relogio import Relogio, do_plano, uniforme, velocidade_do_trecho


class RelogioPorTrecho(unittest.TestCase):
    def setUp(self):
        self.R = Relogio([(0.0, 1.0), (10.0, 1.25), (20.0, 1.25), (30.0, 2.0)])

    def test_cada_pedaco_corre_na_velocidade_dele(self):
        self.assertAlmostEqual(self.R.saida(10.0), 10.0)
        self.assertAlmostEqual(self.R.saida(20.0), 18.0)
        self.assertAlmostEqual(self.R.saida(30.0), 26.0)
        self.assertAlmostEqual(self.R.saida(34.0), 28.0)
        self.assertAlmostEqual(self.R.dura(5.0, 15.0), 9.0)

    def test_linha_desfaz_a_saida_e_depois_anda_em_segundos_do_video(self):
        for t in (0.0, 3.3, 10.0, 17.5, 30.0, 41.0):
            self.assertAlmostEqual(self.R.linha(self.R.saida(t)), t)
        self.assertAlmostEqual(self.R.depois(8.0, 4.0), 12.5)

    def test_vizinhos_iguais_viram_um_pedaco_so(self):
        self.assertEqual(self.R.mudancas(), [(0.0, 1.0), (10.0, 1.25), (30.0, 2.0)])
        self.assertEqual(self.R.vel(9.99), 1.0)
        self.assertEqual(self.R.vel(10.0), 1.25)
        self.assertEqual(self.R.vel(99.0), 2.0)

    def test_a_expressao_do_ffmpeg_da_a_mesma_hora_que_o_relogio(self):
        texto = self.R.expressao("T+1.5")
        for t in (0.0, 4.0, 12.0, 29.0, 33.0):
            self.assertAlmostEqual(eval(texto, {"max": max, "T": t - 1.5}), self.R.saida(t), places=4)

    def test_mutante_trecho_com_velocidade_propria_muda_a_hora_de_tudo_o_que_vem_depois(self):
        trechos = [{"vel": 1.0}, {"vel": 1.3}, {"vel": 1.0}]
        segs = [{"k": 0, "t": 0.0}, {"k": 1, "t": 10.0}, {"k": 1, "t": 16.5}, {"k": 2, "t": 23.0}]
        R = do_plano(SimpleNamespace(trechos=trechos), segs)
        self.assertAlmostEqual(R.saida(23.0), 20.0)
        self.assertAlmostEqual(R.saida(25.0), 22.0)
        self.assertNotAlmostEqual(R.saida(25.0), uniforme(1.0).saida(25.0))


@exige_numpy
class VelocidadeNaListaDeCortes(unittest.TestCase):
    def test_sem_o_campo_vale_a_do_padrao(self):
        self.assertEqual(velocidade_do_trecho({}, 1, 1.03), 1.03)

    def test_mutante_o_campo_velocidade_do_trecho_vale_mais_que_o_padrao(self):
        self.assertEqual(velocidade_do_trecho({"velocidade": 1.3}, 1, 1.03), 1.3)

    def test_velocidade_absurda_para_a_montagem_com_o_numero_do_trecho(self):
        for v in (0.0, 0.4, 2.5):
            with self.assertRaisesRegex(ErroDeMontagem, "trecho 7: velocidade"):
                velocidade_do_trecho({"velocidade": v}, 7, 1.03)

    def test_o_trecho_da_parte_guarda_a_velocidade(self):
        from scripts.video.montar.test_portadas import _padrao, _parte_vazia
        bruto = {"arquivo": "a.mp4", "inicio": 1.0, "fim": 2.0, "cena": 1}
        P = _parte_vazia(_padrao(ritmo__velocidade=1.04))
        self.assertEqual(P._trecho(0, dict(bruto), None)["vel"], 1.04)
        self.assertEqual(P._trecho(0, {**bruto, "velocidade": 1.22}, None)["vel"], 1.22)


@exige_numpy
class VozAceleradaPorTrecho(unittest.TestCase):
    SR = 1000

    @staticmethod
    def _reamostrar(x, vel, sr):
        import numpy as np
        n = int(round(len(x) / vel))
        return np.interp(np.arange(n) * vel, np.arange(len(x)), x).astype(np.float32)

    def _sinal(self, estalos, segundos):
        import numpy as np
        x = np.zeros(int(segundos * self.SR), dtype=np.float32)
        for t in estalos:
            x[int(t * self.SR)] = 1.0
        return x

    def test_mutante_cada_trecho_da_voz_sai_na_hora_que_o_relogio_diz(self):
        import numpy as np
        from scripts.video.montar.voz_no_tempo import acelerar_sinal
        R = Relogio([(0.0, 1.0), (4.0, 1.25), (8.0, 1.0)])
        estalos = (1.0, 3.0, 5.0, 7.0, 9.0)
        y = acelerar_sinal(self._sinal(estalos, 10.0), R, self.SR, self._reamostrar)
        self.assertEqual(len(y), int(round(R.saida(10.0) * self.SR)))
        picos = np.flatnonzero(y > 0.5) / self.SR
        self.assertEqual(len(picos), len(estalos))
        for t, pico in zip(estalos, picos):
            self.assertAlmostEqual(pico, R.saida(t), delta=0.003)
        self.assertGreater(abs(uniforme(1.0).saida(9.0) - picos[-1]), 0.5)

    def test_a_emenda_entre_duas_velocidades_nao_perde_nem_dobra_o_som(self):
        import numpy as np
        from scripts.video.montar.voz_no_tempo import acelerar_sinal
        R = Relogio([(0.0, 1.0), (2.0, 1.25)])
        y = acelerar_sinal(np.full(4 * self.SR, 0.5, dtype=np.float32), R, self.SR, self._reamostrar)
        meio = int(R.saida(2.0) * self.SR)
        self.assertAlmostEqual(float(y[meio - 30:meio + 30].min()), 0.5, places=3)
        self.assertAlmostEqual(float(y[meio - 30:meio + 30].max()), 0.5, places=3)

    def test_pedacos_cobrem_a_voz_inteira_sem_buraco(self):
        from scripts.video.montar.voz_no_tempo import pedacos
        lista = pedacos(Relogio([(0.0, 1.0), (1.5, 1.3), (2.5, 1.1)]), 4000, self.SR)
        self.assertEqual(lista, [(0, 1500, 1.0), (1500, 2500, 1.3), (2500, 4000, 1.1)])

    def test_wav_de_32_bits_tem_cabecalho_que_o_ffmpeg_le(self):
        import tempfile
        from pathlib import Path
        import numpy as np
        from scripts.video.montar.voz_no_tempo import gravar_wav_f32
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "a.wav"
            gravar_wav_f32(arq, np.array([0.5, -1.5], dtype=np.float32), 48000)
            dados = arq.read_bytes()
        self.assertEqual(dados[:4] + dados[8:16], b"RIFFWAVEfmt ")
        self.assertEqual(len(dados), 44 + 8)
        self.assertEqual(np.frombuffer(dados[44:], dtype="<f4").tolist(), [0.5, -1.5])


if __name__ == "__main__":
    unittest.main()
