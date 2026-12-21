import tempfile
from contextlib import contextmanager
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar import selo as modulo
from scripts.video.montar.selo import PASTA, com_selo, renderizadores, selo


def _P(raiz, video):
    pd = SimpleNamespace(quadro=SimpleNamespace(largura=1920, altura=1080, fps=30), codificacao=SimpleNamespace(sem_perda=["-qp", "0"], cor=["-x"]))
    return SimpleNamespace(pd=pd, raiz=raiz, fontes={0: SimpleNamespace(video=video)}, coberturas=[], motions=[])


CMD = ["ffmpeg", "-threads", "2", "-i", "a.mp4", "-filter_complex", "[0:v]null[v]"]


@contextmanager
def _alterado(nome, extra=b"\n_MUDOU = 1\n"):
    arq = PASTA / f"{nome}.py"
    original = arq.read_bytes()
    modulo.versao_do_codigo.cache_clear()
    try:
        arq.write_bytes(original + extra)
        yield
    finally:
        arq.write_bytes(original)
        modulo.versao_do_codigo.cache_clear()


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
        antes = selo(self.P, self.p, CMD, "motion_video")
        original = modulo.versao_do_codigo
        modulo.versao_do_codigo = lambda *a: "outro"
        try:
            self.assertNotEqual(antes, selo(self.P, self.p, CMD, "motion_video"))
        finally:
            modulo.versao_do_codigo = original

    def test_o_selo_entra_no_nome_do_arquivo(self):
        arq = com_selo(self.P, self.p, (Path("clipes/x.mp4"), None, None))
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
        antes = (modulo.versao_do_codigo.cache_clear(), selo(P, {"fonte": 0}, None, "compor"))[1]
        try:
            arq.write_bytes(original + b"\n_MUDOU = 1\n")
            modulo.versao_do_codigo.cache_clear()
            self.assertNotEqual(antes, selo(P, {"fonte": 0}, None, "compor"))
        finally:
            arq.write_bytes(original)
            modulo.versao_do_codigo.cache_clear()


class TestSeloPeloComando(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.video = Path(self.tmp.name) / "a.mp4"
        self.video.write_bytes(b"1234")
        self.P, self.p = _P(self.tmp.name, self.video), {"fonte": 0}

    def tearDown(self):
        self.tmp.cleanup()

    def test_mexer_em_plano_sem_mudar_o_comando_nao_muda_a_chave(self):
        antes = [selo(self.P, self.p, CMD), selo(self.P, self.p, CMD, "motion_video"), selo(self.P, self.p, CMD, "compor")]
        with _alterado("plano"), _alterado("velocidade"), _alterado("corte_pausa"):
            depois = [selo(self.P, self.p, CMD), selo(self.P, self.p, CMD, "motion_video"), selo(self.P, self.p, CMD, "compor")]
        self.assertEqual(antes, depois)

    def test_mudar_um_filtro_do_comando_muda_a_chave(self):
        outro = CMD[:-1] + ["[0:v]scale=1280:720[v]"]
        self.assertNotEqual(selo(self.P, self.p, CMD), selo(self.P, self.p, outro))

    def test_threads_do_comando_nao_entram_na_chave(self):
        self.assertEqual(selo(self.P, self.p, CMD), selo(self.P, self.p, [CMD[0], "-threads", "9"] + CMD[3:]))

    def test_a_versao_do_ffmpeg_entra_na_chave(self):
        antes = selo(self.P, self.p, CMD)
        original = modulo.versao_do_ffmpeg
        modulo.versao_do_ffmpeg = lambda: "ffmpeg 99"
        try:
            self.assertNotEqual(antes, selo(self.P, self.p, CMD))
        finally:
            modulo.versao_do_ffmpeg = original

    def test_mudar_o_codigo_de_desenho_muda_so_o_clipe_que_desenha(self):
        puro, motion = selo(self.P, self.p, CMD), selo(self.P, self.p, CMD, "motion_video")
        with _alterado("desenho"):
            self.assertEqual(puro, selo(self.P, self.p, CMD))
            self.assertNotEqual(motion, selo(self.P, self.p, CMD, "motion_video"))

    def test_clipe_sem_motion_nao_muda_com_o_codigo_do_motion(self):
        puro = selo(self.P, self.p, CMD)
        with _alterado("motion"):
            self.assertEqual(puro, selo(self.P, self.p, CMD))

    def test_o_desenho_exclui_o_que_ja_esta_no_comando(self):
        for raiz in ("motion_video", "cobertura", "compor"):
            for nome in ("plano", "corte_pausa", "velocidade"):
                self.assertNotIn(nome, renderizadores(raiz, modulo.JA_NO_COMANDO))


class TestQuantos(unittest.TestCase):
    def test_quantos_diz_n_de_m_sem_renderizar(self):
        from unittest import mock

        from scripts.video.montar import video
        with mock.patch.object(video, "_fila", return_value=([1, 2, 3], [("p", "a", None)])), mock.patch.object(video, "dizer") as dizer, mock.patch.object(video, "rodar") as rodar:
            video.quantos(None)
        dizer.assert_called_once_with("1 de 3 clipes a refazer", flush=True)
        rodar.assert_not_called()

    def test_quantos_so_vale_com_video(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.comando import montar
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "p.json").write_text("{}")
            with self.assertRaises(ErroDeMontagem):
                montar("p.json", "final", [], {"raiz": d, "quantos": True})

    def test_quantos_na_linha_de_comando_nao_grava_nada(self):
        from unittest import mock

        from scripts.video.montar import comando
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "p.json").write_text("{}")
            with mock.patch.object(comando, "_modulo") as modulo_de, mock.patch.object(comando, "exigir_material"):
                self.assertEqual(comando.montar("p.json", "video", [], {"raiz": d, "quantos": True}), 0)
        modulo_de.return_value.quantos.assert_called_once()
        modulo_de.return_value.video.assert_not_called()
        modulo_de.return_value.final.assert_not_called()
