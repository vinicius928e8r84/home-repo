import json
import threading
import time
import urllib.error
import urllib.request
from datetime import timedelta
from unittest import mock

from scripts.posts_x import api, dono, fila, item, pacote, pacote_exemplo, pacote_tela, publicar, test_redes
from scripts.posts_x.revisar import Recusa
from scripts.posts_x.x_falso import XFalso
from scripts.video.publicar import pacote as pacotes

AGORA, MINUTO = test_redes.AGORA, test_redes.MINUTO


class ComPacote(test_redes.ComRedes):
    def por_do_x(self, quando=AGORA, partes=("I tested it",)):
        pedido = {"origem": "aberta", "quando": quando.isoformat(), "partes": list(partes), "anexo": str(pacote_tela.TELAS / "exemplo.png")}
        return self.mexer(lambda e: fila.incluir(e, pedido, self.pasta, AGORA - 60 * MINUTO))["id"]

    def na_tela(self, agora=AGORA):
        return {i["rede"]: i for i in pacote.montar(self.pasta, agora)["itens"]}

    def toque(self, *redes, agora=AGORA):
        tela = self.na_tela(agora)
        return [{campo: tela[rede][campo] for campo in ("id", "visto", "situacao")} for rede in redes]

    def mudar_estado(self, rede, estado):
        self.mexer(lambda e: next(p for p in e["posts"] if fila.rede_de(p) == rede).update(estado=estado))

    def estados(self):
        return {fila.rede_de(p): p["estado"] for p in fila.ler(self.pasta)["posts"]}

    def recusa(self, trecho, tocados, agora=AGORA):
        antes = fila.ler(self.pasta)
        with self.assertRaisesRegex(Recusa, trecho):
            pacote.aprovar(self.pasta, tocados, agora)
        self.assertEqual(fila.ler(self.pasta), antes)


