import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar import selo as modulo
from scripts.video.montar.selo import PASTA, com_selo, renderizadores, selo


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

    def test_motion_sem_arquivo_proprio_sela_as_imagens_que_le(self):
        png = Path(self.tmp.name) / "m.png"
        png.write_bytes(b"1")
        self.P.motions = [{"imagem": None, "els": [{"d": {"tipo": "texto"}}, {"d": {"tipo": "imagem", "arquivo": "m.png"}}]}, {"imagem": {"arquivo": "m.png"}, "els": []}]
        p = {"fonte": 0, "mot": [0, 1]}
        antes = selo(self.P, p)
        png.write_bytes(b"22")
        self.assertNotEqual(antes, selo(self.P, p))
        self.assertEqual(len(modulo._arquivos_do_clipe(self.P, p)), 3)

    def test_threads_nao_entram_no_selo(self):
        antes = selo(self.P, self.p)
        self.P.pd.codificacao.fios = 9
        self.assertEqual(antes, selo(self.P, self.p))


class TestRenderizadores(unittest.TestCase):
    def test_o_fecho_inclui_o_que_os_renderizadores_importam(self):
        conjunto = renderizadores()
        for nome in ("filtro", "cursor", "motion_plano", "plano", "velocidade", "compor", "desenho", "motion"):
            self.assertIn(nome, conjunto)

    def test_modulos_que_nao_desenham_clipe_ficam_fora(self):
        self.assertNotIn("legenda", renderizadores())

    def test_um_byte_em_cursor_muda_o_selo(self):
        P = _P("/tmp", Path("/nao/existe.mp4"))
        arq = PASTA / "cursor.py"
        original = arq.read_bytes()
        antes = (modulo.versao_do_codigo.cache_clear(), selo(P, {"fonte": 0}))[1]
        try:
            arq.write_bytes(original + b"\n")
            modulo.versao_do_codigo.cache_clear()
            self.assertNotEqual(antes, selo(P, {"fonte": 0}))
        finally:
            arq.write_bytes(original)
            modulo.versao_do_codigo.cache_clear()
