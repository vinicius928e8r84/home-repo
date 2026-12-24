import unittest
import unittest.mock
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy

CAIXA = [20, 20, 220, 220]


def _m(**mudar):
    m = SimpleNamespace(silhueta_limiar=5, silhueta_fecho=14, silhueta_minima=0.05, silhueta_salto=0.35, pena=2.0)
    for k, v in mudar.items():
        setattr(m, k, v)
    return m


def _quadro(com_dono=True, furo=False):
    import numpy as np
    rec = np.full((260, 260, 3), 11, np.uint8)
    if com_dono:
        rec[80:220, 70:170] = 120
        if furo:
            rec[140:160, 100:120] = 11
    return rec


@exige_numpy
class SilhuetaDoDono(unittest.TestCase):
    def test_dentro_da_silhueta_vale_a_camera_e_fora_dela_o_mapa(self):
        from scripts.video.montar import dono
        masc, _ = dono.mascara_da_silhueta(_quadro(), CAIXA, _m(), None)
        import numpy as np
        a = np.asarray(masc)
        self.assertGreater(a[150, 120], 250)
        self.assertEqual(int(a[30:60, 30:60].max()), 0)
        self.assertEqual(int(a[230:, :].max()), 0)

    def test_buraco_dentro_do_dono_e_preenchido(self):
        from scripts.video.montar import dono
        import numpy as np
        masc, _ = dono.mascara_da_silhueta(_quadro(furo=True), CAIXA, _m(), None)
        self.assertGreater(np.asarray(masc)[150, 110], 250)

    def test_quadro_sem_silhueta_usa_a_do_quadro_anterior(self):
        from scripts.video.montar import dono
        import numpy as np
        _, ultima = dono.mascara_da_silhueta(_quadro(), CAIXA, _m(), None)
        masc, usada = dono.mascara_da_silhueta(_quadro(com_dono=False), CAIXA, _m(), ultima)
        self.assertIs(usada, ultima)
        self.assertGreater(np.asarray(masc)[150, 120], 250)

    def test_sem_silhueta_e_sem_anterior_nao_cobre_nada(self):
        from scripts.video.montar import dono
        import numpy as np
        masc, usada = dono.mascara_da_silhueta(_quadro(com_dono=False), CAIXA, _m(), None)
        self.assertIsNone(usada)
        self.assertEqual(int(np.asarray(masc).max()), 0)

    def test_folga_de_cima_sobe_a_caixa_sem_passar_do_quadro(self):
        from scripts.video.montar import dono
        m = _m(silhueta_folga_cima=40, silhueta_folga_lado=0)
        self.assertEqual(dono.caixa_da_silhueta([100, 300, 500, 1000], m, 640), [100, 260, 500, 1000])
        self.assertEqual(dono.caixa_da_silhueta([100, 10, 500, 1000], m, 640), [100, 0, 500, 1000])

    def test_folga_de_lado_alarga_a_caixa_sem_sair_do_quadro(self):
        from scripts.video.montar import dono
        m = _m(silhueta_folga_cima=0, silhueta_folga_lado=100)
        self.assertEqual(dono.caixa_da_silhueta([150, 300, 500, 1000], m, 640), [50, 300, 600, 1000])
        self.assertEqual(dono.caixa_da_silhueta([30, 300, 560, 1000], m, 640), [0, 300, 640, 1000])

    def test_mutante_sem_fechar_buracos_o_furo_aparece(self):
        from scripts.video.montar import dono
        import numpy as np
        with unittest.mock.patch.object(dono, "_preencher_buracos", side_effect=lambda x: x.astype(bool)), \
                unittest.mock.patch.object(dono, "_fechar", side_effect=lambda x, k=1: x):
            masc, _ = dono.mascara_da_silhueta(_quadro(furo=True), CAIXA, _m(), None)
        self.assertEqual(int(np.asarray(masc)[150, 110]), 0)

    def test_mutante_fecho_zero_passado_direto_ao_opencv_mostraria_o_dono(self):
        from scripts.video.montar import dono
        import numpy as np
        masc, ultima = dono.mascara_da_silhueta(_quadro(), CAIXA, _m(silhueta_fecho=0), None)
        self.assertIsNone(ultima)
        self.assertEqual(int(np.asarray(masc).max()), 0)

    def test_texto_na_folga_nao_gruda_e_ombro_continua(self):
        from scripts.video.montar import dono
        import numpy as np
        rec = np.full((260, 260, 3), 11, np.uint8)
        orig = [90, 80, 210, 220]
        folga = [20, 40, 220, 220]
        rec[90:220, 60:200] = 120
        rec[105:130, 32:50] = 200
        s = dono.silhueta(rec, folga, _m(), orig)
        self.assertTrue(bool(s[120 - folga[1], 70 - folga[0]]))
        self.assertFalse(bool(s[115 - folga[1], 40 - folga[0]]))

    def test_dono_silhueta_desligada_nao_muda(self):
        from scripts.video.montar import dono
        import numpy as np
        m = _m(silhueta=False, fundo=(12, 12, 12), alcance=(20, 20))
        pd = SimpleNamespace(mapa=m, quadro=SimpleNamespace(largura=260, altura=260))
        placa = np.full((260, 260, 3), 11, np.uint8)
        d = dono.Dono(pd, (placa, [20, 40, 220, 220]), 1.0).sobre_mapa(True, [90, 80, 210, 220])
        self.assertFalse(d.so_a_silhueta)

    def test_dono_com_silhueta_aplica_caixa_original(self):
        from scripts.video.montar import dono
        import numpy as np
        m = _m(silhueta=True, fundo=(12, 12, 12), alcance=(20, 20), cursor=None)
        pd = SimpleNamespace(mapa=m, quadro=SimpleNamespace(largura=260, altura=260))
        rec = np.full((260, 260, 3), 11, np.uint8)
        rec[90:220, 60:200] = 120
        rec[105:130, 32:50] = 200
        d = dono.Dono(pd, (rec, [20, 40, 220, 220]), 1.0).sobre_mapa(True, [90, 80, 210, 220])
        with unittest.mock.patch.object(dono, "tirar_cursor", side_effect=lambda q, f, c: (q, [])):
            _, masc, onde = d.camada(rec)
        a = np.asarray(masc)
        self.assertGreater(int(a[120 - onde[1], 70 - onde[0]]), 250)
        self.assertEqual(int(a[115 - onde[1], 40 - onde[0]]), 0)

    def test_mutante_sem_filtrar_antes_do_fecho_o_texto_gruda(self):
        from scripts.video.montar import dono
        import numpy as np
        rec = np.full((260, 260, 3), 11, np.uint8)
        orig = [90, 80, 210, 220]
        folga = [20, 40, 220, 220]
        rec[90:220, 60:200] = 120
        rec[105:130, 32:50] = 200
        with unittest.mock.patch.object(dono, "_dentro_da_caixa", side_effect=lambda meio, caixa, original: meio):
            s = dono.silhueta(rec, folga, _m(), orig)
        self.assertTrue(bool(s[115 - folga[1], 40 - folga[0]]))

    def test_mutante_filtrando_so_depois_do_fecho_o_texto_gruda(self):
        from scripts.video.montar import dono
        import numpy as np
        rec = np.full((260, 260, 3), 11, np.uint8)
        orig = [90, 80, 210, 220]
        folga = [20, 40, 220, 220]
        rec[90:220, 60:200] = 120
        rec[105:130, 32:50] = 200
        s = dono._dentro_da_caixa(dono.silhueta(rec, folga, _m(), None), folga, orig)
        self.assertTrue(bool(s[115 - folga[1], 40 - folga[0]]))


