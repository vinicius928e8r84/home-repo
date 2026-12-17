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
FALHA, OK, AVISO = "falha", "ok", "aviso"


def ruido(segundos, db, semente=1):
    x = np.random.default_rng(semente).standard_normal(int(segundos * TAXA))
    return (x / x.std() * 10 ** (db / 20)).astype(np.float32)


def silencio(segundos):
    return np.zeros(int(segundos * TAXA), dtype=np.float32)


def trecho(num, t0, t1, **extra):
    return {"num": num, "t0": t0, "t1": t1, "continua": False, "internos": [], "enxerto": None, **extra}


def dois_trechos(entre, antes_db=-12.0, depois_db=-12.0, cola=4.0):
    x = np.concatenate([ruido(cola, antes_db, 1), entre, ruido(cola, depois_db, 2)])
    t = cola + len(entre) / TAXA
    return x, [trecho(1, 0.0, cola), trecho(2, t, t + cola)]


def conferir(x, trs):
    pasta = Path(tempfile.mkdtemp())
    (pasta / "voz-pronta.wav").write_bytes(b"x")
    c = SimpleNamespace(rel=Relatorio(), parte=SimpleNamespace(trab=pasta))
    with mock.patch.object(corte_seco, "trechos_no_video", return_value=trs), mock.patch.object(corte_seco, "decodificar_som", return_value=x[:, None]):
        corte_seco.conferir_corte_seco(c)
    return c.rel.itens


def estados(x, trs):
    return [i["estado"] for i in conferir(x, trs)]


def com_buraco(inicio, duracao, **extra):
    x = np.concatenate([ruido(inicio, -12.0, 1), silencio(duracao), ruido(8.0 - inicio - duracao, -12.0, 2)])
    return x, [trecho(1, 0.0, 8.0, **extra)]


def com_fim_mudo(zeros, barulho):
    x = np.concatenate([ruido(3.9, -12.0, 1), silencio(zeros), ruido(barulho, -50.0, 3), ruido(4.0, -12.0, 2)])
    t = 3.9 + zeros + barulho
    return x, [trecho(1, 0.0, t, enxerto=zeros + barulho), trecho(2, t, t + 4.0)]


def com_cauda(db_fim, db_pico):
    esquerda = np.concatenate([ruido(3.75, -9.0, 1), ruido(0.1, db_pico, 4), ruido(0.15, db_fim, 5)])
    x = np.concatenate([esquerda, ruido(4.0, -9.0, 2)])
    return x, [trecho(1, 0.0, 4.0), trecho(2, 4.0, 8.0)]


def com_ataque(db_ini, db_pico):
    direita = np.concatenate([ruido(0.15, db_ini, 5), ruido(0.1, db_pico, 4), ruido(3.75, -9.0, 2)])
    x = np.concatenate([ruido(4.0, -9.0, 1), direita])
    return x, [trecho(1, 0.0, 4.0), trecho(2, 4.0, 8.0)]


@exige_numpy
class Medidas(unittest.TestCase):
    def test_o_nivel_de_um_ruido_de_menos_20_db(self):
        self.assertAlmostEqual(float(corte_seco.niveis(ruido(1.0, -20.0)).mean()), -20.0, places=0)

    def test_silencio_digital_e_menos_120_db(self):
        self.assertEqual(float(corte_seco.niveis(silencio(0.1)).max()), -120.0)

    def test_os_limites_de_partida_estao_no_arquivo(self):
        lim = LIMITES["corte_seco"]
        self.assertEqual((lim["nivel_db"], lim["queda_db"], lim["janela_s"], lim["referencia_s"], lim["percentil"]), (12.0, 12.0, 0.25, 2.0, 90))
        self.assertEqual((lim["buraco_minimo_s"], lim["buraco_perto_s"], lim["buraco_db"]), (0.1, 0.3, -100.0))

    def test_medida_perto_do_comeco_do_arquivo_nao_existe(self):
        x = ruido(1.0, -12.0)
        self.assertIsNone(corte_seco.medir(x, corte_seco.niveis(x), 0.1))

    def test_a_queda_e_a_subida_saem_em_db(self):
        x, trs = com_cauda(-19.0, -3.0)
        m = corte_seco.medir(x, corte_seco.niveis(x), 4.0)
        self.assertAlmostEqual(m["queda"], 16.0, delta=2.0)
        self.assertAlmostEqual(m["fim_alto"], -10.0, delta=2.0)
        self.assertAlmostEqual(m["subida"], 0.0, delta=3.0)
        x, trs = com_ataque(-19.0, -3.0)
        m = corte_seco.medir(x, corte_seco.niveis(x), 4.0)
        self.assertAlmostEqual(m["subida"], 16.0, delta=2.0)
        self.assertAlmostEqual(m["ini_alto"], -10.0, delta=2.0)


