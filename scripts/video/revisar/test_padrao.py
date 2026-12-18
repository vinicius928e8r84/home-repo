import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from scripts.video import cli
from scripts.video.revisar import entrada, entrega, feedback, notas, padrao, uso
from scripts.video.revisar.test_pagina import SONDA, preparar

HOJE = date(2026, 12, 18)
PACOTE = {"video": "parte-1-v5.mp4", "old": "parte-1-v4.mp4", "fps": 30, "notes": [
    {"n": 1, "time": 67.2, "end": 69.0, "frame": 2016, "kind": "fix", "text": "stumble at the start", "box": {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4}, "words": {"start": 67.2, "end": 69.0, "text": "the tree completely wrong"}, "video": "parte-1-v5.mp4"},
    {"n": 2, "time": None, "end": None, "frame": None, "kind": "taste", "text": "the purple flags", "box": None, "words": None, "video": "parte-1-v5.mp4"},
    {"n": 3, "time": 18.0, "end": None, "frame": 540, "kind": "praise", "text": "nice cut", "box": None, "words": None, "video": "parte-1-v4.mp4"}]}
TEXTO = "x\n\n```json\n" + json.dumps(PACOTE) + "\n```\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.raiz = Path(self.pasta.name)
        (self.raiz / "dados" / "retro-respostas").mkdir(parents=True)
        (self.raiz / "estado").mkdir()
        ambiente = mock.patch.dict(os.environ, {"VIDEO_DADOS": str(self.raiz / "dados"), "LAVISH_AXI_STATE_DIR": str(self.raiz / "estado")})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def enviar_pelo_lavish(self, texto=TEXTO, nome="parte-1-v4"):
        sessao = {"file": f"/x/.lavish/revisar-{nome}/index.html", "prompts": [{"prompt": texto, "tag": feedback.ETIQUETA}]}
        (self.raiz / "estado" / "state.json").write_text(json.dumps({"sessions": {"a": sessao}}), encoding="utf-8")


class VersaoAnterior(Base):
    def test_acha_a_versao_anterior_e_as_notas_dela(self):
        video, antes = preparar(self.raiz)
        (self.raiz / "parte-1-v3.mp4").write_bytes(b"x")
        notas = self.raiz / "dados" / "retro-respostas" / "feedback-dono-parte-1-v4-1712.md"
        notas.write_text("1. 0:01 x\n", encoding="utf-8")
        self.assertEqual(padrao.anterior(video), antes)
        self.assertEqual(padrao.notas_anteriores(video), notas)
        self.assertEqual(padrao.comando(video).split(), ["python", "-m", "scripts.video", "revisar", str(video), "--antes", str(antes), "--notas", str(notas)])

    def test_sem_versao_anterior_o_comando_e_so_o_video(self):
        video = self.raiz / "parte-1-v1.mp4"
        video.write_bytes(b"x")
        self.assertIsNone(padrao.anterior(video))
        self.assertNotIn("--antes", padrao.comando(video))

    def test_aviso_diz_quando_faltam_as_notas_da_anterior(self):
        video, _ = preparar(self.raiz)
        self.assertIn("não achei as notas", padrao.aviso(video))

    def test_o_montar_mostra_o_comando_ao_fim_do_final_e_nao_da_amostra(self):
        try:
            from scripts.video.montar import final
        except ModuleNotFoundError:
            self.skipTest("o montar precisa de numpy (venv de vídeo)")
        video, antes = preparar(self.raiz)
        P = mock.MagicMock()
        P.trab = self.raiz
        P.saida = video
        (self.raiz / "legendas.ass").write_text("x", encoding="utf-8")
        (self.raiz / "som.wav").write_text("x", encoding="utf-8")
        alvos = ("plano", "_clipes_da_saida", "_filtro_e_som", "chaves_das_pecas", "conferir", "rodar", "final_video")
        with contextlib.ExitStack() as pilha:
            for nome in alvos:
                pilha.enter_context(mock.patch.object(final, nome, return_value=mock.MagicMock(returncode=0)))
            final.plano.return_value = ([], 1.0)
            final._clipes_da_saida.return_value = [{"arq": Path("c.mp4"), "t": 0}]
            final._filtro_e_som.return_value = ("f", ["-i", "s"], 1.0)
            final.chaves_das_pecas.return_value = []
            final.final_video.return_value = []
            P.pd.codificacao.final_audio = []
            with mock.patch.object(Path, "replace"):
                completo, amostra = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(completo):
                    final.final(P)
                with contextlib.redirect_stdout(amostra):
                    final.final(P, 0.0, 2.0)
        self.assertIn(f"--antes {antes}", completo.getvalue())
        self.assertNotIn("revisar", amostra.getvalue())