class Regras(ComPacote):
    def test_aprovar_tudo_publica_nos_falsos_o_que_a_tela_mostrou_uma_vez(self):
        x = XFalso()
        self.addCleanup(x.fechar)
        self.ligar("api", *item.REDES)
        self.por(*item.REDES, sim=False)
        self.por_do_x()
        tela = self.na_tela()
        self.assertEqual({i["situacao"] for i in tela.values()}, {"ja"})
        toques = self.toque(*tela)
        self.assertEqual(len(pacote.aprovar(self.pasta, toques, AGORA)), 6)
        self.assertEqual(pacote.aprovar(self.pasta, toques, AGORA), [])
        x.agora = AGORA
        caminho = api.Api(lambda: ("42", {}), x.base, (self.pasta / "PARAR").exists)
        for minutos in (0, 5, 60):
            self.rodar(minutos)
            publicar.rodar(self.pasta, AGORA + minutos * MINUTO, {"api": caminho})
        self.assertEqual([corpo["text"] for corpo in x.postados()], tela["x"]["partes"])
        for rede in item.REDES:
            self.assertEqual(self.no_ar(rede), tela[rede]["partes"])

    def test_item_do_formato_antigo_nao_impede_a_tela_de_abrir(self):
        self.por("tiktok", sim=False)
        velho = {"id": "25-12-aaaaaaaa", "quando": AGORA.isoformat(), "partes": ["old"], "estado": "rascunho", "itens": []}
        self.mexer(lambda e: e["posts"].append(velho))
        self.assertEqual(list(self.na_tela()), ["tiktok"])
        self.assertEqual(len(pacote.aprovar(self.pasta, self.toque("tiktok"), AGORA)), 1)

    def test_um_botao_aprova_so_aquela_rede(self):
        self.por("facebook", "tiktok", sim=False)
        pacote.aprovar(self.pasta, self.toque("tiktok"), AGORA)
        self.assertEqual(self.estados(), {"facebook": "rascunho", "tiktok": "aprovado"})

    def test_mudou_depois_que_a_tela_abriu_nao_aprova_nenhum(self):
        mudancas = {
            "texto": lambda e: e["posts"][1].update(partes=["outro"]),
            "hora": lambda e: e["posts"][1].update(quando=(AGORA + 90 * MINUTO).isoformat()),
            "video": lambda e: item.arquivo(e["posts"][1], self.pasta).write_bytes(test_redes.VIDEO + b"x"),
        }
        self.por("facebook", "tiktok", quando=AGORA + 60 * MINUTO, sim=False)
        for nome, mudar in mudancas.items():
            with self.subTest(nome):
                toques = self.toque("facebook", "tiktok")
                self.mexer(mudar)
                self.recusa("mudou depois que a tela abriu", toques)

    def test_marcado_que_virou_ja_pede_nova_conferencia(self):
        self.ligar("tiktok")
        self.por("tiktok", quando=AGORA + 10 * MINUTO, sim=False)
        toques = self.toque("tiktok")
        self.assertEqual(toques[0]["situacao"], "marcado")
        self.recusa("sai já ou depois", toques, AGORA + 11 * MINUTO)

    def test_rede_ligada_depois_de_aberta_pede_nova_conferencia(self):
        self.por("tiktok", sim=False)
        toques = self.toque("tiktok")
        self.assertEqual(toques[0]["situacao"], "desligada")
        self.ligar("tiktok")
        self.recusa("sai já ou depois", toques)

    def test_parar_mostra_que_nada_sai(self):
        self.ligar("tiktok")
        self.por("tiktok", sim=False)
        (self.pasta / "PARAR").touch()
        self.assertEqual((self.na_tela()["tiktok"]["situacao"], pacote.montar(self.pasta, AGORA)["parado"]), ("desligada", True))

    def test_desfazer_segura_e_depois_de_sair_nao_desfaz(self):
        self.ligar("tiktok")
        self.por("tiktok", sim=False)
        [toque] = self.toque("tiktok")
        pacote.aprovar(self.pasta, [toque], AGORA)
        pacote.desfazer(self.pasta, [toque["id"]])
        self.rodar()
        self.assertEqual(self.no_ar("tiktok"), [])
        pacote.aprovar(self.pasta, self.toque("tiktok"), AGORA)
        self.rodar()
        self.assertEqual(len(self.no_ar("tiktok")), 1)
        with self.assertRaises(Recusa):
            pacote.desfazer(self.pasta, [toque["id"]])

    def em_cada_rede(self, passo):
        for rede in ("x", *item.REDES):
            with self.subTest(rede):
                self.setUp()
                self.ligar(*item.REDES)
                self.por(*item.REDES, sim=False)
                self.por_do_x()
                passo(rede)

    def nada_no_ar(self):
        self.rodar()
        return not any(self.no_ar(rede) for rede in item.REDES)

    def test_sim_antigo_depois_do_desfazer_nao_vale(self):
        def passo(rede):
            antigo = self.toque(rede)
            pacote.aprovar(self.pasta, antigo, AGORA)
            pacote.desfazer(self.pasta, [antigo[0]["id"]])
            self.recusa("mudou depois que a tela abriu", antigo)
            self.assertTrue(self.nada_no_ar())
            self.assertEqual(len(pacote.aprovar(self.pasta, self.toque(rede), AGORA)), 1)

        self.em_cada_rede(passo)

    def test_sim_que_chega_depois_do_proprio_desfazer_nao_vale(self):
        def passo(rede):
            atrasado = self.toque(rede)
            pacote.desfazer(self.pasta, [atrasado[0]["id"]])
            self.recusa("mudou depois que a tela abriu", atrasado)

        self.em_cada_rede(passo)

    def test_sim_antigo_nao_solta_o_que_parou(self):
        self.por("tiktok", sim=False)
        antigo = self.toque("tiktok")
        pacote.aprovar(self.pasta, antigo, AGORA)
        self.mexer(lambda e: fila._reprovar(e["posts"][0]) or e["posts"][0].update(estado="parado"))
        self.recusa("mudou depois que a tela abriu", antigo)
        self.assertEqual(len(pacote.aprovar(self.pasta, self.toque("tiktok"), AGORA)), 1)

    def test_desfazer_tudo_segura_os_que_nao_sairam_e_diz_qual_saiu(self):
        def passo(saiu):
            toques = self.toque("x", *item.REDES)
            pacote.aprovar(self.pasta, toques, AGORA)
            for estado, motivo in (("enviando", "está saindo"), ("publicado", "já saiu")):
                self.mudar_estado(saiu, estado)
                desfeitos, ficaram = pacote.desfazer(self.pasta, [t["id"] for t in toques])
                self.assertEqual((len(desfeitos), ficaram), (5, [f"{pacote.NOMES[saiu]} {motivo}"]))
                self.assertEqual(self.estados(), dict.fromkeys(self.estados(), "rascunho") | {saiu: estado})
            self.assertTrue(self.nada_no_ar())

        self.em_cada_rede(passo)

    def test_desfazer_tudo_depois_de_uma_publicar_de_verdade_no_falso(self):
        for rede in item.REDES:
            with self.subTest(rede):
                self.setUp()
                self.ligar(rede)
                self.por(*item.REDES, sim=False)
                toques = self.toque(*item.REDES)
                pacote.aprovar(self.pasta, toques, AGORA)
                self.rodar()
                self.assertEqual(len(self.no_ar(rede)), 1)
                desfeitos, ficaram = pacote.desfazer(self.pasta, [t["id"] for t in toques])
                self.assertEqual((len(desfeitos), len(ficaram)), (4, 1))
                self.ligar(*item.REDES)
                self.rodar(5)
                self.assertEqual([len(self.no_ar(r)) for r in item.REDES], [int(r == rede) for r in item.REDES])

    def test_x_com_link_ou_dentro_do_app_nao_e_aprovado_aqui(self):
        self.por_do_x(partes=("see https://a.com",))
        self.assertIn("link", self.na_tela()["x"]["problema"])
        self.recusa("link", self.toque("x"))
        self.mexer(lambda e: e["posts"][0].update(revisao="a"))
        self.assertEqual(self.na_tela(), {})

    def test_pacote_do_video_longo_mostra_o_de_agora(self):
        sem_problema = mock.patch.object(pacotes, "problemas", return_value=[])
        sem_problema.start()
        self.addCleanup(sem_problema.stop)
        raiz = self.raiz / "exemplo"
        raiz.mkdir()
        pasta = pacote_exemplo.montar(raiz, AGORA)
        longo = [i for i in pacote.montar(pasta, AGORA)["itens"] if i["legenda"]][0]
        self.assertEqual((longo["titulo"], longo["partes"]), (pacote_exemplo.LONGO["titulo"], [pacote_exemplo.LONGO["descricao"]]))
        (raiz / "d.txt").write_text("New text")
        toque = [{campo: longo[campo] for campo in ("id", "visto", "situacao")}]
        with self.assertRaisesRegex(Recusa, "mudou"):
            pacote.aprovar(pasta, toque, AGORA)
        novo = [i for i in pacote.montar(pasta, AGORA)["itens"] if i["legenda"]][0]
        self.assertEqual(novo["partes"], ["New text"])
        self.assertEqual(pacote.aprovar(pasta, [{c: novo[c] for c in toque[0]}], AGORA), [novo["id"]])


