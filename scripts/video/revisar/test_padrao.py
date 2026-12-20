import contextlib
import io
import json
import os
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from scripts.video import cli
from scripts.video.revisar import entrada, entrega, feedback, isolado, notas, padrao, uso
from scripts.video.revisar.test_pagina import SONDA, preparar

HOJE = date(2026, 12, 18)
PACOTE = {"video": "parte-1-v4.mp4", "old": "parte-1-v3.mp4", "fps": 30, "notes": [
    {"n": 1, "time": 67.2, "end": 69.0, "frame": 2016, "kind": "fix", "text": "stumble at the start", "box": {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4}, "words": {"start": 67.2, "end": 69.0, "text": "the tree completely wrong"}, "video": "parte-1-v4.mp4"},
    {"n": 2, "time": None, "end": None, "frame": None, "kind": "taste", "text": "the purple flags", "box": None, "words": None, "video": "parte-1-v4.mp4"},
    {"n": 3, "time": 18.0, "end": None, "frame": 540, "kind": "praise", "text": "nice cut", "box": None, "words": None, "video": "parte-1-v3.mp4"}]}
TEXTO = "x\n\n```json\n" + json.dumps(PACOTE) + "\n```\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.isolamento = isolado.Isolamento().iniciar()
        self.addCleanup(self.conferir_o_isolamento)
        self.raiz = self.isolamento.raiz

    def conferir_o_isolamento(self):
        self.assertEqual(self.isolamento.encerrar(), [])

    def gerar_a_pagina(self, video, antes=None, notas_=None, pasta=None):
        pasta = pasta or self.raiz / ".lavish" / f"revisar-{video.stem}"
        argv = [str(video), "--pasta", str(pasta), "--palavras", str(self.raiz / "ouvido.json"), "--sem-abrir"]
        argv += ["--antes", str(antes)] if antes else []
        argv += ["--notas", str(notas_)] if notas_ else []
        with mock.patch("scripts.video.revisar.entrada.sondar", return_value=dict(SONDA)), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(uso.main(argv), 0)
        return pasta / "index.html"

    def estado(self, *sessoes):
        (self.raiz / "estado" / "state.json").write_text(json.dumps({"sessions": {f"s{i}": s for i, s in enumerate(sessoes)}}), encoding="utf-8")

    def pedido(self, texto=TEXTO, etiqueta=feedback.ETIQUETA):
        return {"prompt": texto, "tag": etiqueta}

    def sessao(self, pagina, *pedidos, quando="2026-12-18T10:00:00Z"):
        return {"file": str(pagina), "updated_at": quando, "prompts": list(pedidos)}

    def entrar_na_raiz(self):
        antigo = os.getcwd()
        os.chdir(self.raiz)
        self.addCleanup(os.chdir, antigo)


class VersaoAnterior(Base):
    def test_acha_a_versao_anterior_e_as_notas_dela(self):
        video, antes = preparar(self.raiz)
        (self.raiz / "parte-1-v3.mp4").write_bytes(b"x")
        notas = self.raiz / "dados" / "retro-respostas" / "feedback-dono-parte-1-v4-1712.md"
        notas.write_text("1. 0:01 x\n", encoding="utf-8")
        self.assertEqual(padrao.anterior(video), antes)
        self.assertEqual(padrao.notas_anteriores(video), notas)
        self.assertEqual(padrao.comando(video).split(), ["python", "-m", "scripts.video", "revisar", str(video), "--antes", str(antes), "--notas", str(notas)])

    def test_com_duas_notas_da_anterior_vale_a_mais_nova(self):
        video, _ = preparar(self.raiz)
        pasta = self.raiz / "dados" / "retro-respostas"
        velha, nova = pasta / "feedback-dono-parte-1-v4-1712.md", pasta / "feedback-dono-parte-1-v4-1812.md"
        nova.write_text("1. 0:01 nova\n", encoding="utf-8")
        velha.write_text("1. 0:01 velha\n", encoding="utf-8")
        os.utime(velha, (1000, 1000))
        os.utime(nova, (2000, 2000))
        self.assertEqual(padrao.notas_anteriores(video), nova)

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
            pilha.enter_context(mock.patch("scripts.video.montar.final_blocos.final_por_blocos"))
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


OUTRA_MAQUINA = "/home/factory/worktrees/home-repo-rev285/.lavish/revisar-parte-1-v4/index.html"
DE_TESTE = TEXTO.replace("nice cut", "R285B nota 1")
CORPO = """# Owner feedback on parte-1 v4 (18/12), file parte-1-v4.mp4
Owner's notes sent through the review page (python -m scripts.video revisar), saved as sent.

## Concrete fixes (each becomes a mutant-proven check)
1. 1:07–1:09 "the tree completely wrong": stumble at the start
   frame 2016 · spot x 0.1, y 0.2, w 0.3, h 0.4

## Taste (prototype options, owner votes)
2. the purple flags

## Praise
3. 0:18 nice cut
   frame 540 · on parte-1-v3.mp4
"""


