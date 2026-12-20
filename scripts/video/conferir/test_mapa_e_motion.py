import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import mapa_e_motion
    from scripts.video.conferir.base import Relatorio
    from scripts.video.montar.base import ErroDeMontagem

TETO = 0.4
TAXA = 6


def cena(**muda):
    d = {"total": 40.0, "mapa": 40.0, "revelacao": 5, "motions": ("etiquetas",), "no_video": None, "cheio": 0.1, **muda}
    motions = d.pop("motions")
    no_video = d.pop("no_video")
    return {**d, "no_plano": list(motions), "no_video": list(motions if no_video is None else no_video)}


def com_abertura_e_fecho(cenas):
    vazia = cena(revelacao=0, motions=())
    return {0: vazia, **cenas, 99: vazia}


def avaliar(cenas, removidas=()):
    return mapa_e_motion.avaliar(com_abertura_e_fecho(cenas), TETO, set(removidas))


def celulas(n=120):
    return np.zeros((n, 9, 16), np.float32)


def peca(x=240, y=120, t=5.0, centro=False):
    return {"t": t, "dur": 0.3, "x": x, "y": y, "centro": centro, "d": {"tipo": "barra", "largura": 240, "altura": 120}}


def parte_com(*motions):
    return SimpleNamespace(raiz=".", pd=SimpleNamespace(ritmo=SimpleNamespace(velocidade=1.0), quadro=SimpleNamespace(largura=1920, altura=1080, fps=30), regras=SimpleNamespace(motion_cheio=TETO)),
                           motions=list(motions), cenas={}, telas={"mapa": {}, "camera": {}}, coberturas=[])