class Servidor(ComPacote):
    def setUp(self):
        super().setUp()
        self.servidor = pacote_tela.servidor(self.pasta, 0)
        self.avisos = []
        self.servidor.avisar = self.avisos.append
        threading.Thread(target=self.servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.base = f"http://127.0.0.1:{self.servidor.server_port}/pacote/"

    def esperar_avisos(self, quantos):
        prazo = time.monotonic() + 10
        while len(self.avisos) < quantos and time.monotonic() < prazo:
            time.sleep(0.01)
        self.assertEqual(len(self.avisos), quantos)

    def pedir(self, caminho, corpo=None, **cabecalhos):
        dados = None if corpo is None else json.dumps(corpo).encode()
        pedido = urllib.request.Request(self.base + caminho, dados, {n.replace("_", "-"): v for n, v in cabecalhos.items()})
        try:
            with urllib.request.urlopen(pedido, timeout=10) as resposta:
                return resposta.status, resposta.read()
        except urllib.error.HTTPError as erro:
            with erro:
                return erro.code, erro.read()

    def test_so_aprova_com_o_cabecalho_e_so_do_dono_nos_dados_reais(self):
        self.por("tiktok", quando=AGORA + timedelta(days=9000), sim=False)
        toques = {"itens": self.toque("tiktok")}
        self.assertEqual(self.pedir("aprovar", toques)[0], 403)
        self.servidor.real = True
        with mock.patch.object(dono, "e_o_dono", return_value=False):
            self.assertEqual(self.pedir("aprovar", toques, X_Na_Mao="1")[0], 403)
        self.assertEqual((self.estados(), self.avisos), ({"tiktok": "rascunho"}, []))
        with mock.patch.object(dono, "e_o_dono", return_value=True):
            self.assertEqual(self.pedir("aprovar", toques, X_Na_Mao="1")[0], 200)
            self.esperar_avisos(1)
            self.assertEqual(self.pedir("aprovar", toques, X_Na_Mao="1"), (200, b'{"mexidos": [], "ficaram": []}'))
        self.esperar_avisos(1)
        self.assertEqual(self.estados(), {"tiktok": "aprovado"})

    def test_desfazer_diz_o_que_ficou(self):
        self.por("tiktok", "facebook", quando=AGORA + timedelta(days=9000), sim=False)
        toques = self.toque("tiktok", "facebook")
        self.pedir("aprovar", {"itens": toques}, X_Na_Mao="1")
        self.mudar_estado("tiktok", "publicado")
        codigo, corpo = self.pedir("desfazer", {"itens": [t["id"] for t in toques]}, X_Na_Mao="1")
        self.assertEqual((codigo, json.loads(corpo)), (200, {"mexidos": [toques[1]["id"]], "ficaram": ["TikTok já saiu"]}))
        self.esperar_avisos(2)
        self.assertIn("não deu para desfazer: TikTok já saiu", self.avisos[-1])

    def test_pedido_estranho_e_recusado(self):
        for corpo in ({}, [], {"itens": []}, {"itens": ["a"]}, {"itens": [{"id": "a"}]}, {"itens": 1}):
            for acao in ("aprovar", "desfazer"):
                with self.subTest(corpo=corpo, acao=acao):
                    self.assertIn(self.pedir(acao, corpo, X_Na_Mao="1")[0], (400, 409))
        for caminho in ("../fila.json", "midia/x/anexo", "midia/../anexo", "nada.js"):
            self.assertEqual(self.pedir(caminho)[0], 404)

    def test_video_vai_em_pedacos(self):
        self.por("tiktok", sim=False)
        endereco = f"midia/{self.na_tela()['tiktok']['id']}/anexo"
        video = test_redes.VIDEO
        self.assertEqual(self.pedir(endereco), (200, video))
        self.assertEqual(self.pedir(endereco, Range="bytes=0-1"), (206, video[:2]))
        self.assertEqual(self.pedir(endereco, Range="bytes=100-"), (206, video[100:]))
        self.assertEqual(self.pedir(endereco, Range="bytes=-7"), (206, video[-7:]))
        self.assertEqual(self.pedir(endereco, Range=f"bytes={len(video)}-")[0], 416)
