import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import camada
from scripts.video.montar import final_blocos as fb
from scripts.video.montar.exige_numpy import exige_numpy

FALAS = ["Dialogue: 0,0:00:01.00,0:00:02.00,Fala,,0,0,0,,um"]


def _astra(pasta):
    (pasta / "entradas").mkdir()
    (pasta / "entradas" / "cena-02.json").write_text("[]")
    (pasta / "render.py").write_text("# render")
    return {"render": str(pasta / "render.py"), "python": "py"}


def _P(pasta, config):
    return SimpleNamespace(pd=SimpleNamespace(quadro=SimpleNamespace(fps=30)), trab=pasta / "trab", cenas={2: {"camada": config}, 3: {}})


class CamadaDoMapa(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.pasta = Path(self.dir.name)
        self.P = _P(self.pasta, _astra(self.pasta))
        self.chamadas = []

    def tearDown(self):
        self.dir.cleanup()

    def _roda(self, cmd, cwd, **kw):
        self.chamadas.append((cmd, cwd))
        (Path(cwd) / "cena-02.mp4").write_bytes(b"x")
        return SimpleNamespace(returncode=0, stdout='{"lib": 55.3}', stderr="")

    def _da_cena(self, cena=2, quadros=(90, 240), falas=FALAS):
        with mock.patch.object(camada, "rodar", side_effect=self._roda), mock.patch.object(camada, "quantos_quadros", return_value=quadros[1] - quadros[0]):
            return camada.da_cena(self.P, cena, quadros, falas)

    def test_cena_sem_camada_nao_chama_o_render(self):
        self.assertIsNone(self._da_cena(cena=3))
        self.assertEqual(self.chamadas, [])

    def test_chama_o_render_com_a_cena_o_ass_da_montagem_e_a_janela_em_segundos(self):
        arq = self._da_cena()
        cmd, cwd = self.chamadas[0]
        self.assertEqual(cmd, ["py", "render.py", "2", str(self.P.trab / "legendas.ass"), "3.000000", "8.000000"])
        self.assertTrue(arq.exists())
        self.assertEqual(arq.with_suffix(".entradas.json").read_text(), '{"lib": 55.3}')
        self.assertEqual(self.chamadas[1][0][:2], ["py", "-c"])
        self.assertEqual(self.chamadas[1][0][3:], ["2", str(self.P.trab / "legendas.ass"), "3.000000", "8.000000"])
        self.assertFalse(Path(cwd).exists())

    def test_a_mesma_janela_reaproveita_a_camada_e_cada_mudanca_da_camada_refaz(self):
        base = self._da_cena()
        self.assertEqual(self._da_cena(), base)
        self.assertEqual(len(self.chamadas), 2)
        (self.pasta / "entradas" / "cena-02.json").write_text('[{"peca": "x"}]')
        self.assertNotEqual(self._da_cena(), base)
        (self.pasta / "render.py").write_text("# outro render")
        self.assertNotEqual(self._da_cena(), base)
        antes = self._da_cena()
        (self.pasta / "timing.py").write_text("# o que o render importa")
        self.assertNotEqual(self._da_cena(), antes)
        self.assertNotEqual(self._da_cena(falas=FALAS[:1] + ["Dialogue: 0,0:00:01.50,0:00:02.00,Fala,,0,0,0,,dois"]), base)
        self.assertNotEqual(self._da_cena(quadros=(90, 270)), base)
        self.assertEqual(len(self.chamadas), 12)

    def test_render_que_nao_da_os_quadros_da_janela_para_a_montagem(self):
        from scripts.video.montar.base import ErroDeMontagem
        with mock.patch.object(camada, "rodar", side_effect=self._roda), mock.patch.object(camada, "quantos_quadros", return_value=149):
            with self.assertRaises(ErroDeMontagem):
                camada.da_cena(self.P, 2, (90, 240), FALAS)

    def test_a_pasta_do_render_e_ligada_sem_levar_os_mp4_antigos(self):
        (self.pasta / "cena-02.mp4").write_bytes(b"velho")
        self._da_cena()
        nomes = sorted(p.name for p in (self.pasta / "trab" / "camadas").iterdir())
        self.assertEqual([n.split(".", 1)[1] for n in nomes], ["entradas.json", "mp4"])

    def test_filtro_poe_o_clipe_sem_fundo_sobre_a_camada_deslocada_ao_inicio_do_bloco(self):
        f = camada.filtro("setpts=PTS", 30, 90)
        self.assertIn("[2:v]setpts=PTS,fps=30[masc];[clipe][masc]alphamerge[dono]", f)
        self.assertNotIn("colorkey", f)
        self.assertIn("[1:v]setpts=PTS+3.000000/TB[mapa]", f)
        self.assertIn("[mapa][dono]overlay", f)


@exige_numpy
class ClipeSemMapa(unittest.TestCase):
    G = {"dono": [1, 1, 3, 3], "zoom_ok": True, "dx": 0, "dy": 0, "nota": 1.0}

    def _P(self, cena):
        from scripts.video.montar import padrao
        return SimpleNamespace(pd=padrao.carregar(), trechos=[{"i": 0, "inicio": 1.0, "fim": 2.0}], cenas={4: cena}, cfg={}, fontes={"f": SimpleNamespace(video="v.mp4")},
                               rel=lambda x: Path(x))

    def test_com_camada_nao_mede_a_cena_para_revelar(self):
        from scripts.video.montar import compor
        P = self._P({"camada": {"render": "r"}})
        with mock.patch.object(compor, "revelacoes", side_effect=AssertionError("mediu")):
            self.assertEqual(compor._revelados(P, {"cena": 4}, self.G), [])

    def test_com_camada_o_clipe_e_so_fundo_e_dono_mesmo_com_revelacao_e_a_chave_nao_olha_o_mapa(self):
        import numpy as np
        from scripts.video.montar import compor
        p = {"k": 0, "cena": 4, "fonte": "f", "f0": 0, "n": 9, "zoom": 1.0, "t": 0.0}
        rev = {4: {"els": [{"caixa": [0, 0, 2, 2], "t": 0.0, "alfa": 1.0}]}}
        chaves, sem_rev = [], []
        for cena in ({"camada": {"render": "a/render.py"}}, {"camada": {"render": "outro/render.py", "cena": 7}}, {}):
            P = self._P(cena)
            with mock.patch.object(compor, "geo_do", return_value=self.G), mock.patch.object(compor, "revelacoes", return_value=rev), \
                    mock.patch.object(compor, "pintar_de", return_value=None), mock.patch.object(compor, "placa_limpa", return_value=np.full((4, 4, 3), 200, dtype=np.uint8)):
                base = compor.Base(P, p)
                chaves.append(compor.chave_do_mapa(P, p))
            with mock.patch.object(compor, "geo_do", return_value=self.G), mock.patch.object(compor, "revelacoes", return_value={}), mock.patch.object(compor, "pintar_de", return_value=None):
                sem_rev.append(compor.chave_do_mapa(P, p))
            self.assertEqual(base.quadro(5.0, 0.0).tolist() == np.full((4, 4, 3), 12).tolist(), bool(cena))
        self.assertEqual(chaves[0], chaves[1])
        self.assertNotEqual(chaves[0], chaves[2])
        self.assertNotEqual(sem_rev[0], sem_rev[2])
        self.assertEqual(sem_rev[0], sem_rev[1])


@exige_numpy
class MascaraDoDono(unittest.TestCase):
    def test_com_camada_o_dono_vai_inteiro_e_a_mascara_do_quadro_leva_o_alfa_dele_no_lugar(self):
        from PIL import Image
        from scripts.video.montar import compor
        P = SimpleNamespace(pd=SimpleNamespace(quadro=SimpleNamespace(largura=8, altura=6)))
        dono = mock.Mock(camada=mock.Mock(return_value=(Image.new("RGB", (2, 2), (9, 9, 9)), Image.new("L", (2, 2), 128), (3, 1))))
        sobre, mascara = compor._dono_e_mascara(P, dono, None, True)
        self.assertEqual(sobre[1].getpixel((0, 0)), 255)
        self.assertEqual((mascara[1 * 8 + 3], mascara[2 * 8 + 4], mascara[0], mascara[1 * 8 + 5]), (128, 128, 0, 0))
        self.assertEqual(compor._dono_e_mascara(P, None, None, True), (None, bytes(48)))
        self.assertEqual(compor._dono_e_mascara(P, dono, None, False)[1], None)

    def test_a_mascara_fica_ao_lado_do_clipe(self):
        from scripts.video.montar.compor import mascara_do_clipe
        self.assertEqual(mascara_do_clipe(Path("a/mapa-1-ab.mp4")), Path("a/mapa-1-ab.masc.mp4"))


@exige_numpy
class NoFinal(unittest.TestCase):
    def test_o_bloco_com_camada_tem_outra_chave_e_entra_com_a_camada_como_segunda_entrada(self):
        from scripts.video.montar.test_final_blocos import _com_cenas
        P = _com_cenas(1)
        bloco = [{"arq": Path("c.mp4"), "n": 60, "t": 2.0}]
        with mock.patch.object(fb, "saida", side_effect=lambda P, t: t), mock.patch.object(fb, "velocidade_em", return_value=1.0):
            sem, com, outra = (fb._chave(P, [dict(bloco[0], camada=c)], (60, 150), "[Events]") for c in (None, Path("a.mp4"), Path("b.mp4")))
        self.assertEqual(len({sem, com, outra}), 3)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fb, "rodar", side_effect=lambda cmd, **kw: (Path(cmd[-1]).write_bytes(b"x"), SimpleNamespace(returncode=0))[1]) as roda, \
                mock.patch.object(fb, "quantos_quadros", return_value=90):
            P.trab = Path(d)
            fb._codificar(P, [dict(bloco[0], camada=Path("a.mp4"))], (60, 150), Path(d) / "b.mp4")
            cmd = roda.call_args.args[0]
        self.assertEqual(cmd[cmd.index("-i", cmd.index("-i") + 1) + 1], "a.mp4")
        self.assertIn("overlay", cmd[cmd.index("-filter_complex") + 1])
        self.assertEqual(cmd.count("-i"), 3)
        self.assertTrue(cmd[cmd.index("-i", cmd.index("-i", cmd.index("-i") + 1) + 1) + 1].endswith("b.masc.txt"))


if __name__ == "__main__":
    unittest.main()
