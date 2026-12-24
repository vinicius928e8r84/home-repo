import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock


@unittest.skipUnless(importlib.util.find_spec("cv2") and importlib.util.find_spec("numpy"), "sem cv2 ou numpy")
class Ler(unittest.TestCase):
    def setUp(self):
        import numpy as np
        from scripts.video.tela import ler

        self.np, self.ler, self.vistas = np, ler, []

    def tela(self, *marcas):
        q = self.np.zeros((self.ler.ALTURA, self.ler.LARGURA, 3), self.np.uint8)
        for x, y, tom in marcas:
            q[y:y + 20, x:x + 100] = tom
        return q

    def leitor(self, recorte, ja_lida):
        self.vistas.append(recorte.shape[:2])
        achados = []
        for tom in (100, 200):
            ys, xs = self.np.where(recorte[..., 0] == tom)
            if len(ys):
                caixa = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
                if not ja_lida(caixa):
                    achados.append((f"texto {tom}", caixa))
        return achados

    def test_tela_parada_e_lida_uma_vez(self):
        linhas = self.ler.ler([self.tela((300, 300, 100))] * 5, self.leitor)
        self.assertEqual(len(self.vistas), 1)
        self.assertEqual([(a["de"], a["ate"], a["caixa"]) for a in linhas], [(0.0, 5.0, [300, 300, 400, 320])])

    def test_texto_novo_le_so_a_regiao_que_mudou_e_mantem_o_antigo(self):
        a, b = self.tela((300, 300, 100)), self.tela((300, 300, 100), (1500, 900, 200))
        linhas = self.ler.ler([a, b, b, a], self.leitor)
        self.assertLess(self.vistas[1][0] * self.vistas[1][1], self.ler.LARGURA * self.ler.ALTURA / 4)
        self.assertEqual([(x["texto"], x["de"], x["ate"]) for x in linhas], [("texto 100", 0.0, 4.0), ("texto 200", 0.0, 3.0)])
        self.assertEqual(linhas[1]["caixa"], [1500, 900, 1600, 920])

    def test_texto_parado_ao_lado_do_que_mexe_nao_e_lido_de_novo(self):
        cenas = [self.tela((300, 300, 100), (300 + 100 * (i % 2), 340, 200)) for i in range(4)]
        linhas = self.ler.ler(cenas, self.leitor)
        self.assertEqual([(a["de"], a["ate"]) for a in linhas if a["texto"] == "texto 100"], [(0.0, 4.0)])

    def test_leitura_vira_json(self):
        a, b = self.tela((300, 300, 100)), self.tela((300, 300, 100), (1500, 900, 200))
        self.assertTrue(json.dumps(self.ler.ler([a, b], self.leitor)))

    def test_recorte_igual_e_reconhecido_uma_vez_e_diferente_nao_se_confunde(self):
        pedidos = []

        class Motor:
            def text_det(self, imagem):
                return [np.array([[0, 0], [80, 0], [80, 20], [0, 20]])], 0

            def get_crop_img_list(self, imagem, pontos):
                return [imagem[0:20, 0:80].copy() for _ in pontos]

            def text_rec(self, recortes):
                pedidos.extend(recortes)
                return [(f"n{len(pedidos)}", 1.0)], 0

        np = self.np
        leitor = self.ler.Leitor(Motor())
        um, outro = np.zeros((20, 80, 3), np.uint8), np.zeros((20, 80, 3), np.uint8)
        um[5:15, 10:60:10] = 255
        outro[5:15, 10:60:6] = 255
        lidos = [leitor(q, lambda c: False)[0][0] for q in (um, outro, um)]
        self.assertEqual((lidos, len(pedidos)), (["n1", "n2", "n1"], 2))

    def test_mudanca_fraca_na_tela_tambem_e_lida(self):
        self.ler.ler([self.tela(), self.tela((300, 300, 100)), self.tela((300, 300, 130))], self.leitor)
        self.assertEqual(len(self.vistas), 3)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "sem ffmpeg")
    def test_mutante_gravacao_cortada_ou_curta_demais_nao_vale_como_lida(self):
        with tempfile.TemporaryDirectory() as pasta:
            inteiro, cortado, curto = (Path(pasta) / n for n in ("inteiro.mkv", "cortado.mkv", "curto.mkv"))
            furado = Path(pasta) / "furado.mkv"
            for arq, dura in ((inteiro, "8.5"), (curto, "0.4")):
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=s=320x180:r=10:d={dura}", "-g", "10", str(arq)], check=True)
            dados = inteiro.read_bytes()
            cortado.write_bytes(dados[:len(dados) // 2])
            furado.write_bytes(dados[:len(dados) * 2 // 5] + bytes(len(dados) // 5) + dados[len(dados) * 3 // 5:])
            self.assertGreaterEqual(len(list(self.ler.quadros(str(inteiro)))), 8)
            for ruim in (cortado, curto, furado):
                with self.assertRaisesRegex(SystemExit, "cortada"):
                    list(self.ler.quadros(str(ruim)))
            with mock.patch.object(os, "getppid", side_effect=[1, 2]), self.assertRaisesRegex(SystemExit, "parou"):
                list(self.ler.quadros(str(inteiro)))

    def test_mutante_leitura_que_termina_em_erro_nao_vale_nem_com_todos_os_quadros(self):
        abrir, tamanho = subprocess.Popen, self.ler.LARGURA * self.ler.ALTURA * 3
        for saida, vale in ((0, True), (1, False)):
            falso = lambda *_, saida=saida, **extra: abrir(["sh", "-c", f"head -c {tamanho} /dev/zero; exit {saida}"], **extra)
            with mock.patch.object(self.ler, "duracao", return_value=1.0), mock.patch.object(self.ler.subprocess, "Popen", falso):
                if vale:
                    self.assertEqual(len(list(self.ler.quadros("v.mkv"))), 1)
                else:
                    with self.assertRaisesRegex(SystemExit, "estragada"):
                        list(self.ler.quadros("v.mkv"))