@exige_numpy
class Cenas(unittest.TestCase):
    def test_cena_com_revelacao_e_motion_passa(self):
        achados, conferidas, _ = avaliar({2: cena(), 3: cena()})
        self.assertEqual((achados, conferidas), ([], 2))

    def test_mutante_cena_do_astra_ja_tem_movimento_e_passa_sem_motion_nem_revelacao(self):
        achados, conferidas, _ = avaliar({2: cena(revelacao=0, motions=(), astra=True)})
        self.assertEqual((achados, conferidas), ([], 1))
        self.assertEqual(len(avaliar({2: cena(revelacao=0, motions=())})[0]), 1)
        self.assertEqual(len(avaliar({2: cena(cheio=0.42, astra=True)})[0]), 1)

    def test_mutante_cena_sem_motion_reprova_e_diz_a_cena(self):
        achados, _, _ = avaliar({2: cena(), 3: cena(motions=())})
        self.assertEqual(len(achados), 1)
        self.assertIn("cena 3", achados[0])
        self.assertIn("só revelação: nenhum motion", achados[0])

    def test_mutante_cena_sem_revelacao_reprova(self):
        achados, _, _ = avaliar({2: cena(revelacao=0)})
        self.assertIn("só motion", achados[0])

    def test_cena_sem_nenhum_dos_dois_reprova_com_uma_so_frase(self):
        achados, _, _ = avaliar({10: cena(revelacao=0, motions=())})
        self.assertIn("nem revelação do mapa original nem motion", achados[0])

    def test_motion_na_lista_de_cortes_que_nao_aparece_no_video_reprova(self):
        achados, _, _ = avaliar({2: cena(no_video=())})
        self.assertIn("estão na lista de cortes e não aparecem no vídeo", achados[0])

    def test_um_motion_no_video_basta_mesmo_com_outro_que_nao_aparece(self):
        self.assertEqual(avaliar({2: cena(motions=("a", "b"), no_video=("a",))})[1], 1)

    def test_cena_nas_remocoes_do_dono_passa(self):
        achados, conferidas, tiradas = avaliar({2: cena(motions=())}, removidas=["mapa-e-motion/cena-2"])
        self.assertEqual((achados, conferidas, tiradas), ([], 0, 1))
        self.assertEqual(len(avaliar({2: cena(motions=())}, removidas=["mapa-e-motion/cena-3"])[0]), 1)

    def test_mutante_motion_em_tela_cheia_um_pouco_alem_do_teto_reprova_e_um_pouco_abaixo_passa(self):
        achados, _, _ = avaliar({4: cena(cheio=0.42)})
        self.assertIn("cena 4", achados[0])
        self.assertIn("42%", achados[0])
        self.assertIn("40%", achados[0])
        self.assertEqual(avaliar({4: cena(cheio=0.38)})[0], [])
        self.assertEqual(avaliar({4: cena(cheio=0.4)})[0], [])

    def test_cena_de_abertura_e_de_fecho_sem_nada_ficam_fora(self):
        vazia = cena(revelacao=0, motions=())
        self.assertEqual(mapa_e_motion.avaliar({1: vazia, 2: cena(), 3: vazia}, TETO, set()), ([], 1, 0))

    def test_mutante_so_a_abertura_ou_so_o_fecho_fora_deixa_a_outra_reprovar(self):
        self.assertFalse(mapa_e_motion.regras.experimental("mapa-e-motion"), "mapa-e-motion é dura desde que abertura e fecho ficam fora (#217)")
        vazia = cena(revelacao=0, motions=())
        for cenas in ({1: vazia, 2: cena(), 3: cena(), 4: vazia}, {1: vazia, 2: cena(), 3: vazia}):
            self.assertEqual(mapa_e_motion.avaliar(cenas, TETO, set())[0], [])
        achados = mapa_e_motion.avaliar({1: vazia, 2: vazia, 3: cena(), 4: vazia}, TETO, set())[0]
        self.assertEqual(len(achados), 1)
        self.assertIn("cena 2", achados[0])
        achados = mapa_e_motion.avaliar({1: vazia, 2: cena(), 3: vazia, 4: vazia}, TETO, set())[0]
        self.assertIn("cena 3", achados[0])

    def test_mutante_pular_toda_cena_deixa_a_do_meio_sem_motion_passar(self):
        achados = mapa_e_motion.avaliar({1: cena(), 2: cena(motions=()), 3: cena(), 4: cena(revelacao=0), 5: cena()}, TETO, set())[0]
        self.assertEqual([a[:6] for a in achados], ["cena 2", "cena 4"])

    def test_uma_cena_so_e_abertura_e_fecho_ao_mesmo_tempo(self):
        self.assertEqual(mapa_e_motion.avaliar({1: cena(revelacao=0, motions=())}, TETO, set()), ([], 0, 0))

    def test_cena_que_nao_e_de_mapa_fica_de_fora(self):
        self.assertEqual(avaliar({1: cena(total=26.5, mapa=9.3, revelacao=0, motions=())}), ([], 0, 0))
        self.assertEqual(len(avaliar({1: cena(total=26.5, mapa=17.2, revelacao=0, motions=())})[0]), 1)


