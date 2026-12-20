import copy
import json
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace

from scripts.video.conferir import uma_fonte
from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import test_mapa_e_motion
    from scripts.video.conferir.base import FALHA, OK, Relatorio

ASTRA = {"arquivo": "/x/mapas-estilo-astra/astra-v3/mapas-v71.mp4"}
AVISO = [1816, 1040, 1916, 1076]


def motion(cena=2, **muda):
    return {"nome": "rótulos", "cena": cena, "de": {"trecho": 3}, "ate": {"trecho": 4}, "elementos": [{"tipo": "texto", "texto": "oi"}], **muda}


def parte(motions=(), coberturas=(), pintar=None, mapa=ASTRA):
    return {"cenas": {"1": {"nome": "Abertura", "mapa": {"arquivo": "mapas/v5/cena-1.mp4"}}, "2": {"nome": "Mapa", "mapa": mapa}},
            "motions": list(motions), "coberturas": list(coberturas), "pintar": {"gravacao": pintar or [[0, 0, 130, 46]]}}


def cobertura(cena=2):
    return {"cena": cena, "de": "You describe", "imagem": "mapas/v5/cena-2.png"}


class UmaFontePorCena(unittest.TestCase):
    def test_cena_com_camada_do_astra_conta_como_astra_sem_precisar_de_mapa(self):
        self.assertTrue(uma_fonte.cena_do_astra({"camada": {"render": "p2/render.py"}}))
        self.assertFalse(uma_fonte.cena_do_astra({"camada": {}}))
        self.assertFalse(uma_fonte.cena_do_astra({"mapa": {"arquivo": "mapas/v5/cena-1.mp4"}}))
        self.assertEqual(list(uma_fonte.cenas_do_astra({"cenas": {"2": {"camada": {"render": "r"}}, "3": {}}})), [2])

    def test_motion_que_desenha_numa_cena_do_astra_reprova_e_diz_cena_e_nome(self):
        achados = uma_fonte.achados_de_uma_fonte(parte([motion()]))
        self.assertEqual(len(achados), 1)
        self.assertIn("cena 2 (Mapa)", achados[0])
        self.assertIn("“rótulos” desenha texto", achados[0])
        self.assertIn("de 3 a 4", achados[0])

    def test_mutante_motion_so_de_video_ou_em_cena_sem_astra_passa(self):
        video = motion(elementos=[{"tipo": "video", "arquivo": "logo.mov"}])
        self.assertEqual(uma_fonte.achados_de_uma_fonte(parte([video])), [])
        self.assertEqual(uma_fonte.achados_de_uma_fonte(parte([motion(cena=1)])), [])
        self.assertEqual(uma_fonte.achados_de_uma_fonte(parte([motion()], mapa={"arquivo": "mapas/v5/cena-2.mp4"})), [])

    def test_motion_de_video_com_imagem_do_mapa_antigo_reprova(self):
        achados = uma_fonte.achados_de_uma_fonte(parte([motion(elementos=[], imagem={"arquivo": "mapas/v5/cena-2.png"})]))
        self.assertIn("imagem do mapa antigo", achados[0])

    def test_mutante_cobertura_do_tldraw_na_cena_do_astra_reprova_e_na_outra_passa(self):
        self.assertEqual(len(uma_fonte.achados_de_uma_fonte(parte(coberturas=[cobertura()]))), 1)
        self.assertEqual(uma_fonte.achados_de_uma_fonte(parte(coberturas=[cobertura(1)])), [])

    def test_a_v71_limpa_nao_da_falso_alarme(self):
        limpa = parte([motion(elementos=[{"tipo": "video"}])], pintar=[AVISO])
        self.assertEqual(uma_fonte.achados_de_uma_fonte(limpa) + uma_fonte.achados_do_aviso(limpa, AVISO), [])


class AvisoDoTldraw(unittest.TestCase):
    def test_astra_sem_caixa_sobre_o_aviso_reprova_e_lista_as_cenas(self):
        achados = uma_fonte.achados_do_aviso(parte(), AVISO)
        self.assertEqual(len(achados), 1)
        self.assertIn("as cenas 2 são do Astra", achados[0])

    def test_mutante_caixa_que_cobre_o_aviso_passa_e_a_que_deixa_um_pixel_de_fora_reprova(self):
        self.assertEqual(uma_fonte.achados_do_aviso(parte(pintar=[[1800, 1030, 1920, 1080]]), AVISO), [])
        self.assertEqual(len(uma_fonte.achados_do_aviso(parte(pintar=[[1817, 1030, 1920, 1080]]), AVISO)), 1)
        self.assertEqual(len(uma_fonte.achados_do_aviso(parte(pintar=[[1800, 1030, 1915, 1080]]), AVISO)), 1)
        self.assertEqual(len(uma_fonte.achados_do_aviso(parte(pintar=[[1800, 1030, 1920, 1075]]), AVISO)), 1)
        self.assertEqual(len(uma_fonte.achados_do_aviso(parte(pintar=[[1800, 1041, 1920, 1080]]), AVISO)), 1)

    def test_sem_cena_do_astra_o_aviso_pode_ficar(self):
        self.assertEqual(uma_fonte.achados_do_aviso(parte(mapa={"arquivo": "mapas/v5/cena-2.mp4"}), AVISO), [])

    def test_a_caixa_do_aviso_vem_do_estilo_do_mapa(self):
        self.assertEqual(uma_fonte.aviso_do_tldraw(), AVISO)


@exige_numpy
class Conferir(unittest.TestCase):
    def rodar(self, cfg):
        c = SimpleNamespace(rel=Relatorio(), parte=SimpleNamespace(cfg=copy.deepcopy(cfg)))
        uma_fonte.conferir_uma_fonte(c)
        return [i["estado"] for i in c.rel.itens]

    def test_trava_de_verdade_nas_duas_checagens(self):
        self.assertEqual(self.rodar(parte([motion()])), [FALHA, FALHA])
        self.assertEqual(self.rodar(parte(pintar=[AVISO])), [OK, OK])

    def test_v71_limpa_passa_em_14_15_e_16(self):
        limpa = parte([motion(elementos=[{"tipo": "video"}])], pintar=[AVISO])
        sem_movimento = test_mapa_e_motion.cena(revelacao=0, motions=(), astra=uma_fonte.cena_do_astra(limpa["cenas"]["2"]))
        self.assertEqual(test_mapa_e_motion.avaliar({2: sem_movimento})[0], [])
        self.assertEqual(self.rodar(limpa), [OK, OK])

    def test_a_linha_de_comando_sai_com_1_na_v71_suja_e_0_na_limpa(self):
        pasta = Path(__import__("tempfile").mkdtemp())
        sujo, limpo = pasta / "suja.json", pasta / "limpa.json"
        sujo.write_text(json.dumps(parte([motion()])), encoding="utf-8")
        limpo.write_text(json.dumps(parte(pintar=[AVISO])), encoding="utf-8")
        with unittest.mock.patch("builtins.print"):
            self.assertEqual((uma_fonte.main(sujo), uma_fonte.main(limpo)), (1, 0))


if __name__ == "__main__":
    unittest.main()
