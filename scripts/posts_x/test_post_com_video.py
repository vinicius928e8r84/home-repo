import copy
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from scripts.posts_x import api, app, escolha, mao, marcar, midia, na_mao, revisar, robo_pc
from scripts.posts_x.test_notas_no_aparelho import ComTela
from scripts.posts_x.test_robo_pelo_app import ComRobo

UM = b"\x00\x00\x00\x18ftypisom um filme de teste"
DOIS = b"\x00\x00\x00\x18ftypisom outro filme de teste"
IMAGEM = {"codec_type": "video", "codec_name": "h264", "pix_fmt": "yuv420p", "width": 1080, "height": 1350, "avg_frame_rate": "30/1"}
SOM = {"codec_type": "audio", "codec_name": "aac", "profile": "LC", "channels": 2}
BOM = {"streams": [IMAGEM, SOM], "format": {"format_name": "mov,mp4,m4a", "duration": "13.17"}}


def lido(imagem=None, som=None, duracao="13.17"):
    novo = copy.deepcopy(BOM)
    novo["streams"][0] |= imagem or {}
    novo["streams"][1] |= som or {}
    novo["format"]["duration"] = duracao
    return novo


class ComVideo(ComRobo):
    def setUp(self):
        super().setUp()
        self.medir = mock.patch.object(midia, "_lido", return_value=BOM)
        self.medida = self.medir.start()
        self.addCleanup(self.medir.stop)
        self.nome = revisar.guardar_imagem(self.pasta, UM)
        self.versao(imagem=self.nome)

    def aceita(self, palavras="texto imagem video"):
        (self.robo / robo_pc.ACEITA).write_text(palavras, encoding="utf-8")


class Guardar(ComVideo):
    def test_o_video_entra_pelo_mesmo_lugar_da_imagem(self):
        self.assertRegex(self.nome, r"^[0-9a-f]{12}\.mp4$")
        self.assertEqual((self.pasta / "revisar/img" / self.nome).read_bytes(), UM)

    def test_recusa_dizendo_o_que_esta_errado_e_nao_guarda_nada(self):
        casos = (
            (lido({"codec_name": "hevc"}), "H264"),
            (lido({"pix_fmt": "yuv444p"}), "4:2:0"),
            (lido({"width": 3840, "height": 2160}), "3840x2160"),
            (lido({"width": 1900, "height": 400}), "comprida"),
            (lido({"avg_frame_rate": "60/1"}), "40 quadros"),
            (lido({"field_order": "tt"}), "entrelaçada"),
            (lido({"sample_aspect_ratio": "4:3"}), "quadrados"),
            (lido(som={"codec_name": "mp3"}), "AAC"),
            (lido(som={"channels": 6}), "estéreo"),
            (lido(duracao="0.2"), "meio segundo"),
            (lido(duracao="141"), "2 min 21 s"),
            ({}, "não consegui ler"),
        )
        antes = sorted(p.name for p in (self.pasta / "revisar/img").iterdir())
        for medida, motivo in casos:
            self.medida.return_value = medida
            with self.subTest(motivo), self.assertRaisesRegex(revisar.Recusa, motivo):
                revisar.guardar_imagem(self.pasta, DOIS)
        self.assertEqual(sorted(p.name for p in (self.pasta / "revisar/img").iterdir()), antes)

    def test_grande_demais_nem_e_medido(self):
        with mock.patch.object(midia, "MAIOR_VIDEO", 10), self.assertRaisesRegex(revisar.Recusa, "512 MB"):
            revisar.guardar_imagem(self.pasta, DOIS)


class NaTela(ComVideo):
    def test_tipo_e_capa_de_cada_post(self):
        self.assertEqual(self.dados()["tipo"], "Thread de 2 posts, com vídeo de 13 s")
        capa = self.nome.replace(".mp4", ".jpg")
        self.assertEqual(self.dados()["partes"][0]["capa"], f"img/{capa}")
        self.assertNotIn("capa", self.dados()["partes"][1])
        self.versao(resposta=None)
        self.assertEqual(self.dados()["tipo"], "Post com vídeo de 13 s")
        self.versao(imagem="")
        self.assertEqual(self.dados()["tipo"], "Post só de texto")

    def test_video_trocado_no_disco_e_barrado(self):
        (self.pasta / "revisar/img" / self.nome).write_bytes(DOIS)
        self.assertEqual(self.check("imagem")["frase"], "O vídeo da parte 1 não é o que foi guardado")
        self.recusa("não é o que foi guardado", "agora", caminho="api")

    def test_o_sim_vale_so_para_aquele_video(self):
        selo = self.dados()["selo"]
        self.versao(imagem=revisar.guardar_imagem(self.pasta, DOIS))
        self.recusa("mudou depois que a tela abriu", "agora", caminho="api", selo=selo)

    def test_artigo_diz_o_que_da_por_cada_caminho_e_nao_sai_por_nenhum(self):
        guardado = revisar.ler(self.pasta)
        guardado["posts"][0]["tipo"] = "artigo"
        revisar.gravar(self.pasta, guardado)
        tela = self.dados()
        self.assertEqual((tela["tipo"], set(tela["impede"])), ("Artigo", set(escolha.CAMINHOS)))
        for caminho in ("api", "site"):
            self.recusa("ainda não manda artigo", "agora", caminho=caminho)
        self.versao(imagem="")
        for caminho in ("api", "site"):
            self.recusa("ainda não manda artigo", "agora", caminho=caminho, ciente=True)
        self.recusa("ainda não manda artigo", "mao", ciente=True)
        with self.assertRaisesRegex(revisar.Recusa, "ainda não manda artigo"):
            marcar.marcar(self.pasta, {"id": "a", "versao": 1}, self.hora)


