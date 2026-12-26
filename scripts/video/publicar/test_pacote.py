import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.conferir import base, compressao
from scripts.video.publicar import pacote, uso
from scripts.video.publicar.api import ErroDeEnvio

DESCRICAO = "Intro\n\n00:00 Start\n00:12 Middle\n00:24 End\n"


def srt(*inicios):
    return "\n".join(f"{n}\n00:00:{i:02},000 --> 00:00:{i + 2:02},000\nHi\n" for n, i in enumerate(inicios, 1))


class Pacote(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.textos = {"v.mp4": "v", "d.txt": DESCRICAO, "l.srt": srt(0, 12, 24, 30)}
        self.sonda = {"format": {"duration": "36.0"}, "streams": [{"width": 1280, "height": 720}]}
        self.dados = {
            "video": "v.mp4", "titulo": "I fix it", "descricao": "d.txt", "miniatura": "m.png", "legenda": "l.srt",
            "canal": "UC", "privacidade": "unlisted", "para_criancas": False, "duracao_s": 36,
        }
        (self.pasta / "m.png").write_bytes(b"\x89PNG")

    def problemas(self, compressao_ruim=()):
        for nome, texto in self.textos.items():
            (self.pasta / nome).write_text(texto)
        (self.pasta / "p.json").write_text(json.dumps(self.dados))
        with mock.patch.object(base, "sondar", return_value=self.sonda), mock.patch.object(compressao, "problemas_da_imagem", return_value=list(compressao_ruim)):
            with mock.patch.object(compressao, "problemas_do_x264", return_value=[]), mock.patch.object(compressao, "problemas_do_som", return_value=[]):
                return " | ".join(pacote.problemas(pacote.ler(self.pasta / "p.json")))

    def test_pacote_certo_passa(self):
        self.assertEqual(self.problemas(), "")

    def test_checar_mostra_os_avisos_de_escrita_sem_reprovar(self):
        self.dados["titulo"] = "The test was written by the agent"
        self.assertEqual(self.problemas(), "")
        with mock.patch.object(pacote, "problemas", return_value=[]), mock.patch.object(uso, "dizer") as dizer:
            codigo = uso.main(["checar", str(self.pasta / "p.json")])
        self.assertEqual(codigo, 0)
        self.assertIn("  título, linha 1: [ativa] passiva com quem fez no fim: “was written by the agent”", dizer.call_args.args)

    def test_mutante_checar_le_a_descricao_e_a_que_falta_nao_derruba(self):
        self.textos["d.txt"] = "The test was written by the agent.\n\n" + DESCRICAO
        self.assertEqual(self.problemas(), "")
        for falta in (False, True):
            if falta:
                (self.pasta / "d.txt").unlink()
            with self.subTest(falta=falta), mock.patch.object(pacote, "problemas", return_value=[]), mock.patch.object(uso, "dizer") as dizer:
                self.assertEqual(uso.main(["checar", str(self.pasta / "p.json")]), 0)
                self.assertEqual(any("descrição, linha 1: [ativa]" in linha for linha in dizer.call_args.args), not falta)

    def test_mutante_privacidade_e_criancas(self):
        for campo, valores in (("privacidade", ("public", "private")), ("para_criancas", (True, None, 0))):
            for valor in valores:
                with self.subTest(valor=valor), mock.patch.dict(self.dados, {campo: valor}):
                    self.assertIn(campo, self.problemas())

    def test_mutante_textos(self):
        for campo, valor in (("titulo", "a" * 101), ("titulo", "a <b"), ("titulo", " a")):
            with self.subTest(valor=valor), mock.patch.dict(self.dados, {campo: valor}):
                self.assertNotEqual(self.problemas(), "")
        for extra in ("[VIDEO LINK]", "é" * 2500):
            with self.subTest(extra=extra[:12]), mock.patch.dict(self.textos, {"d.txt": DESCRICAO + extra}):
                self.assertNotEqual(self.problemas(), "")

    def test_mutante_capitulos(self):
        for texto in ("Intro", DESCRICAO.replace("00:00", "00:01"), DESCRICAO.replace("00:12", "00:18"), DESCRICAO.replace("00:24", "00:28"), DESCRICAO.replace("00:12", "00:05")):
            with self.subTest(texto=texto), mock.patch.dict(self.textos, {"d.txt": texto}):
                self.assertIn("capítulo", self.problemas())

    def test_mutante_legenda(self):
        for texto in ("", srt(0, 12, 24, 40), srt(0, 24, 12)):
            with self.subTest(texto=texto[:9]), mock.patch.dict(self.textos, {"l.srt": texto}):
                self.assertIn("legenda", self.problemas())

    def test_short_pede_capa_em_pe_e_dispensa_capitulos(self):
        self.textos["d.txt"] = "Intro"
        quadro = self.sonda["streams"][0]
        quadro.update(width=2160, height=3840)
        self.assertEqual(self.problemas(), "")
        quadro.update(width=720, height=1280)
        self.assertIn("miniatura 720x1280, pedido 9:16", self.problemas())

    def test_mutante_a_capa_segue_o_formato_do_video(self):
        capa, video = ({"streams": [{"width": 2160, "height": 3840}]}, {"streams": [{"width": 1280, "height": 720}]})
        for short, certa, errada in ((True, capa, video), (False, video, capa)):
            with self.subTest(short=short):
                self.assertEqual(pacote.problemas_da_miniatura(self.pasta / "m.png", mock.Mock(return_value=certa), short), [])
                self.assertIn("pedido", pacote.problemas_da_miniatura(self.pasta / "m.png", mock.Mock(return_value=errada), short)[0])

    def test_o_tamanho_do_video_em_pe(self):
        lim = compressao.LIMITES["compressao"]
        fluxo = {"codec_type": "video", "codec_name": lim["codec"], "profile": lim["perfil"], "r_frame_rate": str(lim["quadros"]), "width": 1080, "height": 1920}
        self.assertEqual(compressao.problemas_da_imagem({"streams": [fluxo]}, em_pe=True), [])
        self.assertEqual(compressao.problemas_da_imagem({"streams": [fluxo]}), ["1080x1920, pedido 1920x1080"])

    def test_mutante_arquivos(self):
        self.assertIn("ruim", self.problemas(["ruim"]))
        self.sonda["format"]["duration"] = "30"
        self.assertIn("esperado 36.0", self.problemas())
        self.sonda["streams"][0]["height"] = 1280
        self.assertIn("16:9", self.problemas())
        (self.pasta / "m.png").write_bytes(b"GIF8")
        self.assertIn("PNG ou JPEG", self.problemas())
        (self.pasta / "m.png").unlink()
        self.assertIn("não existe", self.problemas())

    def test_campo_faltando_ou_sobrando_nao_abre(self):
        for dados in ({**self.dados, "x": 1}, {k: v for k, v in self.dados.items() if k != "privacidade"}, {**self.dados, "titulo": ""}, {**self.dados, "duracao_s": "36"}):
            (self.pasta / "p.json").write_text(json.dumps(dados))
            with self.subTest(dados=dados), self.assertRaises(ErroDeEnvio):
                pacote.ler(self.pasta / "p.json")
