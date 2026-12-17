import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import corte_seco
    from scripts.video.conferir.base import LIMITES, Relatorio

TAXA = 48000


def ruido(segundos, db, semente=1):
    n = int(segundos * TAXA)
    x = np.random.default_rng(semente).standard_normal(n)
    return (x / x.std() * 10 ** (db / 20)).astype(np.float32)


def silencio(segundos):
    return np.zeros(int(segundos * TAXA), dtype=np.float32)


def trecho(num, t0, t1, **extra):
    base = {"num": num, "t0": t0, "t1": t1, "continua": False, "internos": [], "enxerto": None}
    return {**base, **extra}


def dois_trechos(entre, antes_db=-12.0, depois_db=-12.0, cola=4.0):
    x = np.concatenate([ruido(cola, antes_db, 1), entre, ruido(cola, depois_db, 2)])
    t = cola + len(entre) / TAXA
    return x, [trecho(1, 0.0, cola), trecho(2, t, t + cola)]


@exige_numpy
class Medidas(unittest.TestCase):
    def test_o_nivel_de_um_ruido_de_menos_20_db(self):
        self.assertAlmostEqual(float(corte_seco.niveis(ruido(1.0, -20.0)).mean()), -20.0, places=0)

    def test_silencio_digital_e_menos_120_db(self):
        self.assertEqual(float(corte_seco.niveis(silencio(0.1)).max()), -120.0)

    def test_os_limites_de_partida_estao_no_arquivo(self):
        lim = LIMITES["corte_seco"]
        self.assertEqual((lim["nivel_db"], lim["queda_db"], lim["janela_s"], lim["referencia_s"], lim["percentil"]), (12.0, 12.0, 0.25, 2.0, 90))

    def test_emenda_que_continua_a_gravacao_nao_e_corte(self):
        trs = [trecho(1, 0.0, 4.0, continua=True), trecho(2, 4.0, 8.0, internos=[(6.0, 7.0)])]
        self.assertEqual([(t, tipo) for t, _, tipo in corte_seco.cortes(trs)], [(6.0, "interno")])

    def test_medida_perto_do_comeco_do_arquivo_nao_existe(self):
        x = ruido(1.0, -12.0)
        self.assertIsNone(corte_seco.medir(x, corte_seco.niveis(x), 0.1))


@exige_numpy
class CorteSeco(unittest.TestCase):
    def secos(self, entre, **kw):
        x, trs = dois_trechos(entre, **kw)
        return corte_seco.julgar(x, trs)["secos"]

    def test_fala_forte_colada_a_seco_dos_dois_lados_e_corte_seco(self):
        self.assertEqual(len(self.secos(silencio(0.0))), 1)

    def test_um_degrau_de_fala_forte_para_fala_forte_dentro_do_trecho_tambem(self):
        x = np.concatenate([ruido(4.0, -12.0, 1), ruido(4.0, -12.0, 2)])
        trs = [trecho(1, 0.0, 8.0, internos=[(4.0, 5.0)])]
        self.assertEqual(len(corte_seco.julgar(x, trs)["secos"]), 1)

    def test_fade_de_30_ms_antes_e_depois_passa(self):
        rampa = np.linspace(1.0, 0.0, int(0.03 * TAXA), dtype=np.float32)
        a, b = ruido(4.0, -12.0, 1), ruido(4.0, -12.0, 2)
        a[-len(rampa):] *= rampa
        b[:len(rampa)] *= rampa[::-1]
        trs = [trecho(1, 0.0, 4.0), trecho(2, 4.0, 8.0)]
        self.assertEqual(corte_seco.julgar(np.concatenate([a, b]), trs)["secos"], [])

    def test_tom_de_sala_no_meio_passa(self):
        self.assertEqual(self.secos(ruido(0.3, -50.0, 3)), [])

    def test_fala_forte_de_um_lado_e_fraca_do_outro_passa(self):
        self.assertEqual(self.secos(silencio(0.0), depois_db=-35.0), [])
        self.assertEqual(self.secos(silencio(0.0), antes_db=-35.0), [])

    def test_cauda_de_fala_que_cai_passa(self):
        a = ruido(4.0, -12.0, 1)
        a[-int(0.2 * TAXA):] = ruido(0.2, -34.0, 5)
        trs = [trecho(1, 0.0, 4.0), trecho(2, 4.0, 8.0)]
        self.assertEqual(corte_seco.julgar(np.concatenate([a, ruido(4.0, -12.0, 2)]), trs)["secos"], [])

    def test_ataque_de_fala_que_sobe_passa(self):
        b = ruido(4.0, -12.0, 2)
        b[:int(0.2 * TAXA)] = ruido(0.2, -34.0, 5)
        trs = [trecho(1, 0.0, 4.0), trecho(2, 4.0, 8.0)]
        self.assertEqual(corte_seco.julgar(np.concatenate([ruido(4.0, -12.0, 1), b]), trs)["secos"], [])

    def test_um_corte_no_silencio_inteiro_nao_e_corte_seco(self):
        x = silencio(8.0)
        self.assertEqual(corte_seco.julgar(x, [trecho(1, 0.0, 4.0), trecho(2, 4.0, 8.0)])["secos"], [])