class PelaApi(ComVideo):
    def test_espera_processar_e_so_entao_publica_com_o_video(self):
        self.x.processamento = ["pending", "in_progress", "succeeded"]
        with mock.patch.object(api.time, "sleep"):
            self.assertTrue(self.pedir("agora", caminho="api")["publicado"])
        self.assertEqual(self.x.videos, [UM])
        rotas = [rota for rota, _ in self.x.pedidos]
        self.assertGreater(rotas.index("post"), max(i for i, rota in enumerate(rotas) if rota == "andamento"))
        self.assertEqual(self.enviados()[0]["media"], {"media_ids": ["v1"]})

    def test_falha_no_video_nunca_vira_post_sem_video(self):
        for falha in ({"video_inicio": [(500, "x")]}, {"video_pedaco": ["cai"]}, {"video_fim": [(400, "x")]}, None):
            with self.subTest(falha), mock.patch.object(api.time, "sleep"):
                self.x.falhas = dict(falha or {})
                self.x.processamento = [] if falha else ["failed"]
                self.assertFalse(self.pedir("agora", caminho="api")["publicado"])
                self.assertEqual(self.enviados(), [])

    def test_trocar_o_video_tira_da_agenda(self):
        self.marcar_para("a", 24)
        guardado = revisar.ler(self.pasta)
        outro = revisar.guardar_imagem(self.pasta, DOIS)
        guardado["posts"][0]["opcoes"]["imagens"].append(outro)
        revisar.gravar(self.pasta, guardado)
        self.assertTrue(self.pedir("editar", texto="first part", texto2="second part", imagem=outro)["tirado_da_agenda"])
        tela = self.dados()
        self.assertEqual((tela["agenda"], tela["estado"], tela["mudou"]), (None, "para revisar", "você trocou: vídeo"))


class PeloRobo(ComVideo):
    def test_sem_a_palavra_video_nem_posta_nem_reserva(self):
        for palavras in (None, "", "texto imagem", "videos"):
            if palavras is not None:
                self.aceita(palavras)
            self.assertEqual(self.dados()["impede"], {"site": robo_pc.SEM_VIDEO})
            self.recusa("ainda não posta vídeo", "agora", caminho="site")
            with self.assertRaisesRegex(revisar.Recusa, "ainda não posta vídeo"):
                self.marcar_robo()
        self.assertEqual((self.lancados, self.dados()["agenda"]), ([], None))

    def test_com_a_palavra_ele_manda_e_imagem_nao_precisa_dela(self):
        self.aceita()
        self.assertEqual(self.dados()["impede"], {})
        self.tocar()
        self.assertEqual(self.rodar()["estado"], "saiu")
        self.assertEqual(len(self.chamadas()), 1)

    def test_deixou_de_aceitar_depois_da_reserva_avisa_e_nao_chama(self):
        self.aceita()
        self.marcar_robo()
        self.assertEqual(self.dados()["agenda"]["segura"], "")
        self.aceita("texto")
        self.assertEqual(self.dados()["agenda"]["segura"], robo_pc.SEM_VIDEO)
        ficha = {"selo": self.dados()["selo"]}
        self.assertEqual(robo_pc._impedido(self.pasta, "a", ficha), robo_pc.SEM_VIDEO)

    def test_video_na_resposta_tambem_conta(self):
        self.versao(imagem="", resposta={"texto": "second part", "imagem": self.nome})
        self.recusa("ainda não posta vídeo", "agora", caminho="site")


class AMao(ComVideo):
    def test_o_app_abre_o_x_e_a_pagina_antiga_recusa_o_video(self):
        self.assertIn("x.com/intent/post", self.pedir("mao")["abrir"])
        na_mao.nao_postei(self.pasta, "a")
        versao = mao.carregar(self.pasta, "a")[0]["versao"]
        self.assertIn("tem vídeo", mao.porque_nao_abrir(self.pasta, "a", versao))


