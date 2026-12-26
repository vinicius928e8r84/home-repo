import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from scripts.posts_x import fila, item, publicar, redes, redes_falsas, saiu
from scripts.posts_x.rede_buffer import Buffer
from scripts.posts_x.rede_facebook import Facebook
from scripts.posts_x.rede_youtube import ApiDaFila, YouTube
from scripts.video.publicar import acesso, uso, youtube_falso
from scripts.video.publicar import pacote as pacotes
from scripts.video.publicar.api import Api, ErroDeEnvio

AGORA = datetime(2027, 1, 11, 12, 0, tzinfo=timezone.utc)
MINUTO = timedelta(minutes=1)
VIDEO = b"\x00\x00\x00\x18ftypmp42" + bytes(range(250)) * 10
TEXTO = {"titulo": "A sink #Shorts", "texto": "No gravity, no sink.\n\n#space"}
OUTRO_TEXTO = {"titulo": "Ice cream #Shorts", "texto": "It crumbles."}


class ComRedes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.pasta = self.raiz / "persona/posts"
        self.pasta.mkdir(parents=True)
        (self.raiz / "persona/fuso.txt").write_text("UTC")
        self.segredos = self.raiz / "segredos"
        acesso.gravar(self.segredos / "cliente.json", {"installed": {"client_id": "a", "client_secret": "b"}})
        acesso.gravar(self.segredos / "acesso.json", {"refresh_token": "r"})
        acesso.gravar(self.segredos / "pagina.json", {"pagina": redes_falsas.PAGINA, "token": redes_falsas.TOKEN})
        acesso.gravar(self.segredos / "chave.json", {"chave": redes_falsas.CHAVE})
        self.tubo, base_do_tubo = self.servir(youtube_falso)
        self.mundo, base = self.servir(redes_falsas)
        api = ApiDaFila(acesso.Credencial(self.segredos, base_do_tubo + "/token"), base_do_tubo, lambda _: None)
        self.redes = {
            "youtube": YouTube(api, youtube_falso.CANAL, self.segredos),
            "facebook": Facebook(self.segredos / "pagina.json", base, base),
        }
        for nome in ("instagram", "tiktok", "linkedin"):
            self.redes[nome] = Buffer(nome, self.segredos / "chave.json", (base + "/graphql", base + "/uploads"), lambda _: None)
        medido = redes_falsas.video_medido()
        medido.start()
        self.addCleanup(medido.stop)
        ligado = mock.patch.object(uso, "ligado", return_value=True)
        ligado.start()
        self.addCleanup(ligado.stop)

    def servir(self, falso):
        servidor, base = falso.ligar()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        return servidor.mundo, base

    def ligar(self, *nomes):
        for nome in nomes:
            (self.pasta / f"LIGADO-{nome}").touch()

    def mexer(self, acao):
        estado = fila.ler(self.pasta)
        feito = acao(estado)
        fila.gravar(estado, self.pasta)
        return feito

    def por(self, *nomes, quando=AGORA, video=VIDEO, escrito=TEXTO, sim=True):
        arquivo = self.raiz / "corte-1.mp4"
        arquivo.write_bytes(video)
        pedido = {"origem": "aberta", "quando": quando.isoformat(), "anexo": str(arquivo), "redes": dict.fromkeys(nomes, escrito)}
        numero = self.mexer(lambda e: item.incluir(e, pedido, self.pasta, AGORA - 60 * MINUTO))[0]["item"]
        if sim:
            self.assertEqual(self.votar(f"{numero}: Aprovar"), [])
        return numero

    def votar(self, votos, agora=AGORA - 50 * MINUTO):
        return self.mexer(lambda e: item.aplicar_votos(e, votos, self.pasta, agora))

    def rodar(self, minutos=0):
        return redes.rodar(self.pasta, AGORA + minutos * MINUTO, self.redes)

    def no_ar(self, rede):
        if rede == "youtube":
            return [v["snippet"]["description"] for v in self.tubo.videos.values() if v["status"]["privacyStatus"] == "public"]
        return self.mundo.no_ar(rede)

    def posts(self):
        return {p["rede"]: p for p in fila.ler(self.pasta)["posts"]}


