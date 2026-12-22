import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import comando
from scripts.video.montar import o_que_muda as om
from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.exige_numpy import exige_numpy

ASS = "[Events]\nDialogue: 0,0:00:00.00,0:00:02.00,Fala,,0,0,0,,um\nDialogue: 0,0:00:03.00,0:00:05.00,Fala,,0,0,0,,dois"
FONTE = "2026-12-09_15-34-58-017327-0156"


class MotivoDoClipe(unittest.TestCase):
    def test_mesmo_nome_com_outro_selo_e_selo(self):
        self.assertEqual(om._motivo_do_clipe(f"{FONTE}-aaaaaaaaaa", {f"{FONTE}-aaaaaaaaaa-11111111.mp4"}), om.SELO)

    def test_mesma_posicao_com_outro_filtro_e_filtro_e_posicao_nova_e_tempo(self):
        cache = {f"{FONTE}-bbbbbbbbbb-11111111.mp4"}
        self.assertIn("filtro", om._motivo_do_clipe(f"{FONTE}-aaaaaaaaaa", cache))
        self.assertIn("tempo", om._motivo_do_clipe("2026-12-09_15-34-58-017999-0156-aaaaaaaaaa", cache))

    def test_clipe_de_mapa_sem_par_e_chave_do_mapa_e_com_o_mesmo_hash_so_selo(self):
        self.assertIn("mapa", om._motivo_do_clipe("mapa-0123456789abcdef", {"mapa-ffffffffffffffff-11111111.mp4"}))
        self.assertEqual(om._motivo_do_clipe("mapa-0123456789abcdef", {"mapa-0123456789abcdef-11111111.mp4"}), om.SELO)


class CamposDoBloco(unittest.TestCase):
    P = SimpleNamespace(pd=SimpleNamespace(quadro=SimpleNamespace(fps=30)))

    def test_legenda_diferente_dentro_do_bloco_e_detectada_e_igual_ou_sem_antiga_nao(self):
        mudou = lambda novo, velho: om._legenda_mudou(self.P, (0, 300), novo, velho)
        self.assertTrue(mudou(ASS.replace("dois", "DOIS"), ASS))
        self.assertFalse(mudou(ASS, ASS))
        self.assertFalse(mudou(ASS, None))

    def test_so_a_legenda_aparece_como_legenda(self):
        self.assertEqual(om._campos_do_bloco([], True), ["legenda"])

    def test_sem_motivo_e_sem_legenda_cai_no_resto_sem_dizer_legenda(self):
        campos = om._campos_do_bloco([], False)
        self.assertNotIn("legenda", campos)
        self.assertIn("tempo", campos[0])

    def test_clipe_refeito_do_bloco_entra_com_o_motivo(self):
        self.assertEqual(om._campos_do_bloco([om.SELO, om.SELO], False), [f"2 clipe(s): {om.SELO}"])


@exige_numpy
class Comando(unittest.TestCase):
    def _montar(self, comando_dado, **opcoes):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "p.json").write_text("{}")
            with mock.patch.object(comando, "_modulo") as modulo, mock.patch.object(comando, "exigir_material") as material:
                return comando.montar("p.json", comando_dado, [], {"raiz": d, **opcoes}), modulo, material

    def test_o_que_muda_so_chama_o_relatorio_e_nao_exige_material(self):
        codigo, modulo, material = self._montar(None, o_que_muda=True)
        self.assertEqual(codigo, 0)
        modulo.return_value.o_que_muda.assert_called_once()
        material.assert_not_called()

    def test_sem_comando_e_sem_a_opcao_e_com_os_dois_juntos_sao_recusados(self):
        for dado, opcoes in ((None, {}), ("video", {"o_que_muda": True})):
            with self.assertRaises(ErroDeMontagem):
                self._montar(dado, **opcoes)


