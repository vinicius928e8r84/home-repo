import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar import chave_do_mapa, compor
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_dono_cabelo import _m

CAIXA = (400, 400, 600, 600)


def _mascara(sem_ui=(), sem_aviso=(), cor_do_resto=(200, 200, 200)):
    import numpy as np
    from scripts.video.montar import dono
    rec = np.zeros((900, 900, 3), np.uint8)
    rec[400:600, 400:600] = 200
    rec[620:680, 300:380] = cor_do_resto
    rec[560:600, 580:600] = cor_do_resto
    placa = np.zeros((450, 450, 3), np.int16)
    return np.asarray(dono.mascara(rec, (placa, CAIXA), _m(), (sem_ui, sem_aviso, (0, 0))))


@exige_numpy
class MarcaFora(unittest.TestCase):
    def test_a_barra_que_aparece_fora_da_caixa_entra_na_mascara_se_ninguem_a_apaga(self):
        self.assertEqual(int(_mascara()[630:670, 310:370].max()), 255)

    def test_a_area_pintada_da_gravacao_sai_da_mascara_e_o_dono_fica(self):
        m = _mascara(sem_ui=[(280, 600, 400, 700)])
        self.assertEqual(int(m[630:670, 310:370].max()), 0)
        self.assertEqual(int(m[450:550, 450:550].min()), 255)

    def test_o_aviso_dentro_da_caixa_do_dono_sai_da_mascara_e_o_resto_da_caixa_fica(self):
        m = _mascara(sem_aviso=[(570, 550, 620, 620)])
        self.assertEqual(int(m[565:595, 585:598].max()), 0)
        self.assertEqual(int(m[420:540, 420:540].min()), 255)

    def test_mao_de_cor_de_pele_em_cima_da_area_pintada_fica_e_o_cinza_sai(self):
        pele = (230, 170, 140)
        m = _mascara(sem_ui=[(280, 600, 400, 700)], sem_aviso=[(570, 550, 620, 620)], cor_do_resto=pele)
        self.assertEqual(int(m[630:670, 310:370].max()), 255)
        self.assertGreater(int(m[565:595, 585:598].max()), 200)
        cinza = _mascara(sem_ui=[(280, 600, 400, 700)], sem_aviso=[(570, 550, 620, 620)])
        self.assertEqual(int(cinza[630:670, 310:370].max()), 0)
        self.assertEqual(int(cinza[565:595, 585:598].max()), 0)

    def test_aviso_fora_da_regiao_lida_nao_estoura(self):
        self.assertEqual(int(_mascara(sem_aviso=[(1810, 1036, 1920, 1080)])[450:550, 450:550].min()), 255)


@exige_numpy
class AvisoNoMapaPronto(unittest.TestCase):
    def test_o_aviso_do_tldraw_e_pintado_com_o_fundo_so_na_caixa_pedida(self):
        import numpy as np
        q = np.full((100, 100, 3), 200, np.uint8)
        saida = compor.sem_aviso(q, [12, 12, 12], [[80, 90, 100, 100]])
        self.assertEqual(saida[95, 90].tolist(), [12, 12, 12])
        self.assertEqual(saida[89, 90].tolist(), [200, 200, 200])
        self.assertEqual(saida[95, 79].tolist(), [200, 200, 200])


class EntradasDoMapa(unittest.TestCase):
    def _P(self, entradas, ancoras):
        arq = Path(tempfile.mkdtemp()) / "entradas.json"
        arq.write_text(json.dumps(entradas), encoding="utf-8")
        trechos = [{"i": 0, "cena": 1, "inicio": 100.0, "fim": 110.0}, {"i": 1, "cena": 1, "inicio": 200.0, "fim": 210.0}]
        return SimpleNamespace(raiz=".", pd=SimpleNamespace(quadro=SimpleNamespace(fps=30)), trechos=trechos,
                               cenas={1: {"mapa": {"arquivo": "m.mp4", "entradas": str(arq), "ancoras": ancoras}}, 2: {}})

    def test_entrada_do_clipe_volta_para_a_hora_da_gravacao_e_depois_para_o_corte(self):
        P = self._P([51.0, 62.0], [[100.0, 110.0, 50.0, 1.0], [200.0, 210.0, 60.0, 2.0]])
        segs = [{"k": 0, "f0": 3000, "n": 300, "t": 0.0}, {"k": 1, "f0": 6000, "n": 300, "t": 10.0}]
        self.assertEqual(chave_do_mapa.entradas_do_mapa(P, segs), [1.0, 14.0])

    def test_entradas_em_objetos_usam_o_campo_v71(self):
        P = self._P([{"v71": 51.0, "palavra": "x"}], [[100.0, 110.0, 50.0, 1.0]])
        segs = [{"k": 0, "f0": 3000, "n": 300, "t": 0.0}]
        self.assertEqual(chave_do_mapa.entradas_do_mapa(P, segs), [1.0])

    def test_entrada_que_cai_num_pedaco_cortado_some(self):
        P = self._P([90.0], [[100.0, 110.0, 50.0, 1.0]])
        self.assertEqual(chave_do_mapa.entradas_do_mapa(P, []), [])

    def test_duas_fontes_com_as_mesmas_horas_cada_entrada_vai_para_o_trecho_da_sua_cena(self):
        P = self._P([51.0], [[100.0, 110.0, 50.0, 1.0]])
        P.trechos = [{"i": 0, "cena": 2, "inicio": 100.0, "fim": 110.0}, {"i": 1, "cena": 1, "inicio": 100.0, "fim": 110.0}]
        segs = [{"k": 0, "f0": 3000, "n": 300, "t": 0.0}, {"k": 1, "f0": 3000, "n": 300, "t": 10.0}]
        self.assertEqual(chave_do_mapa.entradas_do_mapa(P, segs), [11.0])

    def test_entrada_dentro_de_um_corte_do_trecho_some_e_a_de_depois_do_corte_anda_com_ele(self):
        P = self._P([55.0, 57.0], [[100.0, 110.0, 50.0, 1.0]])
        P.trechos = [{"i": 0, "cena": 1, "inicio": 100.0, "fim": 110.0}]
        segs = [{"k": 0, "f0": 3000, "n": 120, "t": 0.0}, {"k": 0, "f0": 3180, "n": 120, "t": 4.0}]
        self.assertEqual(chave_do_mapa.entradas_do_mapa(P, segs), [5.0])

    def test_cena_sem_lista_de_entradas_nao_traz_nada(self):
        P = self._P([51.0], [[100.0, 110.0, 50.0, 1.0]])
        del P.cenas[1]["mapa"]["entradas"]
        self.assertEqual(chave_do_mapa.entradas_do_mapa(P, []), [])


if __name__ == "__main__":
    unittest.main()