class Guardar(Base):
    def setUp(self):
        super().setUp()
        self.video, self.antes = preparar(self.raiz)
        self.v4 = self.antes
        self.pagina = self.gerar_a_pagina(self.v4)

    def guardar(self, **extra):
        return feedback.guardar(self.v4, HOJE, pasta=self.pagina.parent, **extra)

    def test_as_notas_enviadas_viram_o_arquivo_que_a_retro_le(self):
        self.estado(self.sessao(self.pagina, self.pedido()))
        alvo = self.guardar()
        self.assertEqual(alvo.name, "feedback-dono-parte-1-v4-1812.md")
        self.assertEqual(alvo.read_text(encoding="utf-8"), CORPO)

    def test_o_arquivo_guardado_volta_pela_leitura_do_revisar(self):
        alvo = feedback.guardar_texto("parte-1-v4.mp4", TEXTO, HOJE)
        lidas = notas.ler(str(alvo), 413.7)
        self.assertEqual([(n["kind"], n["t"]) for n in lidas], [("fix", 67.0), ("taste", None), ("praise", 18.0)])

    def test_mesmo_texto_duas_vezes_nao_duplica_e_texto_novo_ganha_sufixo(self):
        primeiro = feedback.guardar_texto("parte-1-v4.mp4", TEXTO, HOJE)
        self.assertEqual(feedback.guardar_texto("parte-1-v4.mp4", TEXTO, HOJE), primeiro)
        outro = TEXTO.replace("nice cut", "nice cut again")
        segundo = feedback.guardar_texto("parte-1-v4.mp4", outro, HOJE)
        self.assertEqual(segundo.name, "feedback-dono-parte-1-v4-1812-2.md")
        self.assertIn("nice cut\n", primeiro.read_text(encoding="utf-8"))

    def test_so_vale_o_pedido_da_pagina_revisar_e_o_ultimo(self):
        velho = self.pedido(TEXTO.replace("nice cut", "velho"))
        conversa = self.pedido("conversa solta", "message")
        self.estado(self.sessao(self.pagina, velho, self.pedido(), conversa))
        corpo = self.guardar().read_text(encoding="utf-8")
        self.assertIn("nice cut", corpo)
        self.assertNotIn("velho", corpo)

    def test_pedido_com_outra_etiqueta_mesmo_com_o_json_das_notas_nao_vale(self):
        self.estado(self.sessao(self.pagina, self.pedido(TEXTO, "message")))
        with self.assertRaises(entrada.ErroDeRevisao):
            self.guardar()

    def test_a_sessao_mais_recente_da_mesma_pagina_vale(self):
        nova = self.sessao(self.pagina, self.pedido(), quando="2026-12-18T12:00:00Z")
        velha = self.sessao(self.pagina, self.pedido(TEXTO.replace("nice cut", "da sessao velha")), quando="2026-12-18T09:00:00Z")
        self.estado(nova, velha)
        corpo = self.guardar().read_text(encoding="utf-8")
        self.assertIn("nice cut", corpo)
        self.assertNotIn("sessao velha", corpo)

    def test_sessao_de_teste_de_outro_worktree_com_a_mesma_pagina_nao_vale(self):
        dono = self.sessao(self.pagina, self.pedido(), quando="2026-12-18T10:00:00Z")
        teste = self.sessao(OUTRA_MAQUINA, self.pedido(DE_TESTE), quando="2026-12-18T23:00:00Z")
        for ordem in ((dono, teste), (teste, dono)):
            self.estado(*ordem)
            corpo = self.guardar().read_text(encoding="utf-8")
            self.assertIn("nice cut", corpo)
            self.assertNotIn("R285B", corpo)

    def test_so_a_sessao_de_outro_worktree_recusa(self):
        self.estado(self.sessao(OUTRA_MAQUINA, self.pedido(DE_TESTE)))
        with self.assertRaises(entrada.ErroDeRevisao) as erro:
            self.guardar()
        self.assertIn("não tem notas enviadas", str(erro.exception))
        self.assertEqual(list((self.raiz / "dados" / "retro-respostas").glob("*.md")), [])

    def test_pedido_de_outra_versao_na_mesma_pagina_recusa(self):
        v5 = TEXTO.replace('"video": "parte-1-v4.mp4", "old"', '"video": "parte-1-v5.mp4", "old"')
        self.estado(self.sessao(self.pagina, self.pedido(v5)))
        with self.assertRaises(entrada.ErroDeRevisao):
            self.guardar()

    def test_pagina_de_outro_arquivo_ou_versao_velha_recusa(self):
        self.estado(self.sessao(self.pagina, self.pedido()))
        self.v4.unlink()
        self.v4.write_bytes(b"versao refeita maior")
        with self.assertRaises(entrada.ErroDeRevisao) as erro:
            self.guardar()
        self.assertIn("versão velha", str(erro.exception))

    def test_sem_pagina_recusa(self):
        self.estado(self.sessao(self.pagina, self.pedido()))
        (self.pagina.parent / "index.html").unlink()
        with self.assertRaises(entrada.ErroDeRevisao) as erro:
            self.guardar()
        self.assertIn("não tem página revisar", str(erro.exception))

    def test_a_pagina_no_lugar_padrao_vale_sem_pasta(self):
        self.entrar_na_raiz()
        self.estado(self.sessao(self.pagina, self.pedido()))
        self.assertEqual(feedback.guardar(self.v4, HOJE).name, "feedback-dono-parte-1-v4-1812.md")

    def test_pasta_de_outra_pagina_recusa(self):
        outra = self.gerar_a_pagina(self.v4, pasta=self.raiz / "outra")
        self.estado(self.sessao(self.pagina, self.pedido()))
        with self.assertRaises(entrada.ErroDeRevisao):
            feedback.guardar(self.v4, HOJE, pasta=outra.parent)

    def test_mutante_sem_envio_no_lavish_recusa(self):
        (self.raiz / "estado" / "state.json").write_text('{"sessions": {}}', encoding="utf-8")
        with self.assertRaises(entrada.ErroDeRevisao):
            self.guardar()

    def test_mutante_texto_sem_json_recusa(self):
        with self.assertRaises(entrada.ErroDeRevisao):
            feedback.guardar_texto("parte-1-v4.mp4", "só texto", HOJE)

    def test_o_comando_guarda_pela_linha_de_comando(self):
        self.estado(self.sessao(self.pagina, self.pedido()))
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = uso.main([str(self.v4), "--guardar", "--pasta", str(self.pagina.parent)])
        self.assertEqual(codigo, 0)
        self.assertIn("feedback-dono-parte-1-v4-", saida.getvalue())

    def test_o_revisar_da_versao_nova_guarda_as_pendentes_da_anterior(self):
        self.entrar_na_raiz()
        self.estado(self.sessao(self.pagina, self.pedido()))
        saida = io.StringIO()
        with mock.patch("scripts.video.revisar.entrada.sondar", return_value=dict(SONDA)), contextlib.redirect_stdout(saida):
            codigo = uso.main([str(self.video), "--antes", str(self.v4), "--pasta", str(self.raiz / "pg"), "--palavras", str(self.raiz / "ouvido.json"), "--sem-abrir"])
        self.assertEqual(codigo, 0)
        self.assertIn("notas da versão anterior guardadas", saida.getvalue())
        guardadas = list((self.raiz / "dados" / "retro-respostas").glob("feedback-dono-parte-1-v4-*.md"))
        self.assertEqual([g.read_text(encoding="utf-8") for g in guardadas], [CORPO.replace("(18/12)", f"({date.today():%d/%m})")])

    def test_as_pendentes_nao_sobrescrevem_as_ja_guardadas(self):
        self.entrar_na_raiz()
        self.estado(self.sessao(self.pagina, self.pedido()))
        antigas = self.raiz / "dados" / "retro-respostas" / "feedback-dono-parte-1-v4-1712.md"
        antigas.write_text("1. 0:01 ja guardada\n", encoding="utf-8")
        saida = io.StringIO()
        with mock.patch("scripts.video.revisar.entrada.sondar", return_value=dict(SONDA)), contextlib.redirect_stdout(saida):
            uso.main([str(self.video), "--antes", str(self.v4), "--pasta", str(self.raiz / "pg"), "--palavras", str(self.raiz / "ouvido.json"), "--sem-abrir"])
        self.assertNotIn("guardadas em", saida.getvalue())
        self.assertEqual(list((self.raiz / "dados" / "retro-respostas").glob("*.md")), [antigas])

    def test_a_etiqueta_do_pedido_e_a_que_a_pagina_manda(self):
        enviar = (Path(__file__).parent / "pagina" / "enviar.js").read_text(encoding="utf-8")
        self.assertIn(f"tag: '{feedback.ETIQUETA}'", enviar)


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
        conferido = self.raiz / "trabalho" / video.stem / "conferir.json"
        conferido.parent.mkdir(parents=True, exist_ok=True)
        conferido.write_text(json.dumps({"video": str(video), "itens": [{"grupo": "som", "nome": "pico", "estado": "ok", "texto": "ok"}]}), encoding="utf-8")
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

    def test_mutante_pagina_sem_o_conferir_recusa(self):
        video, antes, notas_ = self.preparado()
        (self.raiz / "trabalho" / video.stem / "conferir.json").unlink()
        self.gerar(video, antes, notas_)
        self.assertTrue(any("não mostra o conferir" in a for a in self.achados(video)))

    def test_mutante_video_trocado_depois_da_pagina_recusa(self):
        video, antes, notas_ = self.preparado()
        self.gerar(video, antes, notas_)
        video.unlink()
        video.write_bytes(b"versao refeita maior")
        self.assertTrue(any("versão velha" in a for a in self.achados(video)))

    def trocar_as_notas(self, nome):
        video, antes, _ = self.preparado()
        errada = self.raiz / "dados" / "retro-respostas" / nome
        errada.write_text("1. 0:18 de outra versao.\n", encoding="utf-8")
        self.gerar(video, antes, errada)
        return self.achados(video)

    def test_mutante_notas_de_versao_mais_velha_recusa(self):
        achados = self.trocar_as_notas("feedback-dono-parte-1-v3-1712.md")
        self.assertTrue(any("não são as do dono" in a for a in achados), achados)

    def test_mutante_notas_da_propria_versao_recusa(self):
        self.assertTrue(self.trocar_as_notas("feedback-dono-parte-1-v5-1712.md"))

    def test_mutante_notas_de_outra_parte_recusa(self):
        self.assertTrue(self.trocar_as_notas("feedback-dono-parte-2-v4-1712.md"))

    def test_mutante_notas_de_versao_com_o_mesmo_comeco_recusa(self):
        self.assertTrue(self.trocar_as_notas("feedback-dono-parte-1-v40-1712.md"))

    def test_mutante_notas_que_nao_sao_o_arquivo_do_dono_recusa(self):
        self.assertTrue(self.trocar_as_notas("notas-do-dono-v4.md"))

    def test_mutante_notas_com_o_comeco_certo_e_outra_extensao_recusa(self):
        self.assertTrue(self.trocar_as_notas("feedback-dono-parte-1-v4-1712.txt"))

    def test_notas_da_versao_certa_passam(self):
        self.assertEqual(self.trocar_as_notas("feedback-dono-parte-1-v4-1812.md"), [])

    def test_sem_anterior_so_a_parte_importa(self):
        video = self.raiz / "parte-1-v1.mp4"
        video.write_bytes(b"x")
        (self.raiz / "ouvido.json").write_text('[{"w": "a", "s": 1, "e": 2}]', encoding="utf-8")
        errada = self.raiz / "feedback-dono-parte-2-v1-1712.md"
        errada.write_text("1. 0:01 x\n", encoding="utf-8")
        self.gerar(video, None, errada)
        self.assertTrue(any("não são as do dono" in a for a in self.achados(video)))

    def test_o_comando_entregar_sai_1_sem_pagina_e_0_com_ela(self):
        video, antes, notas_ = self.preparado()
        erro = io.StringIO()
        with contextlib.redirect_stderr(erro):
            self.assertEqual(cli.main(["entregar", str(video), "--raiz", str(self.raiz)]), 1)
        self.gerar(video, antes, notas_)
        with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(entrega, "disparar_experimentais") as dispara:
            self.assertEqual(cli.main(["entregar", str(video), "--raiz", str(self.raiz)]), 0)
            self.assertEqual(cli.main(["entregar", str(video), "--raiz", str(self.raiz), "--sem-experimentais"]), 0)
        self.assertEqual(dispara.call_count, 1)

    def test_a_entrega_dispara_a_rodada_das_experimentais_ao_lado_do_conferir_json(self):
        video = self.raiz / "parte-1-v2.mp4"
        with mock.patch.object(entrega.subprocess, "Popen") as popen:
            entrega.disparar_experimentais(video, self.raiz)
        comando = popen.call_args.args[0]
        self.assertEqual(comando[:3], ["nice", "-n", "19"])
        self.assertIn("--experimentais", comando)
        pasta = self.raiz / "trabalho" / "parte-1-v2"
        self.assertEqual(comando[comando.index("--saida") + 1], str(pasta / "conferir-experimentais.json"))
        self.assertTrue(popen.call_args.kwargs["start_new_session"])


if __name__ == "__main__":
    unittest.main()
