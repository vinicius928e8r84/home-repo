import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import passada, passada_imagem, passada_parte
    from scripts.video.conferir.base import EXPERIMENTAL, FALHA, OK, Relatorio
    from scripts.video.conferir.bordas import mascara_de_fala
    from scripts.video.conferir.base import limiar_de_fala

FALA, CALADO = -20.0, -80.0
FALAS = 400


def db_da_emenda(pausa=100, volume=0.0, sala=(-50.0, -50.0), falas=FALAS):
    meio = pausa // 2
    blocos = [np.full(falas, FALA), np.full(meio, sala[0]), np.full(pausa - meio, sala[1]), np.full(falas, FALA + volume)]
    db = np.concatenate(blocos)
    return db, (falas + meio) * 0.005


def medir(**opcoes):
    db, t = db_da_emenda(**opcoes)
    return passada.medir_emenda(db, mascara_de_fala(db, []), limiar_de_fala(db), t)


def trecho(fonte, inicio, fim, tela="camera"):
    return {"fonte": fonte, "inicio": inicio, "fim": fim, "tela": tela}


@exige_numpy
class Passadas(unittest.TestCase):
    def test_outra_gravacao_ou_outra_tomada_da_mesma_e_troca_de_passada(self):
        a = trecho("a", 10.0, 12.0)
        self.assertTrue(passada.troca_de_passada(a, trecho("b", 10.0, 12.0), 5.0))
        self.assertTrue(passada.troca_de_passada(a, trecho("a", 3.0, 5.0), 5.0))
        self.assertTrue(passada.troca_de_passada(a, trecho("a", 17.0, 19.0), 5.0))
        self.assertFalse(passada.troca_de_passada(a, trecho("a", 16.9, 19.0), 5.0))
        self.assertFalse(passada.troca_de_passada(a, trecho("a", 12.0, 14.0), 5.0))
        self.assertFalse(passada.troca_de_passada(a, None, 5.0))

    def test_as_emendas_de_passada_saem_da_lista_no_tempo_do_video(self):
        P = SimpleNamespace(trechos=[trecho("a", 1.0, 2.0), trecho("a", 2.0, 3.0), trecho("b", 1.0, 2.0, "mapa"), trecho("b", 2.0, 3.0)])
        trs = [{"k": k, "num": k + 1, "cena": 1, "t1": 2.0 * (k + 1)} for k in range(4)]
        with mock.patch.object(passada, "trechos_no_video", return_value=trs):
            self.assertEqual(passada.emendas_de_passada(P), [{"de": 2, "para": 3, "t": 4.0, "cena": 1, "tela_de": "camera", "tela_para": "mapa"}])

    def test_emenda_igual_dos_dois_lados_passa(self):
        m = medir()
        self.assertEqual(passada.julgar_emenda(m), [])
        self.assertEqual(passada.nao_medidas(m), [])
        self.assertAlmostEqual(m["pausa"], 0.495, places=3)

    def test_mutante_corte_fora_da_pausa_reprova(self):
        self.assertEqual(passada.julgar_emenda(medir(pausa=71)), [])
        achados = passada.julgar_emenda(medir(pausa=70))
        self.assertEqual(len(achados), 1)
        self.assertIn("o corte não cai numa pausa: 0.345 s de silêncio em volta, pedido 0.350 s", achados[0])
        self.assertEqual(len(passada.julgar_emenda(medir(pausa=20))), 1)

    def test_mutante_corte_no_meio_da_fala_reprova(self):
        db = np.full(800, FALA)
        m = passada.medir_emenda(db, mascara_de_fala(db, []), limiar_de_fala(db), 2.0)
        self.assertEqual(m["pausa"], 0.0)
        self.assertEqual(len(passada.julgar_emenda(m)), 1)

    def test_mutante_volume_diferente_entre_os_lados_reprova(self):
        self.assertEqual(passada.julgar_emenda(medir(volume=2.9)), [])
        self.assertEqual(passada.julgar_emenda(medir(volume=-2.9)), [])
        achados = passada.julgar_emenda(medir(volume=3.1))
        self.assertEqual(len(achados), 1)
        self.assertIn("volume da fala muda 3.1 dB (-20.0 → -16.9 dB), no máximo 3.0 dB", achados[0])
        self.assertEqual(len(passada.julgar_emenda(medir(volume=-3.1))), 1)

    def test_mutante_tom_de_sala_diferente_entre_os_lados_reprova(self):
        self.assertEqual(passada.julgar_emenda(medir(sala=(-50.0, -44.1))), [])
        self.assertEqual(passada.julgar_emenda(medir(sala=(-44.1, -50.0))), [])
        achados = passada.julgar_emenda(medir(sala=(-50.0, -43.9)))
        self.assertEqual(len(achados), 1)
        self.assertIn("tom de sala muda 6.1 dB (-50.0 → -43.9 dB), no máximo 6.0 dB", achados[0])
        self.assertEqual(len(passada.julgar_emenda(medir(sala=(-43.9, -50.0)))), 1)
        silencio_morto = passada.julgar_emenda(medir(sala=(-50.0, -62.0)))
        self.assertEqual(len(silencio_morto), 1)

    def test_os_tres_defeitos_juntos_dao_tres_achados(self):
        self.assertEqual(len(passada.julgar_emenda(medir(pausa=40, volume=5.0, sala=(-50.0, -40.0)))), 3)

    def test_lado_sem_o_que_medir_fica_de_fora_e_e_dito(self):
        m = medir(pausa=30)
        self.assertEqual(passada.nao_medidas(m), ["tom de sala"])
        m = passada.medir_emenda(np.full(800, CALADO), np.zeros(800, dtype=bool), -30.0, 2.0)
        self.assertEqual(passada.nao_medidas(m), ["volume"])
        self.assertEqual(passada.nao_medidas({"volume": (None, None), "sala": (None, -50.0)}), ["volume", "tom de sala"])
        self.assertEqual(passada.julgar_emenda({"pausa": 1.0, "volume": (None, -20.0), "sala": (-50.0, None)}), [])


