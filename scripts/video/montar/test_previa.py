import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import final_blocos as fb
from scripts.video.montar import previa
from scripts.video.montar.test_final_blocos import _com_cenas
from scripts.video.revisar import entrega


class Aplicar(unittest.TestCase):
    def test_troca_saida_e_codificacao(self):
        P = _com_cenas("a")
        P.saida, P.trab, P.clipes_dir = Path("/x/parte-1-v2.mp4"), Path("/t"), Path("/t/clipes")
        previa.aplicar(P)
        self.assertEqual(P.saida, Path("/x/parte-1-v2-rascunho.mp4"))
        self.assertIn("veryfast", P.pd.codificacao.final_video)
        self.assertEqual(previa.com_sufixo(P.saida), P.saida)

    def test_escala_e_chave_do_bloco_mudam_so_no_rascunho(self):
        P, Q = _com_cenas("a"), _com_cenas("a")
        Q.rascunho = True
        self.assertEqual(fb._escala(P), "")
        self.assertEqual(fb._escala(Q), ",scale=1280:720")
        bloco = [{"arq": Path("a.mp4"), "n": 0, "t": 0.0, "k": 0}]
        with mock.patch.object(fb, "velocidade_em", return_value=1.0):
            self.assertNotEqual(fb._chave(P, bloco, (0, 30), "x"), fb._chave(Q, bloco, (0, 30), "x"))


class Isolamento(unittest.TestCase):
    def test_rascunho_e_final_nao_dividem_pasta_de_blocos(self):
        P, Q = _com_cenas("a"), _com_cenas("a")
        P.trab = Q.trab = Path("/t")
        Q.rascunho = True
        self.assertNotEqual(previa.pasta_dos_blocos(P), previa.pasta_dos_blocos(Q))
        self.assertEqual(previa.pasta_dos_blocos(P), Path("/t/final-blocos"))

    def test_amostra_do_rascunho_sai_em_720p(self):
        from scripts.video.montar import final
        P = _com_cenas("a")
        P.rascunho = True
        P.pd.quadro.fps = 30
        with mock.patch.object(final, "tempo_da", return_value="setpts=PTS"):
            filtro, _, _ = final._filtro_e_som(P, [{"t": 0.0}], 1.0, (0.0, 1.0))
        self.assertIn("scale=1280:720", filtro)


class Recusa(unittest.TestCase):
    def test_entregar_recusa_pelo_nome_e_pelo_x264(self):
        with tempfile.TemporaryDirectory() as tmp:
            nome = Path(tmp) / "parte-1-v2-rascunho.mp4"
            renomeado = Path(tmp) / "parte-1-v3.mp4"
            nome.write_bytes(b"x")
            renomeado.write_bytes(b"x")
            for video, linha in ((nome, None), (renomeado, "ref=1 crf=20.0 subme=2")):
                with mock.patch("scripts.video.conferir.compressao.linha_do_x264", return_value=linha), redirect_stderr(io.StringIO()) as erro:
                    self.assertEqual(entrega.main([str(video), "--raiz", tmp]), 1)
                self.assertIn("rascunho", erro.getvalue())

    def test_final_com_crf14_nao_e_rascunho(self):
        with tempfile.TemporaryDirectory() as tmp:
            final = Path(tmp) / "parte-1-v3.mp4"
            final.write_bytes(b"x")
            with mock.patch("scripts.video.conferir.compressao.linha_do_x264", return_value="ref=5 crf=14.0 subme=8"):
                self.assertFalse(previa.e_rascunho(final))

    def test_x264_de_outro_crf_nao_e_rascunho(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "parte-1-v3.mp4"
            video.write_bytes(b"x")
            with mock.patch("scripts.video.conferir.compressao.linha_do_x264", return_value="subme=8 crf=30.0"):
                self.assertFalse(previa.e_rascunho(video))
            with mock.patch("scripts.video.conferir.compressao.linha_do_x264", return_value="subme=2 crf=20.0"):
                self.assertTrue(previa.e_rascunho(video))

    def test_conferir_fora_da_conferencia_curta_diz_pendente_e_nao_aprova(self):
        from scripts.video.conferir import uso
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "parte-1-v2-rascunho.mp4"
            video.write_bytes(b"x")
            saidas = []
            args = SimpleNamespace(congelar=False, video=str(video), parte=None, prosodia=None, legendas=None, aprovado=None, soltas=None, so="estilo")
            self.assertEqual(uso.comando(args, lambda t, *_: saidas.append(t)), 2)
            self.assertIn("compressão do final pendente", saidas[0])


if __name__ == "__main__":
    unittest.main()
