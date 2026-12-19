import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar import selo as modulo
from scripts.video.montar.selo import com_selo, selo


def _P(raiz, video):
    pd = SimpleNamespace(quadro=SimpleNamespace(largura=1920, altura=1080, fps=30), codificacao=SimpleNamespace(sem_perda=["-qp", "0"], cor=["-x"]))
    return SimpleNamespace(pd=pd, raiz=raiz, fontes={0: SimpleNamespace(video=video)}, coberturas=[], motions=[])


class TestSelo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.video = Path(self.tmp.name) / "a.mp4"
        self.video.write_bytes(b"1234")
        self.P = _P(self.tmp.name, self.video)
        self.p = {"fonte": 0}

    def tearDown(self):
        self.tmp.cleanup()

    def test_o_mesmo_clipe_tem_o_mesmo_selo(self):
        self.assertEqual(selo(self.P, self.p), selo(self.P, self.p))

    def test_trocar_o_arquivo_de_origem_muda_o_selo(self):
        antes = selo(self.P, self.p)
        self.video.write_bytes(b"12345678")
        self.assertNotEqual(antes, selo(self.P, self.p))

    def test_mudar_o_estilo_do_quadro_muda_o_selo(self):
        antes = selo(self.P, self.p)
        self.P.pd.quadro.largura = 1280
        self.assertNotEqual(antes, selo(self.P, self.p))

    def test_mudar_o_codigo_do_renderizador_muda_o_selo(self):
        antes = selo(self.P, self.p)
        original = modulo.versao_do_codigo
        modulo.versao_do_codigo = lambda: "outro"
        try:
            self.assertNotEqual(antes, selo(self.P, self.p))
        finally:
            modulo.versao_do_codigo = original

    def test_o_selo_entra_no_nome_do_arquivo(self):
        arq = com_selo(self.P, self.p, Path("clipes/x.mp4"))
        self.assertEqual(arq.name, f"x-{selo(self.P, self.p)}.mp4")

    def test_threads_nao_entram_no_selo(self):
        antes = selo(self.P, self.p)
        self.P.pd.codificacao.fios = 9
        self.assertEqual(antes, selo(self.P, self.p))