@exige_numpy
class Enquadramento(unittest.TestCase):
    ROSTO = (320.0, 180.0, 100.0)

    def depois(self, dx=0.0, dy=0.0, escala=1.0):
        x, y, w = self.ROSTO
        return (x + dx, y + dy, w * escala)

    def test_mesmo_rosto_passa(self):
        self.assertEqual(passada_imagem.julgar_rosto(self.ROSTO, self.ROSTO), [])

    def test_mutante_rosto_em_outro_lugar_reprova(self):
        self.assertEqual(passada_imagem.julgar_rosto(self.ROSTO, self.depois(dx=19.0)), [])
        self.assertEqual(passada_imagem.julgar_rosto(self.ROSTO, self.depois(dy=-19.0)), [])
        achados = passada_imagem.julgar_rosto(self.ROSTO, self.depois(dx=21.0))
        self.assertEqual(len(achados), 1)
        self.assertIn("o rosto muda de lugar 0.21 largura de rosto, no máximo 0.20", achados[0])
        self.assertEqual(len(passada_imagem.julgar_rosto(self.ROSTO, self.depois(dy=21.0))), 1)
        self.assertEqual(len(passada_imagem.julgar_rosto(self.ROSTO, self.depois(dx=-15.0, dy=15.0))), 1)

    def test_mutante_rosto_de_outro_tamanho_reprova(self):
        self.assertEqual(passada_imagem.julgar_rosto(self.ROSTO, self.depois(escala=1.14)), [])
        self.assertEqual(passada_imagem.julgar_rosto(self.ROSTO, self.depois(escala=0.86)), [])
        achados = passada_imagem.julgar_rosto(self.ROSTO, self.depois(escala=1.16))
        self.assertEqual(len(achados), 1)
        self.assertIn("o rosto muda de tamanho 16%, no máximo 15%", achados[0])
        self.assertEqual(len(passada_imagem.julgar_rosto(self.ROSTO, self.depois(escala=0.8))), 1)

    def test_rosto_que_nao_foi_lido_reprova_e_diz_de_que_lado(self):
        self.assertIn("antes do corte", passada_imagem.julgar_rosto(None, self.ROSTO)[0])
        self.assertIn("depois do corte", passada_imagem.julgar_rosto(self.ROSTO, None)[0])

    def imagem(self, classes):
        return {"taxa": 6, "classes": classes}

    def emenda(self, classe_antes, classe_depois, achar):
        classes = [classe_antes] * 12 + [classe_depois] * 12
        e = {"t": 2.0}
        with mock.patch.object(passada_imagem, "quadros_do_lado", side_effect=lambda v, ts: [np.zeros((360, 640), dtype=np.uint8)] * len(ts)):
            return passada_imagem.enquadramento_da_emenda("v.mp4", self.imagem(classes), e, achar)

    def test_so_compara_o_enquadramento_quando_o_rosto_aparece_igual_dos_dois_lados(self):
        achar = mock.Mock(return_value=self.ROSTO)
        self.assertEqual(self.emenda("camera", "camera", achar), [])
        self.assertEqual(achar.call_count, 6)
        for antes, depois in (("camera", "mapa"), ("terminal", "terminal"), ("mapa", "camera")):
            achar = mock.Mock(return_value=self.ROSTO)
            self.assertIsNone(self.emenda(antes, depois, achar))
            achar.assert_not_called()

    def test_no_mapa_o_rosto_e_procurado_so_no_canto(self):
        formas = []
        achar = mock.Mock(side_effect=lambda q: formas.append(q.shape) or self.ROSTO)
        self.assertEqual(self.emenda("mapa", "mapa", achar), [])
        self.assertEqual(set(formas), {(144, 192)})
        formas.clear()
        self.emenda("camera", "camera", achar)
        self.assertEqual(set(formas), {(360, 640)})

    def test_mutante_rosto_que_pula_na_emenda_da_camera_reprova(self):
        rostos = [self.ROSTO] * 3 + [self.depois(dx=40.0)] * 3
        achar = mock.Mock(side_effect=rostos)
        achados = self.emenda("camera", "camera", achar)
        self.assertEqual(len(achados), 1)
        self.assertIn("muda de lugar", achados[0])

    def test_a_mediana_dos_quadros_ignora_um_quadro_ruim_e_aceita_quadro_sem_rosto(self):
        rostos = [self.ROSTO, self.depois(dx=90.0), self.ROSTO]
        with mock.patch.object(passada_imagem, "quadros_do_lado", side_effect=lambda v, ts: [np.zeros((360, 640), dtype=np.uint8)] * len(ts)):
            self.assertEqual(passada_imagem.rosto_do_lado("v.mp4", [1.0, 1.1, 1.2], "camera", mock.Mock(side_effect=rostos)), self.ROSTO)
            self.assertIsNone(passada_imagem.rosto_do_lado("v.mp4", [1.0], "camera", mock.Mock(return_value=None)))
        with mock.patch.object(passada_imagem, "quadros_do_lado", side_effect=lambda v, ts: [None] * len(ts)):
            self.assertIsNone(passada_imagem.rosto_do_lado("v.mp4", [1.0], "camera", mock.Mock(return_value=self.ROSTO)))


