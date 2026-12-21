import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import pre_voo
from scripts.video.montar.base import ErroDeMontagem

PROBLEMA = {"15 uma fonte": ["cena 8: motion por cima do mapa do Astra"], "16 aviso": [], "17 cru": []}


def parte(raiz):
    return SimpleNamespace(cfg={}, raiz=Path(raiz), trab=Path(raiz) / "trabalho" / "p")


class PreVoo(unittest.TestCase):
    def test_lista_com_defeito_recusa_e_diz_o_que_consertar(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pre_voo, "achados", return_value=PROBLEMA):
            with self.assertRaises(ErroDeMontagem) as e:
                pre_voo.pre_voo(parte(d))
        self.assertIn("cena 8: motion por cima do mapa do Astra", str(e.exception))
        self.assertIn("--sem-pre-voo", str(e.exception))

    def test_lista_limpa_passa(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pre_voo, "achados", return_value={"15": [], "16": []}):
            pre_voo.pre_voo(parte(d))

    def test_pular_exige_motivo_e_grava_no_log(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pre_voo, "achados", return_value=PROBLEMA):
            with self.assertRaises(ErroDeMontagem):
                pre_voo.pre_voo(parte(d), "  ")
            pre_voo.pre_voo(parte(d), "dono mandou renderizar assim")
            self.assertIn("dono mandou renderizar assim", (Path(d) / "trabalho" / "p" / "pre-voo.log").read_text(encoding="utf-8"))

    def test_coberturas_sem_imagem_nao_derrubam_a_checagem(self):
        cfg = {"cenas": {"2": {"nome": "c", "mapa": {"arquivo": "astra/x.png"}}}, "coberturas": [{"cena": 2, "de": "a", "tela": "mapa cheio"}], "motions": []}
        self.assertEqual(pre_voo.uma_fonte.achados_de_uma_fonte(cfg), [])

    def test_cobertura_sem_imagem_nao_cobre_o_trecho_cru(self):
        cfg = {"cenas": {"4": {"nome": "c", "mapa": {"arquivo": "astra/x.png"}}}, "telas": {}, "motions": [], "pintar": [],
               "trechos": [{"cena": 4, "inicio": 0.0, "fim": 5.0, "texto": "Remember this", "tela": "terminal"}]}
        sem = dict(cfg, coberturas=[{"cena": 4, "de": "Remember", "ate_trecho": 1, "de_caixa": [0, 0, 100, 100]}])
        com = dict(cfg, coberturas=[dict(sem["coberturas"][0], imagem="astra/x.png")])
        self.assertEqual(len(pre_voo.uma_fonte.achados_de_cobertura_do_mapa(sem, pre_voo.uma_fonte.trechos_da_lista(sem, "."))), 1)
        self.assertEqual(pre_voo.uma_fonte.achados_de_cobertura_do_mapa(com, pre_voo.uma_fonte.trechos_da_lista(com, ".")), [])


if __name__ == "__main__":
    unittest.main()