@exige_numpy
class Buraco(unittest.TestCase):
    def julgar(self, entre, **extra):
        x, trs = dois_trechos(entre)
        for k, v in extra.items():
            trs[0][k] = v
        return corte_seco.julgar(x, trs)

    def test_zeros_de_0_26_s_na_emenda_reprovam_como_em_04_46_35(self):
        r = self.julgar(silencio(0.26))
        self.assertEqual(len(r["graves"]), 1)
        self.assertIn("0.26 s de silêncio digital", r["graves"][0])

    def test_tom_de_sala_de_verdade_na_pausa_passa(self):
        r = self.julgar(ruido(0.3, -50.0, 3))
        self.assertEqual((r["graves"], r["leves"]), ([], []))

    def test_buraco_curto_na_emenda_e_so_aviso(self):
        r = self.julgar(silencio(0.15))
        self.assertEqual((r["graves"], len(r["leves"])), ([], 1))

    def test_buraco_longo_longe_de_qualquer_corte_e_so_aviso(self):
        x = np.concatenate([ruido(4.0, -12.0, 1), silencio(0.4), ruido(4.0, -12.0, 2)])
        r = corte_seco.julgar(x, [trecho(1, 0.0, 8.4)])
        self.assertEqual((r["graves"], len(r["leves"])), ([], 1))

    def test_buraco_abaixo_de_0_1_s_nao_conta(self):
        r = self.julgar(silencio(0.08))
        self.assertEqual((r["graves"], r["leves"]), ([], []))

    def test_tom_de_sala_mudo_no_fim_do_trecho_reprova(self):
        x = np.concatenate([ruido(3.8, -12.0, 1), silencio(0.12), ruido(3.0, -12.0, 2)])
        trs = [trecho(1, 0.0, 3.92, enxerto=0.12), trecho(2, 3.92, 6.92)]
        r = corte_seco.julgar(x, trs)
        self.assertTrue(any("tom de sala" in g and "mudo" in g for g in r["graves"]))

    def test_tom_de_sala_com_ruido_no_fim_do_trecho_passa(self):
        x = np.concatenate([ruido(3.8, -12.0, 1), ruido(0.12, -50.0, 3), ruido(3.0, -12.0, 2)])
        trs = [trecho(1, 0.0, 3.92, enxerto=0.12), trecho(2, 3.92, 6.92)]
        self.assertEqual(corte_seco.julgar(x, trs)["graves"], [])


@exige_numpy
class NoRelatorio(unittest.TestCase):
    def conferir(self, entre, existe=True):
        x, trs = dois_trechos(entre)
        pasta = tempfile.mkdtemp()
        if existe:
            (Path(pasta) / "voz-pronta.wav").write_bytes(b"x")
        c = SimpleNamespace(rel=Relatorio(), parte=SimpleNamespace(trab=Path(pasta)))
        with mock.patch.object(corte_seco, "trechos_no_video", return_value=trs), mock.patch.object(corte_seco, "decodificar_som", return_value=x[:, None]):
            corte_seco.conferir_corte_seco(c)
        return [i["estado"] for i in c.rel.itens]

    def test_buraco_reprova_e_o_corte_seco_so_avisa(self):
        self.assertEqual(self.conferir(silencio(0.3)), ["falha", "ok", "ok"])
        self.assertEqual(self.conferir(silencio(0.0)), ["ok", "ok", "aviso"])

    def test_tudo_limpo_passa(self):
        self.assertEqual(self.conferir(ruido(0.3, -50.0, 3)), ["ok", "ok", "ok"])

    def test_sem_o_som_final_da_voz_nao_mede(self):
        self.assertEqual(self.conferir(silencio(0.3), existe=False), ["sem medida"])


@exige_numpy
class MutantesDoCorteSeco(unittest.TestCase):
    def julgar(self, entre, **kw):
        x, trs = dois_trechos(entre, **kw)
        return corte_seco.julgar(x, trs)

    def test_mutante_silencio_digital_colado_no_corte_ou_tom_a_seco(self):
        self.assertEqual(len(self.julgar(silencio(0.26))["graves"]), 1)
        self.assertEqual(self.julgar(ruido(0.3, -50.0, 3))["graves"], [])
        self.assertEqual(len(self.julgar(silencio(0.0))["secos"]), 1)
        rampa = np.linspace(1.0, 0.0, int(0.03 * TAXA), dtype=np.float32)
        a, b = ruido(4.0, -12.0, 1), ruido(4.0, -12.0, 2)
        a[-len(rampa):] *= rampa
        b[:len(rampa)] *= rampa[::-1]
        self.assertEqual(corte_seco.julgar(np.concatenate([a, b]), [trecho(1, 0.0, 4.0), trecho(2, 4.0, 8.0)])["secos"], [])
        self.assertEqual(self.julgar(silencio(0.0), depois_db=-35.0)["secos"], [])
        self.assertEqual(self.julgar(silencio(0.15))["graves"], [])