@exige_numpy
class CorteSeco(unittest.TestCase):
    def secos(self, x, trs):
        return corte_seco.julgar(x, trs)["secos"]

    def test_fala_forte_colada_a_seco_dos_dois_lados_e_corte_seco(self):
        self.assertEqual(len(self.secos(*dois_trechos(silencio(0.0)))), 1)

    def test_um_degrau_de_fala_forte_para_fala_forte_dentro_do_trecho_tambem(self):
        x = np.concatenate([ruido(4.0, -12.0, 1), ruido(4.0, -12.0, 2)])
        self.assertEqual(len(self.secos(x, [trecho(1, 0.0, 8.0, internos=[(4.0, 5.0)])])), 1)

    def test_fade_de_30_ms_antes_e_depois_passa(self):
        rampa = np.linspace(1.0, 0.0, int(0.03 * TAXA), dtype=np.float32)
        a, b = ruido(4.0, -12.0, 1), ruido(4.0, -12.0, 2)
        a[-len(rampa):] *= rampa
        b[:len(rampa)] *= rampa[::-1]
        self.assertEqual(self.secos(np.concatenate([a, b]), [trecho(1, 0.0, 4.0), trecho(2, 4.0, 8.0)]), [])

    def test_tom_de_sala_no_meio_passa(self):
        self.assertEqual(self.secos(*dois_trechos(ruido(0.3, -50.0, 3))), [])

    def test_fala_forte_de_um_lado_e_fraca_do_outro_passa(self):
        self.assertEqual(self.secos(*dois_trechos(silencio(0.0), depois_db=-35.0)), [])
        self.assertEqual(self.secos(*dois_trechos(silencio(0.0), antes_db=-35.0)), [])

    def test_cauda_de_fala_que_cai_passa(self):
        self.assertEqual(self.secos(*com_cauda(-34.0, -12.0)), [])

    def test_ataque_de_fala_que_sobe_passa(self):
        self.assertEqual(self.secos(*com_ataque(-34.0, -12.0)), [])

    def test_um_corte_na_sala_quase_muda_nao_e_corte_seco(self):
        self.assertEqual(self.secos(ruido(8.0, -60.0, 1), [trecho(1, 0.0, 4.0), trecho(2, 4.0, 8.0)]), [])

    def test_so_a_queda_de_12_db_ou_mais_tira_o_corte_seco_mesmo_com_o_nivel_dentro(self):
        self.assertEqual(self.secos(*com_cauda(-19.0, -3.0)), [])

    def test_so_a_subida_de_12_db_ou_mais_tira_o_corte_seco_mesmo_com_o_nivel_dentro(self):
        self.assertEqual(self.secos(*com_ataque(-19.0, -3.0)), [])

    def test_queda_e_subida_pequenas_com_o_nivel_dentro_e_corte_seco(self):
        self.assertEqual(len(self.secos(*com_cauda(-12.0, -9.0))), 1)


@exige_numpy
class Buraco(unittest.TestCase):
    def test_zeros_de_0_26_s_na_emenda_reprovam_como_em_04_46_35(self):
        r = corte_seco.julgar(*dois_trechos(silencio(0.26)))
        self.assertEqual(len(r["graves"]), 1)
        self.assertIn("0.26 s de silêncio digital", r["graves"][0])

    def test_tom_de_sala_de_verdade_na_pausa_passa(self):
        r = corte_seco.julgar(*dois_trechos(ruido(0.3, -50.0, 3)))
        self.assertEqual((r["graves"], r["leves"]), ([], []))

    def test_buraco_de_0_1_s_na_emenda_ja_reprova(self):
        self.assertEqual(len(corte_seco.julgar(*dois_trechos(silencio(0.1)))["graves"]), 1)

    def test_buraco_abaixo_de_0_1_s_nao_conta(self):
        r = corte_seco.julgar(*dois_trechos(silencio(0.08)))
        self.assertEqual((r["graves"], r["leves"]), ([], []))

    def test_tom_de_sala_com_ruido_no_fim_do_trecho_passa(self):
        self.assertEqual(corte_seco.julgar(*com_fim_mudo(0.0, 0.12))["graves"], [])


