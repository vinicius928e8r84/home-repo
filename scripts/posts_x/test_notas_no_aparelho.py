import json
import shutil
import subprocess
import threading
import unittest
from pathlib import Path

from scripts.posts_x import app, fila, marcar, revisar
from scripts.posts_x.test_caminhos_e_checks import DoApp

AQUI = Path(__file__).parent


class ComAtos(app.Pedido):
    def do_GET(self):
        ato = self.server.atos.get(self.path)
        if not ato:
            return super().do_GET()
        ato()
        return self._json(200, {})


class ComTela:
    def outra_versao(self):
        guardado = revisar.ler(self.pasta)
        post = guardado["posts"][0]
        post["versoes"].append(post["versoes"][-1] | {"n": 2, "texto": "Rewritten line.", "mudou": "outra"})
        revisar.gravar(self.pasta, guardado)

    def rodar(self, roteiro):
        servidor = app.servidor(self.pasta, 0, AQUI / "telas", None)
        servidor.RequestHandlerClass = ComAtos
        servidor.caminhos, servidor.avisar = self.caminhos(), lambda *_: None
        servidor.atos = {"/teste/versao": self.outra_versao, "/teste/para": lambda: (self.pasta / "PARADO-api").write_text("x")}
        threading.Thread(target=servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        casa = f"http://127.0.0.1:{servidor.server_port}/app/"
        comando = ["node", str(AQUI / "tela_falsa.mjs"), casa, (AQUI / "telas").as_uri(), roteiro]
        saida = subprocess.run(comando, capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertEqual(self.enviados(), [])
        return {nome: resto for nome, *resto in map(json.loads, saida.stdout.splitlines())}


@unittest.skipUnless(shutil.which("node"), "precisa do node")
class NotasNoAparelho(ComTela, DoApp):
    def setUp(self):
        super().setUp()
        self.pedir("caminho", caminho="api", lembrar=True)

    def test_apagar_uma_nota_deixa_a_da_versao_anterior_e_tem_volta(self):
        disse = self.rodar("apagar")
        self.assertEqual(disse["antes"], [["primeira", "segunda"]])
        self.assertEqual(disse["apagou"], [["primeira"]])
        self.assertEqual(disse["desfez"], [["primeira", "segunda"]])

    def test_uma_aba_nao_apaga_as_notas_da_outra(self):
        disse = self.rodar("duasAbas")
        self.assertIn("da outra aba", disse["guardou"][0])
        self.assertIn("mais uma daqui", disse["guardou"][0])
        self.assertEqual(disse["mandou"], [["da outra aba"]])

    def test_nota_que_a_outra_aba_ja_mandou_nao_prende_a_tela(self):
        self.assertEqual(self.rodar("outraAbaMandou")["livre"], [False, False])

    def test_marcado_com_nota_diz_que_sai_sem_ela(self):
        disse = self.rodar("marcadoComNota")
        self.assertIn("só sai com outro toque seu", disse["fora"][0])
        self.assertEqual(marcar.agenda_de(fila.ler(self.pasta), "a")["estado"], "marcado")
        self.assertRegex(disse["voltou"][0], "^Vai sair .*, sem a sua nota. Mandar tira da agenda.$")
        self.assertIn("pela API · 1 nota não mandada", disse["lista"][0])

    def test_tela_final_nao_promete_o_que_nao_sai(self):
        disse = self.rodar("ultimaTela")
        self.assertRegex(disse["ligada"][0], "O próximo sai .*, pela API")
        self.assertNotIn("nota que você não mandou", disse["ligada"][0])
        self.assertIn("tem nota que você não mandou. Ver o post", disse["com nota"][0])
        self.assertNotIn("O próximo sai", disse["parada"][0])
        self.assertIn("mas assim não sai: o envio está desligado", disse["parada"][0])
        self.assertIn("pela API · assim não sai", disse["lista"][0])