def _com_mao(cor=(200, 140, 110), lado=60):
    import numpy as np
    rec = np.full((260, 460, 3), 11, np.uint8)
    rec[90:220, 60:200] = 120
    rec[150:150 + lado, 300:300 + lado] = cor
    return rec


@exige_numpy
class MaoSolta(unittest.TestCase):
    def _mascara(self, rec, mao, d=None):
        from scripts.video.montar import dono
        import numpy as np
        m = _m(silhueta=True, silhueta_mao=mao, fundo=(12, 12, 12), alcance=(20, 20), cursor=None)
        pd = SimpleNamespace(mapa=m, quadro=SimpleNamespace(largura=460, altura=260))
        d = d or dono.Dono(pd, (rec, [20, 40, 420, 230]), 1.0).sobre_mapa(True, [60, 90, 200, 220])
        with unittest.mock.patch.object(dono, "tirar_cursor", side_effect=lambda q, f, c: (q, [])):
            _, masc, onde = d.camada(rec)
        a = np.zeros((260, 460), np.uint8)
        a[onde[1]:onde[1] + masc.height, onde[0]:onde[0] + masc.width] = np.asarray(masc)
        return a, d

    def test_a_mao_solta_fica_e_sem_o_campo_some(self):
        com, _ = self._mascara(_com_mao(), 1500)
        sem, _ = self._mascara(_com_mao(), 0)
        self.assertGreater(int(com[180, 330]), 250)
        self.assertEqual(int(sem[180, 330]), 0)
        self.assertTrue(bool((com[:, :250] == sem[:, :250]).all()))

    def test_mao_que_encosta_no_corpo_fica_inteira_com_a_silhueta_recusada(self):
        sem_mao = _com_mao(lado=0)
        encostada = sem_mao.copy()
        encostada[120:220, 190:290] = (200, 140, 110)
        _, d = self._mascara(sem_mao, 1500)
        antes = d.ultima
        com, d = self._mascara(encostada, 1500, d)
        self.assertIs(d.ultima, antes)
        self.assertGreater(int(com[130:210, 195:280].min()), 250)

    def test_barra_da_esquerda_apaga_ate_a_borda_e_a_da_direita_so_o_retangulo(self):
        from scripts.video.montar import dono
        corpo = dono._corpo_sem_as_barras((100, 300), [100, 0, 200, 100], [[70, 10, 90, 30], [210, 50, 230, 70]], 60)
        self.assertFalse(bool(corpo[20, 40:90].any()))
        self.assertTrue(bool(corpo[20, 90:260].all()))
        self.assertFalse(bool(corpo[60, 210:230].any()))
        self.assertTrue(bool(corpo[60, 40:210].all() and corpo[60, 230:260].all()))

    def test_campo_zerado_nao_entra_na_chave_do_clipe(self):
        from scripts.video.montar import compor
        P = SimpleNamespace(pd=SimpleNamespace(mapa=SimpleNamespace(silhueta=True, silhueta_mao=0, silhueta_margem=0)))
        self.assertEqual(set(compor._campos_do_mapa(P, {"dono": [0, 0, 1, 1]})), {"silhueta"})
        P.pd.mapa.silhueta_mao, P.pd.mapa.silhueta_margem = 3000, 120
        campos = compor._campos_do_mapa(P, {"dono": [0, 0, 1, 1]})
        self.assertEqual((campos["silhueta_mao"], campos["silhueta_margem"]), (3000, 120))

    def _ombro(self, **campos):
        from scripts.video.montar import dono
        rec = _com_mao(lado=0)
        rec[150:220, 200:310] = 40
        m = _m(silhueta=True, silhueta_mao=1500, fundo=(12, 12, 12), alcance=(20, 20), cursor=None, **campos)
        pd = SimpleNamespace(mapa=m, quadro=SimpleNamespace(largura=460, altura=260))
        d = dono.Dono(pd, (rec, [20, 40, 420, 230]), 1.0).sobre_mapa(True, [60, 90, 200, 220])
        return self._mascara(rec, 1500, d)[0][160:210, 205:300]

    def test_ombro_largo_fica_inteiro_com_a_margem_e_sai_cortado_sem_ela(self):
        self.assertGreater(int(self._ombro(silhueta_margem=120).min()), 250)
        self.assertEqual(int(self._ombro()[:, -20:].max()), 0)
        self.assertTrue(bool((self._ombro() == self._ombro(silhueta_margem=0)).all()))

    def test_a_parte_desliga_a_caixa_do_selo_e_o_ombro_fica_inteiro(self):
        from scripts.video.montar import padrao
        selo = [[240, 185, 460, 260]]
        self.assertEqual(int(self._ombro(silhueta_margem=120, sem_aviso=selo)[40:, 50:].max()), 0)
        desligado = padrao.carregar({"mapa": {"sem_aviso": []}}).mapa.sem_aviso
        self.assertEqual(list(desligado), [])
        self.assertGreater(int(self._ombro(silhueta_margem=120, sem_aviso=desligado).min()), 250)

    def test_bloco_cinza_do_tamanho_da_mao_nao_volta(self):
        com, _ = self._mascara(_com_mao(cor=(180, 180, 180)), 1500)
        self.assertEqual(int(com[180, 330]), 0)

    def test_traco_fino_com_cor_de_pele_nao_volta(self):
        rec = _com_mao(lado=0)
        rec[150:156, 230:400] = (220, 140, 60)
        com, _ = self._mascara(rec, 1500)
        self.assertEqual(int(com[153, 330]), 0)

    def test_barra_cinza_encostada_na_mao_nao_entra(self):
        rec = _com_mao()
        rec[150:210, 200:300] = (200, 140, 110)
        rec[190:205, 360:410] = 60
        com, _ = self._mascara(rec, 1500)
        self.assertGreater(int(com[180, 330]), 250)
        self.assertEqual(int(com[197, 390]), 0)

    def test_ombro_na_margem_do_corpo_continua(self):
        rec = _com_mao(lado=0)
        rec[150:220, 200:240] = 40
        com, _ = self._mascara(rec, 1500)
        self.assertGreater(int(com[190, 230]), 250)

    def test_barra_dentro_da_caixa_do_dono_sai_pelo_retangulo_do_aviso(self):
        from scripts.video.montar import dono
        rec = _com_mao(lado=0)
        rec[190:210, 40:64] = 60
        m = _m(silhueta=True, silhueta_mao=1500, fundo=(12, 12, 12), alcance=(20, 20), cursor=None, sem_aviso=[[30, 185, 60, 220]])
        pd = SimpleNamespace(mapa=m, quadro=SimpleNamespace(largura=460, altura=260))
        d = dono.Dono(pd, (rec, [20, 40, 420, 230]), 1.0).sobre_mapa(True, [35, 90, 200, 220])
        self.assertEqual(int(self._mascara(rec, 1500, d)[0][200, 50]), 0)
        m.sem_aviso = []
        self.assertGreater(int(self._mascara(rec, 1500, d)[0][200, 50]), 250)

    def test_mao_que_ja_estava_na_tela_so_sai_quando_fica_bem_menor(self):
        pequena = _com_mao(lado=36)
        nova, _ = self._mascara(pequena, 1500)
        _, d = self._mascara(_com_mao(), 1500)
        segue, _ = self._mascara(pequena, 1500, d)
        self.assertEqual(int(nova[168, 318]), 0)
        self.assertGreater(int(segue[168, 318]), 250)


if __name__ == "__main__":
    unittest.main()