@exige_numpy
class MutantesDoCorteSeco(unittest.TestCase):
    def exigir(self, x, trs, esperado):
        self.assertEqual(estados(x, trs), esperado)

    def buraco_na_emenda_reprova_e_nao_vira_aviso(self):
        self.exigir(*dois_trechos(silencio(0.26)), [FALHA, OK, OK])
        self.exigir(*dois_trechos(silencio(0.1)), [FALHA, OK, OK])
        self.exigir(*dois_trechos(silencio(0.08)), [OK, OK, OK])
        self.exigir(*dois_trechos(ruido(0.3, -50.0, 3)), [OK, OK, OK])

    def buraco_conta_so_perto_do_corte(self):
        self.exigir(*com_buraco(2.0, 0.4), [OK, AVISO, OK])
        self.exigir(*com_buraco(4.0, 0.4, internos=[(4.0, 5.0)]), [FALHA, OK, OK])
        self.exigir(*com_buraco(4.35, 0.2, internos=[(4.0, 5.0)]), [OK, AVISO, AVISO])
        self.exigir(*com_buraco(4.25, 0.2, internos=[(4.0, 5.0)]), [FALHA, OK, AVISO])
        self.exigir(*com_buraco(3.9, 0.2, internos=[(4.0, 5.0)]), [FALHA, OK, OK])
        self.exigir(*com_buraco(3.0, 0.2, internos=[(4.0, 5.0)]), [OK, AVISO, AVISO])
        self.exigir(*com_buraco(3.4, 0.5, internos=[(4.0, 5.0)]), [FALHA, OK, AVISO])

    def emenda_que_continua_a_gravacao_nao_e_corte(self):
        x, trs = dois_trechos(silencio(0.26))
        trs[0]["continua"] = True
        self.exigir(x, trs, [OK, AVISO, OK])

    def tom_de_sala_mudo_reprova_e_o_com_ruido_passa(self):
        self.exigir(*com_fim_mudo(0.06, 0.0), [FALHA, OK, OK])
        self.exigir(*com_fim_mudo(0.04, 0.04), [OK, OK, OK])
        self.exigir(*com_fim_mudo(0.0, 0.08), [OK, OK, OK])
        self.exigir(*com_fim_mudo(0.03, 0.0), [OK, OK, OK])

    def corte_seco_so_avisa_e_exige_os_dois_lados_sem_cauda_nem_ataque(self):
        self.exigir(*dois_trechos(silencio(0.0)), [OK, OK, AVISO])
        self.exigir(*dois_trechos(silencio(0.0), depois_db=-35.0), [OK, OK, OK])
        self.exigir(*dois_trechos(silencio(0.0), antes_db=-35.0), [OK, OK, OK])
        self.exigir(*com_cauda(-34.0, -12.0), [OK, OK, OK])
        self.exigir(*com_ataque(-34.0, -12.0), [OK, OK, OK])

    def queda_e_subida_de_12_db_tiram_o_corte_seco_so_por_eles(self):
        self.exigir(*com_cauda(-19.0, -3.0), [OK, OK, OK])
        self.exigir(*com_ataque(-19.0, -3.0), [OK, OK, OK])
        self.exigir(*com_cauda(-12.0, -9.0), [OK, OK, AVISO])
        self.exigir(*com_ataque(-12.0, -9.0), [OK, OK, AVISO])

    def corte_em_fala_fraca_ou_silencio_nao_e_corte_seco(self):
        self.exigir(ruido(8.0, -60.0, 1), [trecho(1, 0.0, 4.0), trecho(2, 4.0, 8.0)], [OK, OK, OK])
        quase = np.concatenate([ruido(3.75, -33.0, 1), ruido(0.5, -44.0, 2), ruido(3.75, -33.0, 3)])
        self.exigir(quase, [trecho(1, 0.0, 4.0), trecho(2, 4.0, 8.0)], [OK, OK, OK])

    def sem_o_som_final_da_voz_nao_mede(self):
        c = SimpleNamespace(rel=Relatorio(), parte=SimpleNamespace(trab=Path(tempfile.mkdtemp())))
        corte_seco.conferir_corte_seco(c)
        self.assertEqual([i["estado"] for i in c.rel.itens], ["sem medida"])

    def test_mutante_silencio_digital_colado_no_corte_ou_tom_a_seco(self):
        self.assertEqual(estados(*dois_trechos(silencio(0.26))), [FALHA, OK, OK])
        self.buraco_na_emenda_reprova_e_nao_vira_aviso()
        self.buraco_conta_so_perto_do_corte()
        self.emenda_que_continua_a_gravacao_nao_e_corte()
        self.tom_de_sala_mudo_reprova_e_o_com_ruido_passa()
        self.corte_seco_so_avisa_e_exige_os_dois_lados_sem_cauda_nem_ataque()
        self.queda_e_subida_de_12_db_tiram_o_corte_seco_so_por_eles()
        self.corte_em_fala_fraca_ou_silencio_nao_e_corte_seco()
        self.sem_o_som_final_da_voz_nao_mede()