@exige_numpy
class NoVideo(unittest.TestCase):
    def im(self, mexe=()):
        c = celulas()
        for quadro, linha, coluna in mexe:
            c[quadro, linha, coluna] = 0.5
        return {"taxa": TAXA, "celulas": c}

    def aparece(self, im, **peca_):
        m = {"painel": None, "a": 0.0, "b": 9.0, "els": [peca(**peca_)]}
        return mapa_e_motion.aparece_no_video(parte_com(m), im, m)

    def test_area_da_peca_muda_na_entrada_passa(self):
        self.assertTrue(self.aparece(self.im([(30, 1, 2)])))
        self.assertTrue(self.aparece(self.im([(31, 1, 3)])))

    def test_peca_declarada_e_nao_desenhada_reprova(self):
        self.assertFalse(self.aparece(self.im()))

    def test_mudanca_em_outra_parte_da_tela_nao_conta(self):
        self.assertFalse(self.aparece(self.im([(30, 7, 14)])))
        self.assertFalse(self.aparece(self.im([(30, 1, 14)])))
        self.assertFalse(self.aparece(self.im([(30, 7, 2)])))

    def test_mudanca_fora_do_tempo_da_peca_nao_conta(self):
        self.assertFalse(self.aparece(self.im([(60, 1, 2)])))
        self.assertFalse(self.aparece(self.im([(20, 1, 2)])))

    def test_painel_conta_o_quadro_inteiro(self):
        m = {"painel": "cheio", "a": 5.0, "b": 9.0, "fundido": 0.2, "els": []}
        self.assertTrue(mapa_e_motion.aparece_no_video(parte_com(m), self.im([(31, 8, 15)]), m))

    def test_velocidade_por_trecho_move_a_hora_da_peca_no_video(self):
        m = {"painel": None, "a": 0.0, "b": 9.0, "els": [peca()]}
        P = parte_com(m)
        P.trechos = [{"velocidade": 1.0}, {"velocidade": 0.5}]
        P._fatias_de_velocidade = ([0.0, 4.0], [1.0, 0.5], [0.0, 4.0])
        self.assertTrue(mapa_e_motion.aparece_no_video(P, self.im([(36, 1, 2)]), m))
        self.assertFalse(mapa_e_motion.aparece_no_video(P, self.im([(30, 1, 2)]), m))

    def test_velocidade_por_trecho_move_a_hora_do_painel_no_video(self):
        m = {"painel": "cheio", "a": 5.0, "b": 9.0, "fundido": 0.2, "els": []}
        P = parte_com(m)
        P.trechos = [{"velocidade": 1.0}, {"velocidade": 0.5}]
        P._fatias_de_velocidade = ([0.0, 4.0], [1.0, 0.5], [0.0, 4.0])
        self.assertTrue(mapa_e_motion.aparece_no_video(P, self.im([(37, 8, 15)]), m))
        self.assertFalse(mapa_e_motion.aparece_no_video(P, self.im([(31, 8, 15)]), m))

    def test_peca_centrada_usa_o_centro(self):
        self.assertTrue(self.aparece(self.im([(30, 1, 2)]), x=360, y=180, centro=True))
        self.assertFalse(self.aparece(self.im([(30, 1, 2)]), x=960, y=540, centro=True))


@exige_numpy
class DoPlano(unittest.TestCase):
    def seg(self, cena, tela, tempo, mot=()):
        return {"cena": cena, "tela": tela, "v0": tempo[0], "v1": tempo[1], "n": round((tempo[1] - tempo[0]) * 30), "mot": list(mot), "k": 0}

    def cenas(self, segs, motions, revelacao, no_video=True):
        P = parte_com(*motions)
        with mock.patch.object(mapa_e_motion, "pecas_no_video", return_value=segs), mock.patch.object(mapa_e_motion, "revelacoes", return_value=revelacao), \
                mock.patch.object(mapa_e_motion, "aparece_no_video", return_value=no_video):
            return mapa_e_motion.cenas_do_plano(P, {})

    def test_conta_tempo_de_mapa_revelacao_motion_e_tela_cheia(self):
        motions = [{"nome": "painel", "painel": "cheio", "els": []}, {"nome": "etiquetas", "painel": None, "els": []}]
        segs = [self.seg(2, "mapa", (0, 10), [1]), self.seg(2, "mapa", (10, 20), [0]), self.seg(3, "camera", (20, 30))]
        cenas = self.cenas(segs, motions, {2: {"els": [{"t": 1}, {"t": 2}]}})
        self.assertEqual((cenas[2]["total"], cenas[2]["mapa"], cenas[2]["revelacao"]), (20.0, 20.0, 2))
        self.assertEqual((cenas[2]["no_plano"], cenas[2]["no_video"]), (["painel", "etiquetas"], ["painel", "etiquetas"]))
        self.assertAlmostEqual(cenas[2]["cheio"], 0.5)
        self.assertEqual((cenas[3]["mapa"], cenas[3]["revelacao"], cenas[3]["no_plano"]), (0.0, 0, []))

    def test_revelacao_da_cobertura_conta(self):
        P = parte_com()
        P.coberturas = [{"els": [1, 2, 3]}]
        with mock.patch.object(mapa_e_motion, "pecas_no_video", return_value=[{**self.seg(2, "mapa", (0, 10)), "cob": 0}]), mock.patch.object(mapa_e_motion, "revelacoes", return_value={}):
            self.assertEqual(mapa_e_motion.cenas_do_plano(P, {})[2]["revelacao"], 3)

    def test_cena_do_astra_vem_do_arquivo_do_mapa_na_lista_de_cortes(self):
        P = parte_com()
        P.cenas = {2: {"mapa": {"arquivo": "/x/astra-v3/mapas.mp4"}}, 3: {"mapa": {"arquivo": "mapas/v5/c3.mp4"}}}
        segs = [self.seg(2, "mapa", (0, 10)), self.seg(3, "mapa", (10, 20))]
        with mock.patch.object(mapa_e_motion, "pecas_no_video", return_value=segs), mock.patch.object(mapa_e_motion, "revelacoes", return_value={}):
            cenas = mapa_e_motion.cenas_do_plano(P, {})
        self.assertEqual((cenas[2]["astra"], cenas[3]["astra"]), (True, False))

    def test_motion_que_nao_aparece_fica_so_no_plano(self):
        cenas = self.cenas([self.seg(2, "mapa", (0, 10), [0])], [{"nome": "etiquetas", "painel": None, "els": []}], {}, no_video=False)
        self.assertEqual((cenas[2]["no_plano"], cenas[2]["no_video"]), (["etiquetas"], []))