@exige_numpy
class NoRelatorio(unittest.TestCase):
    def conferir(self, achados_do_som, achados_da_imagem, experimental):
        emenda = {"de": 4, "para": 5, "t": 83.5, "cena": 2, "medidas": {"pausa": 0.5, "volume": (-15.0, -15.0), "sala": (-40.0, -40.0)}, "achados": achados_do_som}
        c = SimpleNamespace(parte=SimpleNamespace(trechos=[1]), rel=Relatorio(), video="v.mp4")
        with mock.patch.object(passada, "conferir_emendas_de_passada", return_value=[emenda]), mock.patch.object(passada_imagem, "detector"), \
                mock.patch.object(passada_imagem, "enquadramento_da_emenda", return_value=achados_da_imagem), mock.patch.object(passada_parte.regras, "experimental", return_value=experimental):
            passada_parte.conferir_passadas(c, {})
        return c.rel.itens[0]

    def test_emenda_boa_passa(self):
        item = self.conferir([], [], False)
        self.assertEqual(item["estado"], OK)
        self.assertIn("1 emendas entre passadas", item["texto"])

    def test_mutante_defeito_de_som_ou_de_imagem_reprova_e_diz_onde(self):
        item = self.conferir(["volume da fala muda 4.0 dB"], [], False)
        self.assertEqual((item["estado"], item["detalhes"]), (FALHA, ["do trecho 4 para o 5 (cena 2, 01:23.50): volume da fala muda 4.0 dB"]))
        item = self.conferir([], ["o rosto muda de lugar 0.30 largura de rosto, no máximo 0.20"], False)
        self.assertEqual(item["estado"], FALHA)
        self.assertIn("do trecho 4 para o 5", item["detalhes"][0])

    def test_trava_experimental_reprova_sem_derrubar(self):
        item = self.conferir(["volume da fala muda 4.0 dB"], [], True)
        self.assertEqual(item["estado"], EXPERIMENTAL)
        self.assertEqual(self.conferir([], [], True)["estado"], OK)

    def test_a_regra_do_bloco_trocado_esta_marcada_como_experimental_no_registro(self):
        from scripts.video import regras
        self.assertTrue(regras.experimental(passada_parte.TRAVA))
        self.assertFalse(regras.experimental("aceleracao-por-trecho"))

    def test_lista_sem_trechos_nao_mede(self):
        c = SimpleNamespace(parte=SimpleNamespace(trechos=[]), rel=Relatorio())
        passada_parte.conferir_passadas(c, {})
        self.assertEqual(c.rel.itens, [])