class Guardar(Base):
    def test_as_notas_enviadas_viram_o_arquivo_que_a_retro_le(self):
        self.enviar_pelo_lavish()
        alvo = feedback.guardar("parte-1-v4.mp4", HOJE)
        self.assertEqual(alvo.name, "feedback-dono-parte-1-v4-1812.md")
        corpo = alvo.read_text(encoding="utf-8")
        self.assertIn("## Taste", corpo)
        self.assertIn('1. 1:07–1:09 "the tree completely wrong": stumble at the start', corpo)

    def test_o_arquivo_guardado_volta_pela_leitura_do_revisar(self):
        alvo = feedback.guardar_texto("parte-1-v4.mp4", TEXTO, HOJE)
        lidas = notas.ler(str(alvo), 413.7)
        self.assertEqual([(n["kind"], n["t"]) for n in lidas], [("fix", 67.0), ("taste", None), ("praise", 18.0)])

    def test_mesmo_texto_duas_vezes_nao_duplica_e_texto_novo_ganha_sufixo(self):
        primeiro = feedback.guardar_texto("parte-1-v4.mp4", TEXTO, HOJE)
        self.assertEqual(feedback.guardar_texto("parte-1-v4.mp4", TEXTO, HOJE), primeiro)
        outro = TEXTO.replace("nice cut", "nice cut again")
        self.assertEqual(feedback.guardar_texto("parte-1-v4.mp4", outro, HOJE).name, "feedback-dono-parte-1-v4-1812-2.md")

    def test_so_vale_o_pedido_da_pagina_revisar_e_o_ultimo(self):
        outro = {"prompt": "conversa solta", "tag": "message"}
        velho = {"prompt": TEXTO.replace("nice cut", "velho"), "tag": feedback.ETIQUETA}
        novo = {"prompt": TEXTO, "tag": feedback.ETIQUETA}
        sessao = {"file": "/x/.lavish/revisar-parte-1-v4/index.html", "prompts": [velho, novo, outro]}
        (self.raiz / "estado" / "state.json").write_text(json.dumps({"sessions": {"a": sessao}}), encoding="utf-8")
        self.assertIn("nice cut", feedback.guardar("parte-1-v4.mp4", HOJE).read_text(encoding="utf-8"))

    def test_mutante_sem_envio_no_lavish_recusa(self):
        (self.raiz / "estado" / "state.json").write_text('{"sessions": {}}', encoding="utf-8")
        with self.assertRaises(entrada.ErroDeRevisao):
            feedback.guardar("parte-1-v4.mp4", HOJE)

    def test_mutante_texto_sem_json_recusa(self):
        with self.assertRaises(entrada.ErroDeRevisao):
            feedback.guardar_texto("parte-1-v4.mp4", "só texto", HOJE)

    def test_o_comando_guarda_e_o_revisar_da_versao_nova_guarda_as_pendentes(self):
        video, antes = preparar(self.raiz)
        self.enviar_pelo_lavish()
        saida = io.StringIO()
        with mock.patch("scripts.video.revisar.entrada.sondar", return_value=dict(SONDA)), contextlib.redirect_stdout(saida):
            codigo = uso.main([str(video), "--antes", str(antes), "--pasta", str(self.raiz / "pg"), "--palavras", str(self.raiz / "ouvido.json"), "--sem-abrir"])
        self.assertEqual(codigo, 0)
        self.assertIn("notas da versão anterior guardadas", saida.getvalue())
        self.assertEqual(len(list((self.raiz / "dados" / "retro-respostas").glob("feedback-dono-parte-1-v4-*.md"))), 1)


class Entregar(Base):
    def gerar(self, video, antes, notas_=None):
        argv = [str(video), "--pasta", str(self.raiz / ".lavish" / f"revisar-{video.stem}"), "--palavras", str(self.raiz / "ouvido.json"), "--sem-abrir"]
        argv += ["--antes", str(antes)] if antes else []
        argv += ["--notas", str(notas_)] if notas_ else []
        with mock.patch("scripts.video.revisar.entrada.sondar", return_value=dict(SONDA)), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(uso.main(argv), 0)

    def achados(self, video):
        return entrega.problemas(video, self.raiz)

    def preparado(self):
        video, antes = preparar(self.raiz)
        notas_ = self.raiz / "dados" / "retro-respostas" / "feedback-dono-parte-1-v4-1712.md"
        notas_.write_text("1. 0:18 subtitle too wide.\n", encoding="utf-8")
        return video, antes, notas_

    def test_pagina_certa_passa(self):
        video, antes, notas_ = self.preparado()
        self.gerar(video, antes, notas_)
        self.assertEqual(self.achados(video), [])

    def test_mutante_sem_pagina_recusa(self):
        video, _, _ = self.preparado()
        achados = self.achados(video)
        self.assertEqual(len(achados), 1)
        self.assertIn("não tem página revisar", achados[0])

    def test_mutante_pagina_sem_a_versao_anterior_recusa(self):
        video, antes, notas_ = self.preparado()
        self.gerar(video, None, notas_)
        self.assertTrue(any("--antes" in a for a in self.achados(video)))

    def test_mutante_pagina_sem_as_notas_anteriores_recusa(self):
        video, antes, _ = self.preparado()
        self.gerar(video, antes, None)
        self.assertTrue(any("--notas" in a for a in self.achados(video)))

    def test_mutante_video_trocado_depois_da_pagina_recusa(self):
        video, antes, notas_ = self.preparado()
        self.gerar(video, antes, notas_)
        video.unlink()
        video.write_bytes(b"versao refeita maior")
        self.assertTrue(any("versão velha" in a for a in self.achados(video)))

    def test_o_comando_entregar_sai_1_sem_pagina_e_0_com_ela(self):
        video, antes, notas_ = self.preparado()
        erro = io.StringIO()
        with contextlib.redirect_stderr(erro):
            self.assertEqual(cli.main(["entregar", str(video), "--raiz", str(self.raiz)]), 1)
        self.gerar(video, antes, notas_)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["entregar", str(video), "--raiz", str(self.raiz)]), 0)


if __name__ == "__main__":
    unittest.main()
