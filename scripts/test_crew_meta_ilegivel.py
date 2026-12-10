import contextlib
import io
import json
import os
import sys
import unittest.mock

from scripts.test_crew import CrewCase


class Saida(io.StringIO):
    def reconfigure(self, **kwargs):
        pass


class MetaIlegivel(CrewCase):
    def setUp(self):
        super().setUp()
        self.bom = self.add_worker(name="t-bom", pane="w4:p1")
        self.torta = os.path.join(self.state, "t-torta")
        os.makedirs(self.torta)
        with open(os.path.join(self.torta, "meta.json"), "w", encoding="utf-8") as f:
            f.write('{"name": "t-torta", "repo": "Test"')

    def rodar(self, *argv):
        saida, erro, codigo = Saida(), Saida(), 0
        with unittest.mock.patch.object(sys, "argv", ["crew.py", *argv]), contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            try:
                self.crew.main()
            except SystemExit as e:
                codigo = e.code
        return codigo, saida.getvalue(), erro.getvalue()

    def test_status_lista_o_bom_e_avisa_do_ilegivel(self):
        codigo, saida, erro = self.rodar("status")
        self.assertEqual(codigo, 0, saida)
        self.assertEqual([w["name"] for w in json.loads(saida)["workers"]], ["t-bom"])
        self.assertIn("meta.json ilegível em", erro)
        self.assertIn("t-torta", erro)

    def test_o_aviso_sai_uma_vez_por_processo(self):
        _, _, erro = self.rodar("status")
        self.assertEqual(erro.count("meta.json ilegível"), 1)

    def test_mesa_json_lista_o_bom(self):
        codigo, saida, _ = self.rodar("mesa", "--json")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("t-bom", saida)
        self.assertNotIn("no worker named", saida)

    def test_uma_volta_do_vigia_segue_com_o_bom(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.watch()
        self.assertIn("t-bom", [e["worker"] for e in self.events()])

    def test_read_do_cortado_diz_ilegivel_com_o_caminho(self):
        codigo, saida, _ = self.rodar("read", "t-torta")
        self.assertEqual(codigo, 1)
        erro = json.loads(saida)["error"]
        self.assertIn("ilegível", erro)
        self.assertIn(os.path.join(self.torta, "meta.json"), erro)
        self.assertNotIn("no worker named", erro)

    def test_read_de_quem_nao_existe_segue_dizendo_que_nao_existe(self):
        codigo, saida, _ = self.rodar("read", "t-ninguem")
        self.assertEqual(codigo, 1)
        self.assertIn("no worker named", json.loads(saida)["error"])


class DiscoCheio:
    def __init__(self, arquivo):
        self.arquivo = arquivo

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        self.arquivo.close()

    def write(self, texto):
        self.arquivo.write(texto[:len(texto) // 2])
        self.arquivo.flush()
        raise OSError(28, "No space left on device")


class WriteMetaAtomico(CrewCase):
    def test_falha_no_meio_deixa_o_anterior_intacto(self):
        meta = self.add_worker(name="t-bom")
        caminho = os.path.join(self.state, "t-bom", "meta.json")
        with open(caminho, encoding="utf-8") as f:
            antes = f.read()

        self.crew.open = lambda *a, **k: DiscoCheio(open(*a, **k))
        with self.assertRaises(OSError):
            self.crew.write_meta(dict(meta, closed=True))
        del self.crew.open
        with open(caminho, encoding="utf-8") as f:
            self.assertEqual(f.read(), antes)
        self.assertEqual(os.listdir(os.path.dirname(caminho)).count("meta.json"), 1)
        self.assertEqual([n for n in os.listdir(os.path.dirname(caminho)) if n.endswith(".tmp")], [])

    def test_gravacao_normal_troca_o_arquivo(self):
        meta = self.add_worker(name="t-bom")
        self.crew.write_meta(dict(meta, closed=True))
        self.assertTrue(self.crew.read_meta("t-bom")["closed"])
