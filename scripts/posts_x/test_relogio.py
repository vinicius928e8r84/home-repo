import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.posts_x import fila, relogio


class SistemaFalso:
    def __init__(self, unidades):
        self.unidades, self.antigo = unidades, "/antigo"
        self.chamadas, self.pega, self.ocupado, self.filho = [], True, 0, 0
        self.ligado = "active"

    def onde(self, servico):
        ajuste = self.unidades / f"{servico}.d" / relogio.AJUSTE
        novo = self.pega and ajuste.exists()
        return ajuste.read_text().split("WorkingDirectory=")[1].splitlines()[0] if novo else self.antigo

    def __call__(self, comando, **_):
        saida, codigo = "", 0
        if comando[0] == "systemctl":
            acao = comando[2]
            self.chamadas.append(" ".join(comando[2:4]))
            if acao == "show":
                saida = self.onde(comando[3])
            elif acao == "cat":
                app = f"ExecStart=/python -m scripts.posts_x.app --telas {self.antigo}/scripts/posts_x/telas\n"
                saida = app if comando[3] == relogio.APP else "ExecStart=/python -m scripts.posts_x publicar"
            elif comando[2:] == ["is-active", relogio.RELOGIO]:
                saida = self.ligado
            elif acao == "is-active":
                self.ocupado -= 1
                saida = "activating" if self.ocupado >= 0 else "inactive"
        elif "rev-parse" in comando:
            saida = "abc123"
        elif "merge-base" in comando:
            codigo = self.filho
        return SimpleNamespace(stdout=saida, stderr="", returncode=codigo)


class Relogio(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        raiz = Path(temporaria.name).resolve()
        self.pasta, self.unidades = raiz / "posts", raiz / "unidades"
        codigo = raiz / "novo"
        for pasta in (self.pasta, self.unidades, codigo / "scripts/posts_x"):
            pasta.mkdir(parents=True)
        (codigo / "scripts/posts_x/redes.py").touch()
        self.troca = relogio.Troca(codigo, True, self.pasta, self.unidades)
        self.sistema = self.troca.rodar = SistemaFalso(self.unidades)
        self.esperas = []
        self.troca.dormir = self.esperas.append

    def onde(self):
        return {self.sistema.onde(servico) for servico in (relogio.SERVICO, relogio.APP)}

    def test_troca_espera_o_envio_e_volta(self):
        self.sistema.ocupado = 2
        self.troca.trocar()
        self.assertEqual((self.onde(), len(self.esperas)), ({str(self.troca.codigo)}, 2))
        self.assertEqual(self.sistema.chamadas[-1], f"start {relogio.RELOGIO}")
        self.assertLess(self.sistema.chamadas.index(f"stop {relogio.RELOGIO}"), self.sistema.chamadas.index("daemon-reload"))
        self.troca.voltar()
        self.assertEqual(self.onde(), {"/antigo"})
        self.assertFalse((self.pasta / "PARAR").exists())
        self.assertEqual(self.sistema.chamadas.count(f"start {relogio.RELOGIO}"), 2)

    def test_o_app_passa_a_usar_as_telas_do_codigo_novo(self):
        self.troca.trocar()
        do_app, do_envio = (self.troca.ajuste(s).read_text() for s in (relogio.APP, relogio.SERVICO))
        novo = f"ExecStart=\nExecStart=/python -m scripts.posts_x.app --telas {self.troca.codigo}/scripts/posts_x/telas\n"
        self.assertTrue(do_app.endswith(novo))
        self.assertNotIn("ExecStart", do_envio)

    def test_relogio_que_estava_parado_continua_parado(self):
        self.sistema.ligado = "inactive"
        self.troca.trocar()
        self.troca.voltar()
        self.sistema.pega = False
        with self.assertRaises(relogio.NaoDeu):
            self.troca.trocar()
        self.assertNotIn(f"start {relogio.RELOGIO}", self.sistema.chamadas)

    def test_nao_pegou_desfaz_sozinho_e_religa_o_relogio(self):
        self.sistema.pega = False
        with self.assertRaisesRegex(relogio.NaoDeu, "não pegou"):
            self.troca.trocar()
        self.assertEqual(list(self.unidades.rglob("*.conf")), [])
        self.assertEqual(self.sistema.chamadas[-1], f"start {relogio.RELOGIO}")

    def test_nao_troca_com_rede_ligada_nem_perdendo_codigo(self):
        (self.pasta / "LIGADO-tiktok").touch()
        self.sistema.filho = 1
        with self.assertRaisesRegex(relogio.NaoDeu, "não contém.*desligue antes: tiktok"):
            self.troca.trocar()
        self.assertNotIn(f"stop {relogio.RELOGIO}", self.sistema.chamadas)

    def test_voltar_com_item_de_outra_rede_para_tudo(self):
        self.troca.trocar()
        fila.gravar({"posts": [{"id": "a", "rede": "tiktok", "estado": "rascunho"}], "registro": [], "gasto": {}}, self.pasta)
        self.assertIn("PAREI TUDO", self.troca.voltar())
        self.assertTrue((self.pasta / "PARAR").exists())

    def test_o_codigo_desta_pasta_separa_as_redes(self):
        raiz = Path(__file__).resolve().parents[2]
        self.assertEqual(subprocess.run([sys.executable, "-c", relogio.SEPARA], cwd=raiz, check=False).returncode, 0)