@unittest.skipUnless(shutil.which("node"), "precisa do node")
class Desenhado(ComTela, ComVideo):
    def test_o_video_toca_na_mesa_nas_opcoes_e_mostra_o_tipo(self):
        guardado = revisar.ler(self.pasta)
        guardado["posts"][0]["opcoes"]["imagens"] = [self.nome]
        revisar.gravar(self.pasta, guardado)
        self.pedir("caminho", caminho="api", lembrar=True)
        disse = {nome: resto[0] for nome, resto in self.rodar("comVideo").items()}
        capa = self.nome.replace(".mp4", ".jpg")
        for onde in ("mesa", "editar"):
            self.assertRegex(disse[onde], f'<video [^>]*controls playsinline[^>]*poster="img/{capa}" src="img/{self.nome}["?]')
        self.assertNotIn(f'<img src="img/{self.nome}', "".join(disse.values()))
        self.assertIn("Thread de 2 posts, com vídeo de 13 s", disse["mesa"])
        self.assertIn("Anotar no vídeo", disse["mesa"])
        self.assertIn("Imagem ou vídeo", disse["editar"])
        self.assertRegex(disse["caminhos"], 'data-caminho="site"[^>]*disabled>.*?O Robô ainda não posta vídeo')
        self.assertIn("Guarde o vídeo e anexe no X", disse["passos"])
        self.assertIn("com vídeo de 13 s", disse["lista"])


class Servido(ComVideo):
    def setUp(self):
        super().setUp()
        servidor = app.servidor(self.pasta, 0, Path(app.__file__).with_name("telas"), None)
        threading.Thread(target=servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        self.casa = f"http://127.0.0.1:{servidor.server_port}/app/img/"

    def baixar(self, nome, trecho=None):
        pedido = urllib.request.Request(self.casa + nome, headers={"Range": trecho} if trecho else {})
        with urllib.request.urlopen(pedido, timeout=10) as resposta:
            return resposta.status, dict(resposta.headers), resposta.read()

    def test_toca_por_trechos(self):
        codigo, cabecalhos, corpo = self.baixar(self.nome)
        self.assertEqual((codigo, cabecalhos["Content-Type"], corpo), (200, "video/mp4", UM))
        codigo, cabecalhos, corpo = self.baixar(self.nome, "bytes=4-7")
        self.assertEqual((codigo, cabecalhos["Content-Range"], corpo), (206, f"bytes 4-7/{len(UM)}", b"ftyp"))

    def test_fora_do_fim_e_capa_que_nao_existe(self):
        for nome, trecho, codigo in ((self.nome, "bytes=9999-", 416), ("0" * 12 + ".jpg", None, 404), ("../posts.json", None, 404)):
            with self.subTest(nome), self.assertRaises(urllib.error.HTTPError) as erro:
                self.baixar(nome, trecho)
            self.assertEqual(erro.exception.code, codigo)


class Ferramentas(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name)
        self.img = self.pasta / "revisar/img"
        caminho = mock.patch.dict(os.environ, PATH=f"{self.pasta}:{os.environ['PATH']}")
        caminho.start()
        self.addCleanup(caminho.stop)
        self.programa("ffprobe", f"echo '{json.dumps(BOM)}'")

    def programa(self, nome, linhas):
        arquivo = self.pasta / nome
        arquivo.write_text(f"#!/bin/sh\n{linhas}\n", encoding="utf-8")
        arquivo.chmod(0o700)

    def test_mede_pelo_ffprobe_e_a_capa_sai_do_ffmpeg_uma_vez_so(self):
        self.programa("ffmpeg", f'echo x >> {self.pasta}/vezes\nfor saida; do :; done\nprintf capa > "$saida"')
        nome = revisar.guardar_imagem(self.pasta, UM)
        for _ in range(2):
            self.assertEqual(midia.capa(self.img, midia.capa_de(nome)).read_text(), "capa")
        self.assertEqual((self.pasta / "vezes").read_text(), "x\n")
        self.assertEqual(sorted(p.name for p in self.img.iterdir()), sorted([nome, midia.capa_de(nome)]))

    def test_capa_que_falha_nao_deixa_resto_e_medida_que_falha_recusa(self):
        self.programa("ffmpeg", "exit 1")
        nome = revisar.guardar_imagem(self.pasta, UM)
        self.assertFalse(midia.capa(self.img, midia.capa_de(nome)).exists())
        self.programa("ffprobe", "exit 1")
        with self.assertRaisesRegex(revisar.Recusa, "não consegui ler"):
            revisar.guardar_imagem(self.pasta, DOIS)
        self.assertEqual([p.name for p in self.img.iterdir()], [nome])


if __name__ == "__main__":
    unittest.main()
