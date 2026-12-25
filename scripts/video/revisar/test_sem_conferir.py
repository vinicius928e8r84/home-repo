import argparse
import json
import os
import shlex
import tempfile
import unittest
from pathlib import Path

from scripts.video.conferir import uso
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
        self.pedido = json.dumps({"video": str(self.video), "pasta": str(self.depois), "parte": "/p/parte 1.json", "raiz": str(self.raiz), "repo": "/repo"})
        self.gravar(self.depois / "pedido.json", self.pedido, 0)

    def gravar(self, caminho, texto, hora):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(texto, encoding="utf-8")
        os.utime(caminho, (hora * HORA, hora * HORA))

    def achados(self, hora=5):
        return [(a["video"], a["horas"]) for a in sem_conferir.atrasados(self.raiz, hora * HORA)[0]]

    def test_mutante_final_sem_resultado_depois_do_prazo(self):
        self.assertEqual(self.achados(), [(self.video, 5)])
        self.assertEqual(self.achados(4), [(self.video, 4)])
        self.assertEqual(self.achados(3.99), [])

    def test_a_idade_conta_do_video_e_nao_do_pedido(self):
        self.gravar(self.video, "refeito", 10)
        self.assertEqual(self.achados(13), [])
        self.assertEqual(self.achados(15), [(self.video, 5)])

    def test_o_comando_do_aviso_grava_onde_o_vigia_procura(self):
        comando = sem_conferir.atrasados(self.raiz, 5 * HORA)[0][0]["comando"]
        self.assertTrue(comando.startswith("cd /repo && python3 scripts/crew.py pesado -- "))
        palavras = shlex.split(comando)
        self.assertEqual(palavras[palavras.index("--") + 1], os.path.expanduser("~/video-venv/bin/python"), "é o ambiente que tem todos os pacotes do conferir")
        analise = argparse.ArgumentParser()
        uso.adicionar(analise.add_subparsers())
        args = analise.parse_args(palavras[palavras.index("conferir"):])
        self.assertEqual((args.video, args.parte, args.raiz), (str(self.video), "/p/parte 1.json", str(self.raiz)))
        self.gravar(Path(args.saida), "{}", 1)
        self.assertEqual(self.achados(), [])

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

    def test_video_apagado_nao_e_erro(self):
        self.video.unlink()
        self.assertEqual(sem_conferir.atrasados(self.raiz, 5 * HORA), ([], []))

    def test_pedido_ruim_vira_erro_e_nao_cala_os_outros(self):
        ruim = self.raiz / "trabalho/a/depois/pedido.json"
        for texto in ("[]", "{", "[" * 100000, *(json.dumps(dict(json.loads(self.pedido), pasta=str(ruim.parent), video=v)) for v in ("a\0b", "a\udcff.mp4", None))):
            with self.subTest(texto[-60:]):
                self.gravar(ruim, texto, 0)
                achados, erros = sem_conferir.atrasados(self.raiz, 5 * HORA)
                self.assertEqual((len(achados), len(erros)), (1, 1))
                self.assertIn(str(ruim), erros[0])

    def test_pedido_que_nao_se_le_vira_erro(self):
        (self.raiz / "trabalho/a/depois/pedido.json").mkdir(parents=True)
        achados, erros = sem_conferir.atrasados(self.raiz, 5 * HORA)
        self.assertEqual((len(achados), len(erros)), (1, 1))