class CadaRede(ComRedes):
    def test_um_sim_publica_uma_vez_em_cada_rede_e_anota(self):
        self.ligar(*item.REDES)
        self.por(*item.REDES)
        self.assertEqual(self.rodar() + self.rodar(5) + self.rodar(60), [])
        for rede in item.REDES:
            with self.subTest(rede):
                self.assertEqual(self.no_ar(rede), [TEXTO["texto"]])
                self.assertEqual(self.posts()[rede]["estado"], "publicado")
        self.assertEqual(sorted(linha["rede"] for linha in saiu.ler(self.pasta)), sorted(item.REDES))
        self.assertTrue(all(linha["link"].startswith("https://") for linha in saiu.ler(self.pasta)))
        self.assertEqual({bytes(v["bytes"]) for v in [*self.tubo.videos.values(), *self.mundo.reels.values(), *self.mundo.subidas.values()]}, {VIDEO})

    def test_sem_o_sim_ou_sem_ligar_nada_e_chamado(self):
        self.por(*item.REDES)
        self.assertEqual(self.rodar(), [])
        self.ligar(*item.REDES)
        self.mexer(lambda e: [p.update(estado="rascunho") for p in e["posts"]])
        self.rodar()
        self.assertEqual({p for p in self.mundo.pedidos if not p.startswith(("reel_ler", "buffer_account", "buffer_channels"))}, set())
        self.assertEqual((self.tubo.videos, self.mundo.posts, self.mundo.reels), ({}, [], {}))

    def test_sobe_antes_e_so_publica_no_horario(self):
        self.ligar("youtube", "tiktok")
        self.por("youtube", "tiktok", quando=AGORA + 30 * MINUTO)
        self.rodar()
        self.assertEqual((len(self.tubo.videos), len(self.mundo.videos)), (1, 1))
        self.assertEqual((self.no_ar("youtube"), self.no_ar("tiktok")), ([], []))
        self.rodar(30)
        self.assertEqual((len(self.no_ar("youtube")), len(self.no_ar("tiktok"))), (1, 1))

    def test_o_mesmo_video_ou_o_mesmo_texto_nao_sai_de_novo(self):
        self.ligar("facebook", "tiktok")
        self.por("facebook", "tiktok")
        self.rodar()
        self.por("facebook", "tiktok", quando=AGORA + 40 * MINUTO, escrito=OUTRO_TEXTO)
        self.assertEqual(sum("já saiu" in aviso for aviso in self.rodar(40)), 2)
        self.por("facebook", "tiktok", quando=AGORA + 50 * MINUTO, video=VIDEO + b"x")
        self.assertEqual(sum("já saiu" in aviso for aviso in self.rodar(50)), 2)
        self.assertEqual((len(self.no_ar("facebook")), len(self.no_ar("tiktok"))), (1, 1))

    def test_resposta_perdida_vira_duvida_e_nao_repete(self):
        for rede, rota in (("facebook", "reel_finish"), ("tiktok", "buffer_createPost")):
            with self.subTest(rede):
                self.ligar(rede)
                self.mundo.falhas[rota] = ["cai depois"]
                self.por(rede)
                self.assertIn("Não sei se saiu", self.rodar()[0])
                self.assertEqual(self.rodar(5), [])
                self.assertEqual(self.posts()[rede]["estado"], "duvida")
                self.rodar(15)
                self.assertEqual((self.posts()[rede]["estado"], len(self.no_ar(rede))), ("publicado", 1))

    def test_pedido_que_nao_chegou_espera_novo_sim(self):
        for rede, rota in (("facebook", "reel_finish"), ("tiktok", "buffer_createPost")):
            with self.subTest(rede):
                self.ligar(rede)
                self.mundo.falhas[rota] = ["cai"]
                numero = self.por(rede)
                self.rodar()
                self.assertIn("conferi na rede e não saiu", self.rodar(15)[0])
                self.rodar(60)
                self.assertEqual(self.no_ar(rede), [])
                self.assertEqual(self.votar(f"{numero}#2: Aprovar", AGORA + 61 * MINUTO), [])
                self.rodar(62)
                self.assertEqual(len(self.no_ar(rede)), 1)

    def test_post_que_ja_esta_na_rede_nao_e_criado_de_novo(self):
        self.ligar("tiktok")
        self.mundo.posts.append({"id": "p0", "channelId": "c-tiktok", "text": TEXTO["texto"], "status": "sent"})
        self.por("tiktok")
        self.rodar()
        self.assertEqual((len(self.mundo.posts), self.posts()["tiktok"]["numero"]), (1, "p0"))

    def test_queda_no_meio_do_envio_confere_antes_de_tudo(self):
        self.ligar("tiktok")
        self.por("tiktok")
        with mock.patch.object(self.redes["tiktok"], "publicar", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.rodar()
        self.assertEqual(self.posts()["tiktok"]["estado"], "enviando")
        self.assertIn("caiu no meio", self.rodar(5)[0])
        self.rodar(20)
        self.assertEqual((self.posts()["tiktok"]["estado"], self.no_ar("tiktok")), ("parado", []))

    def test_recusa_depois_de_aceitar_avisa(self):
        self.ligar("instagram")
        self.mundo.depois = "error"
        self.por("instagram")
        avisos = self.rodar() + self.rodar(5)
        self.assertIn("a rede recusou", avisos[0])
        self.assertEqual((len(avisos), saiu.ler(self.pasta)), (1, []))

    def test_recusa_do_pedido_avisa_o_motivo_sem_a_chave(self):
        self.ligar("linkedin", "facebook")
        self.mundo.mensagem = "Text is too long"
        acesso.gravar(self.segredos / "pagina.json", {"pagina": redes_falsas.PAGINA, "token": "velho-segredo"})
        self.por("linkedin", "facebook")
        avisos = "\n".join(self.rodar())
        self.assertIn("Text is too long", avisos)
        self.assertIn("precisa de um token novo", avisos)
        self.assertNotIn("velho-segredo", avisos + json.dumps(fila.ler(self.pasta)))
        self.assertNotIn(redes_falsas.CHAVE, avisos)

    def test_subida_interrompida_continua(self):
        self.ligar("facebook", "tiktok")
        self.mundo.falhas |= {"reel_subir": ["cai"], "tus_patch": [None, "cai depois"]}
        with mock.patch("scripts.posts_x.rede_buffer.PEDACO", 1000):
            self.por("facebook", "tiktok")
            self.assertEqual(self.rodar(), [])
        self.assertEqual((len(self.no_ar("facebook")), len(self.no_ar("tiktok"))), (1, 1))
        self.assertEqual(self.mundo.subidas["v0"]["bytes"], VIDEO)

    def test_fim_da_subida_sem_resposta_sobe_de_novo_e_publica_uma_vez(self):
        self.ligar("tiktok")
        self.mundo.falhas["tus_patch"] = ["cai depois"]
        self.por("tiktok")
        self.rodar()
        self.assertEqual((self.no_ar("tiktok"), self.posts()["tiktok"]["estado"]), ([], "aprovado"))
        self.rodar(5)
        self.assertEqual(len(self.no_ar("tiktok")), 1)

    def test_passou_do_horario_avisa_e_pede_novo_sim(self):
        self.por("youtube", "tiktok")
        self.assertEqual(sum("passou 2 h" in aviso for aviso in self.rodar(121)), 2)
        self.ligar("youtube", "tiktok")
        self.rodar(125)
        self.assertEqual((self.tubo.videos, self.mundo.posts), ({}, []))

    def test_espaco_entre_posts_da_mesma_rede(self):
        self.ligar("tiktok")
        self.por("tiktok")
        self.por("tiktok", video=VIDEO + b"x", escrito=OUTRO_TEXTO)
        self.rodar()
        self.rodar(5)
        self.assertEqual(len(self.no_ar("tiktok")), 1)
        self.rodar(30)
        self.assertEqual(len(self.no_ar("tiktok")), 2)

    def test_acesso_caido_avisa_uma_vez_por_dia_antes_de_haver_post(self):
        self.ligar("tiktok", "facebook")
        self.mundo.canais[1]["isDisconnected"] = True
        acesso.gravar(self.segredos / "pagina.json", {"pagina": redes_falsas.PAGINA, "token": redes_falsas.TOKEN, "vence_em": "2027-01-20"})
        avisos = "\n".join(self.rodar())
        self.assertIn("tiktok: o acesso precisa de atenção (a ligação caiu", avisos)
        self.assertIn("vence em 2027-01-20", avisos)
        self.assertEqual(self.rodar(5), [])
        self.assertEqual(len(self.rodar(24 * 60)), 2)

    def test_chave_do_buffer_avisa_dez_dias_antes_de_vencer(self):
        for faltam, avisa in ((11, False), (10, True)):
            vence = (AGORA + timedelta(days=faltam)).date().isoformat()
            acesso.gravar(self.segredos / "chave.json", {"chave": redes_falsas.CHAVE, "vence_em": vence})
            self.assertEqual(self.redes["tiktok"].acesso(AGORA), f"o acesso vence em {vence}" if avisa else "")

    def test_duvida_numa_rede_nao_segura_as_outras_nem_o_x(self):
        self.ligar("facebook", "tiktok")
        self.mundo.falhas["reel_finish"] = ["cai"]
        self.por("facebook", "tiktok")
        self.rodar()
        self.rodar(5)
        self.assertEqual({r: p["estado"] for r, p in self.posts().items()}, {"facebook": "duvida", "tiktok": "publicado"})
        estado = fila.ler(self.pasta)
        self.assertEqual(fila.com(estado, "duvida", "publicado"), [])
        self.assertEqual(publicar.Rodada(estado, self.pasta, AGORA, {}).saidas(), [])

    def test_video_inteiro_do_youtube_sai_pelo_pacote(self):
        self.ligar("youtube")
        dados = {"video": "v.mp4", "titulo": "Long one", "descricao": "d.txt", "miniatura": "m.png", "legenda": "l.srt"}
        dados |= {"canal": youtube_falso.CANAL, "privacidade": "unlisted", "para_criancas": False, "duracao_s": 2.5}
        srt = "1\n00:00:00,000 --> 00:00:02,000\nHi\n"
        for nome, corpo in {"v.mp4": VIDEO, "d.txt": b"All of it.", "m.png": b"\x89PNG1", "l.srt": srt.encode(), "p.json": json.dumps(dados).encode()}.items():
            (self.raiz / nome).write_bytes(corpo)
        pedido = {"origem": "aberta", "quando": AGORA.isoformat(), "pacote": str(self.raiz / "p.json"), "redes": {"youtube": {}}}
        with mock.patch.object(pacotes, "problemas", return_value=[]):
            numero = self.mexer(lambda e: item.incluir(e, pedido, self.pasta, AGORA))[0]["item"]
            self.votar(f"{numero}: Aprovar")
            self.assertEqual(self.rodar(), [])
        self.assertEqual(self.no_ar("youtube"), ["All of it."])
        self.assertTrue(self.tubo.videos["video1"]["contentDetails"]["hasCustomThumbnail"])


class DuranteASubida(ComRedes):
    def subir_e(self, rede, acao):
        original, feito = self.redes[rede].subir, []

        def subir(*dados):
            midia = original(*dados)
            linha = threading.Thread(target=acao)
            linha.start()
            linha.join(3)
            feito.append(not linha.is_alive())
            return midia

        with mock.patch.object(self.redes[rede], "subir", subir):
            self.rodar()
        self.assertEqual(feito, [True], "a fila ficou presa esperando a subida")

    def conferir(self, nome, mudar):
        for rede in item.REDES:
            with self.subTest(f"{nome} em {rede}"):
                self.ligar(rede)
                numero = self.por(rede)
                self.subir_e(rede, lambda numero=numero, rede=rede: mudar(numero, rede))
                self.assertEqual(self.no_ar(rede), [])

    def test_o_nao_do_dono_segura(self):
        self.conferir("não", lambda numero, _: self.votar(f"{numero}: Não"))
        self.rodar(5)
        self.assertEqual([self.no_ar(rede) for rede in item.REDES], [[]] * 5)

    def test_parar_a_rede_segura(self):
        self.conferir("parado", lambda _, rede: (self.pasta / f"PARADO-{rede}").touch())

    def test_desligar_a_rede_segura(self):
        self.conferir("desligado", lambda _, rede: (self.pasta / f"LIGADO-{rede}").unlink())

    def test_trocar_o_video_segura(self):
        def trocar(numero, rede):
            post = next(p for p in fila.ler(self.pasta)["posts"] if p["id"] == f"{numero}-{rede}")
            os.truncate(item.arquivo(post, self.pasta), 100)

        self.conferir("vídeo trocado", trocar)

    def test_mudar_o_texto_ou_o_horario_segura(self):
        def mudar(numero, _):
            self.mexer(lambda e: [p.update(partes=["other"]) for p in item.do_item(e, numero)])

        self.conferir("texto trocado", mudar)

    def test_ja_saiu_a_mao_segura(self):
        def a_mao(numero, rede):
            linha = {"quando": AGORA.isoformat(), "rede": rede, "conta": "a", "peca": None, "chave": "no gravity, no sink. #space", "id": "m", "link": "l"}
            with open(self.pasta / saiu.ARQUIVO, "a", encoding="utf-8") as arquivo:
                arquivo.write(json.dumps(linha) + "\n")

        self.conferir("à mão", a_mao)

    def test_parar_tudo_segura(self):
        self.ligar("youtube")
        self.por("youtube")
        self.subir_e("youtube", (self.pasta / "PARAR").touch)
        self.assertEqual(self.no_ar("youtube"), [])


class OItem(ComRedes):
    def test_so_a_fila_muda_a_privacidade_do_video(self):
        fila_api, alvo = ApiDaFila(None), "https://youtube.googleapis.com/youtube/v3/videos?part=status"
        fila_api.conferir_destino("PUT", alvo)
        for api, metodo, url in ((Api(None), "PUT", alvo), (fila_api, "PUT", alvo + "&id=1"), (fila_api, "DELETE", alvo)):
            with self.subTest(api=type(api).__name__, metodo=metodo, url=url), self.assertRaises(ErroDeEnvio):
                api.conferir_destino(metodo, url)

    def test_youtube_precisa_das_duas_chaves(self):
        self.ligar("youtube")
        with mock.patch.object(uso, "ligado", return_value=False):
            self.assertFalse(redes.ligada(self.pasta, "youtube"))
        self.assertTrue(redes.ligada(self.pasta, "youtube"))

    def test_o_voto_antigo_nao_vale_e_o_nao_recusa_todas(self):
        numero = self.por("tiktok", "linkedin")
        self.votar(f"{numero}#2: Não")
        self.assertEqual({p["estado"] for p in self.posts().values()}, {"recusado"})
        outro = self.por("instagram", quando=AGORA + MINUTO)
        self.assertIn("pedido antigo", self.votar(f"{outro}: Aprovar")[0])

    def test_o_voto_do_x_continua_indo_para_o_x(self):
        self.assertIn("não há post 01-01-aaaaaaaa", self.votar("01-01-aaaaaaaa: Aprovar")[0])

    def test_do_corte_ate_o_item(self):
        saida = self.raiz / "saida"
        (saida / "textos").mkdir(parents=True)
        (saida / "corte-1.mp4").write_bytes(VIDEO)
        for nome in ("shorts", "tiktok", "instagram"):
            titulo = "Um #Shorts\n\n" if nome == "shorts" else ""
            blocos = [f"=== corte-{n}.mp4 ===\n\n{titulo}texto {n} de {nome}" for n in (1, 2)]
            (saida / "textos" / f"{nome}.txt").write_text("\n\n\n".join(blocos) + "\n")
        cortes = [{"nome": "corte-1", "textos_revisados": True}, {"nome": "corte-2", "textos_revisados": False}]
        (saida / "escolha.json").write_text(json.dumps({"cortes": cortes}))
        pedido = item.do_corte(saida, "corte-1", AGORA.isoformat(), ("youtube", "facebook", "tiktok"))
        self.assertEqual(pedido["redes"], {
            "youtube": {"titulo": "Um #Shorts", "texto": "texto 1 de shorts"},
            "facebook": {"texto": "Um\n\ntexto 1 de shorts"}, "tiktok": {"texto": "texto 1 de tiktok"},
        })
        self.assertEqual(len(self.mexer(lambda e: item.incluir(e, pedido, self.pasta, AGORA))), 3)
        with self.assertRaisesRegex(ValueError, "não foram revisados"):
            item.do_corte(saida, "corte-2", AGORA.isoformat(), ("tiktok",))


if __name__ == "__main__":
    unittest.main()
