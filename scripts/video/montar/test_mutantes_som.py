import contextlib
import io
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.parte_de_teste import fonte, nivel, parte, trecho
from scripts.video.montar.test_portadas import _padrao

SR, SPF = 48000, 1600


def _wav(caminho, amostras, formato=(SR, 1, 2)):
    sr, canais, largura = formato
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(canais)
        w.setsampwidth(largura)
        w.setframerate(sr)
        w.writeframes(amostras)


def _mic(valor, quadros):
    import numpy as np
    return np.full(quadros * SPF, int(valor * 32768), dtype="<i2")


def _sala(valor):
    import numpy as np

    def tom(P, f, mic, trecho_):
        return np.full(trecho_[1], valor, dtype=np.float32)
    return mock.patch("scripts.video.montar.som.tom_de_sala", side_effect=tom)


def _sem_buracos():
    return mock.patch("scripts.video.montar.som.preencher_buracos")


@exige_numpy
class Microfone(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.arq = Path(self.pasta.name) / "mic.wav"

    def _abrir(self):
        from scripts.video.montar.som import _microfones
        return _microfones(parte([trecho(0)], fontes={"a": SimpleNamespace(mic=self.arq)}))["a"]

    def test_as_amostras_vem_do_fim_do_arquivo(self):
        import numpy as np
        _wav(self.arq, np.arange(1, 101, dtype="<i2").tobytes())
        mic = self._abrir()
        self.assertEqual((len(mic), int(mic[0]), int(mic[-1])), (100, 1, 100))

    def test_so_aceita_mono_16_bits_na_amostragem_do_padrao(self):
        from scripts.video.montar.base import ErroDeMontagem
        for formato in ((44100, 1, 2), (SR, 2, 2), (SR, 1, 4)):
            _wav(self.arq, b"\0" * 16, formato)
            with self.assertRaisesRegex(ErroDeMontagem, "mono, 16 bits, 48000 Hz"):
                self._abrir()


@exige_numpy
class PecaDeVoz(unittest.TestCase):
    def _P(self, **som):
        P = parte([trecho(0)], pd=_padrao(ritmo__rosto_parado=False))
        for nome, valor in som.items():
            setattr(P.pd.som, nome, valor)
        return P

    def _peca(self, p, mic=None, P=None):
        from scripts.video.montar.som import _peca_de_voz
        with _sem_buracos():
            return _peca_de_voz(P or self._P(), {"fonte": "a", "f0": 2, "n": 3, **p}, _mic(0.5, 10) if mic is None else mic)

    def test_corta_os_quadros_certos_e_rampa_nas_duas_pontas(self):
        import numpy as np
        mic = np.repeat(np.arange(10, dtype="<i2") * 1000, SPF)
        x = self._peca({"colada": (True, True)}, mic)
        self.assertEqual(len(x), 3 * SPF)
        self.assertAlmostEqual(float(x[0]), 2000 / 32768)
        self.assertAlmostEqual(float(x[-1]), 4000 / 32768)
        x = self._peca({})
        self.assertEqual((len(x), float(x[0]), float(x[-1])), (3 * SPF, 0.0, 0.5 * (1 / (0.04 * SR))))
        self.assertAlmostEqual(float(x[240]), 0.25)
        self.assertAlmostEqual(float(x[480]), 0.5)
        self.assertAlmostEqual(float(x[-960]), 0.25)
        self.assertAlmostEqual(float(x[-1920]), 0.5)

    def test_passado_o_fim_do_arquivo_completa_com_zero(self):
        x = self._peca({"f0": 9, "colada": (True, True)})
        self.assertEqual((len(x), float(x[SPF - 1]), float(x[SPF])), (3 * SPF, 0.5, 0.0))

    def test_a_e_b_marcam_onde_a_rampa_comeca_e_acaba(self):
        x = self._peca({"a": 2 / 30 + 0.02, "b": 2 / 30 + 0.07})
        self.assertEqual(float(x[960]), 0.0)
        self.assertAlmostEqual(float(x[960 + 240]), 0.25)
        self.assertEqual(float(x[3360]), 0.0)
        self.assertAlmostEqual(float(x[3360 - 960]), 0.25)
        x = self._peca({"b": 0.0, "a": 2 / 30 + 0.02})
        self.assertEqual(float(abs(x).max()), 0.0)

    def test_b_no_comeco_nao_fica_antes_de_a(self):
        x = self._peca({"a": 2 / 30, "b": 2 / 30, "colada": (True, False)})
        self.assertAlmostEqual(float(x[0]), 0.5 / (0.04 * SR))
        self.assertEqual(float(x[1]), 0.0)

    def test_tom_no_fim_faz_a_fusao_e_toma_o_resto(self):
        with _sala(0.1):
            x = self._peca({"tom": 2 / 30 + 0.05, "cauda": 0.02, "colada": (True, True)})
        self.assertAlmostEqual(float(x[2400 - 961]), 0.5)
        self.assertAlmostEqual(float(x[2400 - 960]), 0.5)
        self.assertAlmostEqual(float(x[2400 - 480]), 0.5 + (0.1 - 0.5) * 480 / 959, 5)
        self.assertAlmostEqual(float(x[2400 - 1]), 0.1)
        self.assertAlmostEqual(float(x[2400]), 0.1)
        self.assertAlmostEqual(float(x[-1]), 0.1)

    def test_tom_depois_do_fim_da_peca_nao_muda_nada(self):
        with _sala(0.1) as tom:
            x = self._peca({"tom": 9.0, "colada": (True, True)})
        self.assertEqual((float(x.min()), tom.call_count), (0.5, 0))

    def test_tom_no_comeco_entra_e_passa_para_a_fala(self):
        with _sala(0.1) as tom:
            x = self._peca({"tom_antes": 2 / 30 + 0.05, "colada": (True, True)})
        larg = int(0.015 * SR)
        self.assertEqual(tom.call_args.args[3], (2 / 30 + 0.05, 2400))
        self.assertAlmostEqual(float(x[0]), 0.1)
        self.assertAlmostEqual(float(x[2400 - larg - 1]), 0.1)
        self.assertAlmostEqual(float(x[2400 - larg]), 0.1)
        self.assertAlmostEqual(float(x[2400 - 1]), 0.5)
        self.assertAlmostEqual(float(x[2400]), 0.5)

    def test_tom_antes_fora_da_peca_fica_dentro_dos_limites(self):
        with _sala(0.1) as tom:
            x = self._peca({"tom_antes": 0.0, "colada": (True, True)})
            self.assertEqual((float(x.min()), tom.call_count), (0.5, 0))
            x = self._peca({"tom_antes": 9.0, "colada": (True, True)})
        self.assertEqual(tom.call_args.args[3][1], 3 * SPF)
        self.assertAlmostEqual(float(x[0]), 0.1)


@exige_numpy
class ForcaEVozCortada(unittest.TestCase):
    def test_a_forca_conta_so_os_blocos_de_10_ms_acima_do_limiar_mais_8_db(self):
        import numpy as np

        from scripts.video.montar.som import _forca_da_peca
        x = np.concatenate([np.full(480, 0.1), np.full(480, 0.02), np.full(480, 0.001), np.full(100, 0.9)]).astype(np.float32)
        e = _forca_da_peca(x, -45.0)
        self.assertEqual(len(e), 2)
        self.assertAlmostEqual(float(e[0]), 0.01)
        self.assertAlmostEqual(float(e[1]), 0.0004)
        self.assertEqual(len(_forca_da_peca(x, -40.0)), 1)
        self.assertEqual(len(_forca_da_peca(x[:100], -45.0)), 0)

    def _cortar(self, segs, trechos=None):
        import numpy as np

        from scripts.video.montar.som import _cortar_o_microfone
        P = parte(trechos or [trecho(0), trecho(1)], fontes={"a": fonte(nivel(3.0), mic="x")})
        vistos = []

        def peca(P_, p, mic):
            vistos.append(p)
            return np.full(p["n"] * SPF, 0.1, dtype=np.float32)
        medida = {"tom": -60.0, "sala": -61.0, "emenda": 0.001, "aceito": 0.002}
        with mock.patch("scripts.video.montar.som._microfones", return_value={"a": "mic"}), mock.patch("scripts.video.montar.som._peca_de_voz", side_effect=peca), \
                mock.patch("scripts.video.montar.som.corte_pausa.deslocar") as deslocar, mock.patch("scripts.video.montar.som.conferir_cabeca", return_value=medida) as cabeca, \
                mock.patch("scripts.video.montar.som.conferir_recorte", return_value=medida) as recorte, contextlib.redirect_stdout(io.StringIO()) as saida:
            partes, forca = _cortar_o_microfone(P, segs)
        return SimpleNamespace(partes=partes, forca=forca, vistos=vistos, cabeca=cabeca, recorte=recorte, deslocar=deslocar, saida=saida.getvalue())

    def _seg(self, k=0, f0=0, n=3, **mais):
        return {"k": k, "fonte": "a", "f0": f0, "n": n, **mais}

    def test_pecas_emendadas_nao_fazem_rampa_na_emenda(self):
        r = self._cortar([self._seg(), self._seg(f0=3), self._seg(f0=20, cola_antes=True), self._seg(f0=40, cola_depois=True), self._seg(f0=60)])
        self.assertEqual([p["colada"] for p in r.vistos], [(False, True), (True, False), (True, False), (False, True), (False, False)])
        self.assertEqual(len(r.partes), 5)
        r.deslocar.assert_called_once()

    def test_a_forca_acumula_por_trecho(self):
        r = self._cortar([self._seg(), self._seg(f0=3), self._seg(k=1, f0=40)])
        self.assertEqual(r.forca[0][1], 2 * 3 * SPF // 480)
        self.assertEqual(r.forca[1][1], 3 * SPF // 480)
        self.assertAlmostEqual(r.forca[0][0], 0.01 * r.forca[0][1], 4)

    def test_so_confere_o_tom_em_recorte_por_dentro(self):
        com = [trecho(0, cortar=[(1.0, 2.0)]), trecho(1, recorte=True)]
        r = self._cortar([self._seg(tom_antes=0.1, tom=0.2), self._seg(k=1, f0=30, tom_antes=1.1, tom=1.2)], com)
        self.assertEqual((r.cabeca.call_count, r.recorte.call_count), (1, 2))
        linhas = r.saida.splitlines()
        self.assertEqual(linhas[0], "recorte interno do trecho 1, cabeca: tom de sala em -60.0 dB, a sala em volta em -61.0 dB; maior degrau na emenda 0.0010, aceito 0.0020")
        self.assertEqual(linhas[1], "recorte por dentro do trecho 1: tom de sala em -60.0 dB, a sala em volta em -61.0 dB; maior degrau na emenda 0.0010, aceito 0.0020")
        self.assertTrue(linhas[2].startswith("recorte por dentro do trecho 2:"))
        r = self._cortar([self._seg(tom_antes=0.1, tom=0.2)])
        self.assertEqual((r.cabeca.call_count, r.recorte.call_count, r.saida), (0, 0, ""))

    def _voz(self, forca, total=0.2, **som):
        import numpy as np

        from scripts.video.montar.som import _voz_cortada
        P = parte([trecho(0), trecho(1)])
        for nome, valor in som.items():
            setattr(P.pd.som, nome, valor)
        partes = [np.full(4800, 0.1, dtype=np.float32), np.full(4800, 0.1, dtype=np.float32)]
        with mock.patch("scripts.video.montar.som._cortar_o_microfone", return_value=(partes, forca)):
            return _voz_cortada(P, [{"k": 0}, {"k": 1}], total)

    def test_o_ganho_leva_cada_trecho_ao_alvo_dentro_dos_limites(self):
        voz, ganhos = self._voz({0: [0.04, 4], 1: [1e-9, 0]})
        self.assertAlmostEqual(ganhos[0], 4.0, 4)
        self.assertEqual(ganhos[1], 15.0)
        self.assertAlmostEqual(float(voz[0]), 0.1 * 10 ** (ganhos[0] / 20))
        self.assertAlmostEqual(float(voz[-1]), 0.1 * 10 ** 0.75, 5)
        self.assertEqual(self._voz({0: [100.0, 1], 1: [0.01, 1]})[1][0], -15.0)

    def test_voz_de_tamanho_diferente_do_plano_para(self):
        from scripts.video.montar.base import ErroDeMontagem
        with self.assertRaisesRegex(ErroDeMontagem, "a voz cortada tem 9600 amostras"):
            self._voz({0: [0.04, 4], 1: [0.04, 4]}, total=0.3)


@exige_numpy
class VozPronta(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)

    def _rodar(self, n, falha=None, velocidades=(1.09,)):
        import numpy as np

        from scripts.video.montar.audio import gravar_wav
        from scripts.video.montar.som import _voz_pronta
        P = parte([trecho(i, velocidade=v) for i, v in enumerate(velocidades)], trab=Path(self.pasta.name))
        comandos = []

        def rodar(cmd):
            comandos.append(cmd)
            gravar_wav(cmd[-1], np.full(100, 0.25, dtype=np.float32), SR)
            return SimpleNamespace(returncode=int(falha == len(comandos)))
        medidas = {"voz-tratada.wav": -20.0, "voz-pronta.wav": -20.5}
        with mock.patch("scripts.video.montar.som.rodar", side_effect=rodar), mock.patch("scripts.video.montar.som.lufs", side_effect=lambda p: medidas[p.name]), \
                mock.patch("scripts.video.montar.som.filtro_de_voz", return_value="FILTRO"):
            v = _voz_pronta(P, np.full(200, 0.5, dtype=np.float32), n, [])
        return v, comandos, P.trab

    def test_trata_acelera_limita_e_acerta_o_volume(self):
        v, (tratar, limitar), trab = self._rodar(150)
        self.assertEqual(tratar[tratar.index("-af") + 1][-12:], ",atempo=1.09")
        self.assertEqual(tratar[tratar.index("-threads") + 1], "2")
        self.assertEqual(tratar[tratar.index("-ar") + 1], "48000")
        self.assertEqual(limitar[limitar.index("-af") + 1], "volume=5.70dB,alimiter=limit=-2.5dB:attack=5:release=60:level=false:latency=true")
        self.assertEqual(len(v), 150)
        self.assertAlmostEqual(float(v[0]), 0.25 * 10 ** (6.0 / 20), 4)
        self.assertEqual(float(v[149]), 0.0)
        self.assertFalse((trab / "voz-tratada.wav").exists())
        self.assertEqual(len(self._rodar(40)[0]), 40)

    def test_velocidades_diferentes_usam_o_filtro_por_trecho(self):
        _, (tratar, _), _ = self._rodar(100, velocidades=(1.09, 1.2))
        self.assertEqual(tratar[tratar.index("-filter_complex"):][:4], ["-filter_complex", "FILTRO", "-map", "[o]"])

    def test_falha_do_ffmpeg_tem_nome(self):
        from scripts.video.montar.base import ErroDeMontagem
        with self.assertRaisesRegex(ErroDeMontagem, "^falhou a voz$"):
            self._rodar(100, falha=1)
        with self.assertRaisesRegex(ErroDeMontagem, "^falhou o limitador$"):
            self._rodar(100, falha=2)


if __name__ == "__main__":
    unittest.main()
