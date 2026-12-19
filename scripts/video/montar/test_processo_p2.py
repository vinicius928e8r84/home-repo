import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy


class NovaVersao(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.arq = Path(self.tmp.name) / "parte-2-v3.json"
        self.arq.write_text(json.dumps({"titulo": "p2", "saida": "x/parte-2-v3.mp4", "ajustes": [{"trecho": 1}]}), encoding="utf-8")

    def _rodar(self, versao):
        from scripts.video.montar.nova_versao import nova_versao
        with contextlib.redirect_stdout(io.StringIO()):
            return nova_versao(self.arq, versao)

    def test_mutante_copia_com_saida_propria_e_nao_sobrescreve(self):
        from scripts.video.montar.base import ErroDeMontagem
        self.assertEqual(self._rodar("v4"), 0)
        novo = json.loads((self.arq.with_name("parte-2-v4.json")).read_text(encoding="utf-8"))
        self.assertEqual((novo["saida"], novo["versao"], novo["ajustes"]), ("x/parte-2-v4.mp4", {"nome": "v4", "de": "parte-2-v3"}, [{"trecho": 1}]))
        with self.assertRaisesRegex(ErroDeMontagem, "ja existe"):
            self._rodar("v4")
        self.assertEqual(json.loads(self.arq.read_text(encoding="utf-8"))["saida"], "x/parte-2-v3.mp4")

    def test_nome_de_versao_invalido_e_recusado(self):
        from scripts.video.montar.base import ErroDeMontagem
        for ruim in (None, "4", "v0", "../v4", "v4;"):
            with self.assertRaises(ErroDeMontagem):
                self._rodar(ruim)


class Andamento(unittest.TestCase):
    def test_mutante_estimativa_e_a_regra_de_tres(self):
        from scripts.video.montar import andamento
        self.assertEqual(andamento.estimativa(1, 4, 10.0), 30.0)
        self.assertIsNone(andamento.estimativa(0, 4, 10.0))
        self.assertEqual(andamento.duracao_curta(125), "2min05s")
        self.assertEqual(andamento.duracao_curta(3900), "1h05")
        self.assertIn("2 de 4 (50%)", andamento.linha("clipes", 2, 4, 60.0))
        self.assertIn("faltam cerca de 1min00s", andamento.linha("clipes", 2, 4, 60.0))

    def test_cada_clipe_grava_a_linha_no_arquivo(self):
        from scripts.video.montar.andamento import Andamento as A
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stdout(io.StringIO()):
            a = A(SimpleNamespace(trab=Path(pasta)), "clipes", 2, relogio=iter([0.0, 5.0, 10.0]).__next__)
            a.um()
            self.assertIn("1 de 2", (Path(pasta) / "andamento.txt").read_text(encoding="utf-8"))


class Vigia(unittest.TestCase):
    def test_mutante_morte_por_falta_de_memoria_diz_o_que_aconteceu(self):
        from scripts.video.conferir import vigia
        saida = io.StringIO()
        codigo = vigia.vigiar(["conferir", "v.mp4", "--so", "fala"], correr=lambda *a, **k: SimpleNamespace(returncode=-9), erro=saida)
        self.assertEqual(codigo, 137)
        self.assertIn("falta de memória", saida.getvalue())
        self.assertIn("fala (5 GB)", saida.getvalue())
        self.assertNotIn("estilo", saida.getvalue())

    def test_saida_normal_passa_o_codigo_adiante(self):
        from scripts.video.conferir import vigia
        saida = io.StringIO()
        self.assertEqual(vigia.vigiar(["conferir", "v.mp4"], correr=lambda *a, **k: SimpleNamespace(returncode=1), erro=saida), 1)
        self.assertNotIn("falta de memória", saida.getvalue())


@exige_numpy
class RostoDoRoteiroEDaEdicao(unittest.TestCase):
    def _trecho(self, **mais):
        from scripts.video.montar.parte import Parte
        from scripts.video.montar import padrao
        P = Parte.__new__(Parte)
        P.pd, P.cfg, P.telas = padrao.carregar(), {}, {"camera": {"zoom": "quadro"}}
        P.fonte = lambda video: SimpleNamespace(nome="a")
        return P._trecho(0, {"arquivo": "a.mp4", "cena": 1, "inicio": 1.0, "fim": 2.0, "tela": "camera", **mais}, None)

    def test_mutante_reacao_e_aproximar_marcam_quem_pediu(self):
        self.assertEqual((self._trecho()["rosto"], self._trecho(reacao=True)["rosto"], self._trecho(aproximar=True)["rosto"]), (None, "roteiro", "edicao"))

    def test_os_dois_juntos_sao_recusados(self):
        from scripts.video.montar.base import ErroDeMontagem
        with self.assertRaisesRegex(ErroDeMontagem, "so tem um dono"):
            self._trecho(reacao=True, aproximar=True)

    def test_o_trecho_de_rosto_vai_para_o_zoom_de_rosto(self):
        from scripts.video.montar import plano, padrao
        P = SimpleNamespace(pd=padrao.carregar(), telas={"camera": {"zoom": "quadro"}, "c2": {"zoom": "quadro", "rosto": 1.4}})
        segs = [{"n": 30, "tela": "camera", "k": 0, "j": 0, "fim": "."}, {"n": 30, "tela": "camera", "k": 1, "j": 0, "fim": ".", "rosto": "roteiro"}, {"n": 30, "tela": "c2", "k": 2, "j": 0, "fim": ".", "rosto": "edicao"}]
        plano._zoom_e_tempo(P, segs)
        self.assertEqual([s["zoom"] for s in segs][1:], [1.3, 1.4])
        self.assertLess(segs[0]["zoom"], 1.25)


if __name__ == "__main__":
    unittest.main()