@exige_numpy
class Relatorio(unittest.TestCase):
    def test_lista_o_que_seria_refeito_e_nao_grava_nada(self):
        with tempfile.TemporaryDirectory() as d:
            trab = Path(d)
            (trab / "clipes").mkdir()
            (trab / "final-blocos").mkdir()
            (trab / "clipes" / "mapa-0123456789abcdef-11111111.mp4").touch()
            P = SimpleNamespace(nome="p", trab=trab, clipes_dir=trab / "clipes", trechos=[{"cena": 1, "i": 0, "tela": "t"}], telas={"t": {}}, geo_arq=trab / "geo.json",
                                pd=SimpleNamespace(quadro=SimpleNamespace(fps=30)))
            seg = {"k": 0}
            antes = sorted(trab.rglob("*"))
            with mock.patch.multiple(om, plano=mock.Mock(return_value=([seg], 10)), _legendas_novas=mock.Mock(return_value=ASS), _blocos=mock.Mock(return_value=[[seg]]),
                                     _limites=mock.Mock(return_value=[(0, 300)]), _chave=mock.Mock(return_value="k1"), _clipe_de=mock.Mock(return_value=(Path("mapa-0123456789abcdef.mp4"), None, "compor")),
                                     com_selo=mock.Mock(return_value=Path("mapa-0123456789abcdef-22222222.mp4")), _etapa=mock.Mock(return_value="em dia"), e_de_mapa=mock.Mock(return_value=False)):
                saida = io.StringIO()
                with contextlib.redirect_stdout(saida), mock.patch.object(om, "camadas_dos_blocos") as camadas:
                    om.o_que_muda(P)
            self.assertEqual(sorted(trab.rglob("*")), antes)
            camadas.assert_called_once()
            self.assertIs(camadas.call_args.args[-1], False)
        texto = saida.getvalue()
        self.assertIn("clipes: 1 de 1 seriam refeitos", texto)
        self.assertIn(f"1 por {om.SELO}", texto)
        self.assertIn("bloco 1 (cena 1, 1 clipes): refeito por 1 clipe(s)", texto)
        self.assertIn("blocos: 1 de 1 seriam refeitos", texto)


@exige_numpy
class MesmosBlocosDoFinal(unittest.TestCase):
    def test_a_previsao_parte_os_blocos_com_a_mesma_funcao_do_final(self):
        from scripts.video.montar import final_blocos
        self.assertIs(om._blocos, final_blocos._blocos)


class SemGravar(unittest.TestCase):
    def test_pasta_sem_geo_json_nao_ganha_arquivo_e_o_relatorio_conta_os_trechos(self):
        from scripts.video.montar import geo as geo_modulo
        with tempfile.TemporaryDirectory() as d:
            trab = Path(d)
            P = SimpleNamespace(nome="p", trab=trab, clipes_dir=trab / "clipes", trechos=[{"cena": 1, "i": 0, "tela": "t"}], telas={"t": {"zoom": "dono"}}, geo_arq=trab / "geo.json",
                                pd=SimpleNamespace(quadro=SimpleNamespace(fps=30)))
            seg = {"k": 0}
            chave = mock.Mock(return_value="k")
            with mock.patch.object(geo_modulo, "_entrada", return_value={"dono": None}) as calculo, mock.patch.object(geo_modulo, "chave_do_trecho", chave), mock.patch.multiple(
                    om, chave_do_trecho=chave, plano=mock.Mock(return_value=([seg], 10)), _legendas_novas=mock.Mock(return_value=ASS), _blocos=mock.Mock(return_value=[[seg]]),
                    _limites=mock.Mock(return_value=[(0, 300)]), _chave=mock.Mock(return_value="k1"), _clipe_de=lambda P, p: (geo_modulo.geo_do(P, P.trechos[0]), (Path("mapa-0123456789abcdef.mp4"), None, "compor"))[1],
                    com_selo=mock.Mock(return_value=Path("mapa-0123456789abcdef-22222222.mp4")), _etapa=mock.Mock(return_value="em dia"), e_de_mapa=mock.Mock(return_value=True)):
                saida = io.StringIO()
                with contextlib.redirect_stdout(saida):
                    om.o_que_muda(P)
            self.assertEqual(sorted(trab.iterdir()), [])
            calculo.assert_not_called()
        self.assertIn("geo seria calculado: 1 trecho(s)", saida.getvalue())
        self.assertIn(f"1 por {om.GEO}", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