@exige_numpy
class Conferir(unittest.TestCase):
    def conferir(self, parte, cenas=None, erro=None, aprovado=None):
        c = SimpleNamespace(rel=Relatorio(), parte=parte, op=SimpleNamespace(aprovado=aprovado))
        with mock.patch.object(mapa_e_motion, "cenas_do_plano", return_value=cenas, side_effect=erro):
            mapa_e_motion.conferir_mapa_e_motion(c, {})
        return c.rel.itens[0]

    def test_sem_lista_de_cortes_fica_como_nao_medida(self):
        self.assertEqual(self.conferir(None)["estado"], "sem medida")

    def test_lista_que_nao_fecha_fica_como_nao_medida(self):
        self.assertEqual(self.conferir(parte_com(), erro=ErroDeMontagem("x"))["estado"], "sem medida")

    def test_relatorio_diz_que_abertura_e_fecho_ficam_fora(self):
        self.assertIn("cena de abertura/fecho: fora (cenas 0 e 99)", self.conferir(parte_com(), com_abertura_e_fecho({2: cena()}))["texto"])

    def test_relatorio_reprova_e_passa(self):
        self.assertEqual(self.conferir(parte_com(), com_abertura_e_fecho({2: cena()}))["estado"], "ok")
        item = self.conferir(parte_com(), com_abertura_e_fecho({2: cena(), 3: cena(motions=())}))
        self.assertEqual(item["estado"], "falha")
        self.assertIn("cena 3", item["detalhes"][0])
        self.assertEqual(self.conferir(parte_com(), com_abertura_e_fecho({2: cena(cheio=0.42)}))["estado"], "falha")
        with mock.patch.object(mapa_e_motion.regras, "experimental", return_value=False):
            self.assertEqual(self.conferir(parte_com(), com_abertura_e_fecho({3: cena(motions=())}))["estado"], "falha")

    def test_remocao_do_dono_vem_do_aprovado(self):
        with mock.patch.object(mapa_e_motion.aprovado, "ler", return_value=SimpleNamespace(removidos=lambda: {"mapa-e-motion/cena-3"})):
            item = self.conferir(parte_com(), com_abertura_e_fecho({3: cena(motions=())}), aprovado="aprovado.json")
        self.assertEqual(item["estado"], "ok")
        self.assertIn("1 tirada(s)", item["texto"])

    def test_aprovado_que_nao_le_nao_remove_nada(self):
        with mock.patch.object(mapa_e_motion.aprovado, "ler", side_effect=ValueError("x")):
            item = self.conferir(parte_com(), com_abertura_e_fecho({3: cena(motions=())}), aprovado="aprovado.json")
        self.assertEqual(item["estado"], "falha")


if __name__ == "__main__":
    unittest.main()
