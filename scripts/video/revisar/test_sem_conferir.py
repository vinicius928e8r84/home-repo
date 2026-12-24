import json
import os
import tempfile
import unittest
from pathlib import Path

from scripts.video.revisar import sem_conferir

HORA = 3600


class SemConferir(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        self.video = self.raiz / "parte-1-v8.2.mp4"
        self.gravar(self.video, "v", 0)
        self.depois = self.raiz / "trabalho/parte-1-v8.2/depois"
        self.pedido = json.dumps({"video": str(self.video), "pasta": str(self.depois)})
        self.gravar(self.depois / "pedido.json", self.pedido, 0)

    def gravar(self, caminho, texto, hora):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(texto, encoding="utf-8")
        os.utime(caminho, (hora * HORA, hora * HORA))

    def achados(self, hora=5):
        return sem_conferir.atrasados(self.raiz, hora * HORA)

    def test_mutante_final_sem_resultado_depois_do_prazo(self):
        self.assertEqual(self.achados(), [(self.video, 5)])
        self.assertEqual(self.achados(3), [])

    def test_copia_da_pasta_de_trabalho_nao_repete_o_aviso(self):
        self.gravar(self.raiz / "trabalho/parte-1-v8.3/depois/pedido.json", self.pedido, 0)
        self.assertEqual(len(self.achados()), 1)

    def test_conferido_em_segundo_plano_ou_a_mao_nao_avisa(self):
        for onde in (self.depois / "conferir.json", self.depois.parent / "conferir-som.json"):
            self.gravar(onde, "{}", 1)
            self.assertEqual(self.achados(), [])
            onde.unlink()

    def test_resultado_velho_ou_so_das_experimentais_nao_conta(self):
        self.gravar(self.depois / "conferir.json", "{}", -1)
        self.gravar(self.depois.parent / "conferir-experimentais.json", "{}", 1)
        self.assertEqual(len(self.achados()), 1)

    def test_video_apagado_ou_pedido_estragado_nao_derruba(self):
        self.video.unlink()
        self.gravar(self.raiz / "trabalho/x/depois/pedido.json", "[]", 0)
        self.assertEqual(self.achados(), [])
