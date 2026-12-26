import json
from datetime import timedelta
from unittest import mock

from scripts.posts_x import fila, item, pacote, pacote_tela, test_redes, youtube, youtube_exemplo
from scripts.posts_x.revisar import Recusa
from scripts.video.publicar import pacote as pacotes
from scripts.video.publicar import youtube_falso
from scripts.video.publicar.envio import ErroDeEnvio

AGORA, MINUTO = test_redes.AGORA, test_redes.MINUTO
VIDEO = (pacote_tela.TELAS / "exemplo.mp4").read_bytes()
NOTA = {"alvo": "par-1", "trecho": "Par 2: a robot", "texto": "Não chama"}


def capa(n, curto):
    return b"\x89PNG\r\n\x1a\n" + bytes([n, curto])


class ComYoutube(test_redes.ComRedes):
    def setUp(self):
        super().setUp()
        self.sem_problema = mock.patch.object(pacotes, "problemas", return_value=[])
        self.sem_problema.start()
        self.addCleanup(self.sem_problema.stop)
        dos_pares = mock.patch.object(pacotes, "problemas_da_miniatura", return_value=[])
        dos_pares.start()
        self.addCleanup(dos_pares.stop)

    def longo(self, **mais):
        return self.incluir(youtube_exemplo.longo(self.raiz / "longo", VIDEO, capa, **mais))

    def curto(self, capas=3):
        return self.incluir(youtube_exemplo.curto(self.raiz / "c.mp4", VIDEO, [capa(n, True) for n in range(capas)]))

    def incluir(self, pedido):
        return youtube_exemplo.incluir(self.pasta, pedido, AGORA, AGORA - 60 * MINUTO)

    def tela(self, numero, agora=AGORA):
        return next(i for i in youtube.montar(self.pasta, agora)["itens"] if i["id"] == numero)

    def toque(self, numero, **mais):
        tela = self.tela(numero)
        return {campo: tela[campo] for campo in ("id", "visto", "situacao")} | mais

    def aprovar(self, numero, par, teste):
        return pacote.aprovar(self.pasta, [self.toque(numero, par=par, teste=teste)], AGORA)

    def post(self, numero):
        return next(p for p in fila.ler(self.pasta)["posts"] if p["id"] == numero)


class Escolha(ComYoutube):
    def test_um_sim_leva_o_par_escolhido_ate_o_canal(self):
        self.ligar("youtube")
        numero = self.longo()
        dados = json.loads((self.raiz / "longo/p.json").read_text())
        (self.raiz / "longo/p.json").write_text(json.dumps(dados | {"canal": youtube_falso.CANAL}))
        self.assertEqual(self.aprovar(numero, 2, [0, 2]), [numero])
        subidas = []
        with mock.patch("scripts.video.publicar.envio.por_miniatura", side_effect=lambda *a, **k: subidas.append(a)):
            for minutos in range(0, 60, 5):
                self.rodar(minutos)
        self.assertEqual([v["snippet"]["title"] for v in self.tubo.videos.values()], [youtube_exemplo.TITULOS[2]])
        usado = next(a for a in subidas[0] if isinstance(a, pacotes.Pacote))
        self.assertEqual(usado.arquivo("miniatura").name, "capa-2.png")

    def test_a_escolha_faz_parte_do_que_foi_aprovado(self):
        numero = self.longo()
        self.aprovar(numero, 1, [0, 1])
        post = self.post(numero)
        self.assertEqual((post["escolha"], post["titulo"]), ({"par": 1, "teste": [0, 1]}, youtube_exemplo.TITULOS[1]))
        self.assertEqual(post["selo"], item.selo(post, self.pasta))
        self.assertNotEqual(post["selo"], item.selo(post | {"escolha": {"par": 1, "teste": [1]}}, self.pasta))
        self.assertEqual(self.tela(numero)["estado"], "marcado")

    def test_trocar_a_capa_de_qualquer_par_derruba_o_sim(self):
        numero = self.longo()
        toque = self.toque(numero, par=0, teste=[0, 1, 2])
        (self.raiz / "longo/capa-2.png").write_bytes(capa(9, False))
        with self.assertRaisesRegex(Recusa, "mudou"):
            pacote.aprovar(self.pasta, [toque], AGORA)

    def test_toque_repetido_vale_um_e_outra_escolha_e_recusada(self):
        numero = self.longo()
        toque = self.toque(numero, par=1, teste=[1])
        self.assertEqual(pacote.aprovar(self.pasta, [toque], AGORA), [numero])
        self.assertEqual(pacote.aprovar(self.pasta, [toque], AGORA), [])
        with self.assertRaisesRegex(Recusa, "outra escolha"):
            pacote.aprovar(self.pasta, [toque | {"par": 0, "teste": [0]}], AGORA)
        self.assertEqual(self.post(numero)["escolha"]["par"], 1)

    def votado(self, **mais):
        capas = [capa(n, True) for n in range(3)]
        return self.incluir(youtube_exemplo.curto(self.raiz / "c.mp4", VIDEO, capas) | mais)

    def test_a_capa_votada_abre_marcada_e_nao_aprova(self):
        numero = self.votado(capa_votada=1)
        tela = self.tela(numero)
        self.assertEqual((tela["estado"], tela["escolha"]), ("decidir", {"par": 1, "teste": [1]}))
        self.assertEqual(self.post(numero)["estado"], "rascunho")
        self.assertNotIn("escolha", self.post(numero))

    def test_a_capa_votada_continua_marcada_se_o_conteudo_mudar(self):
        numero = self.votado(capa_votada=1)
        self.aprovar(numero, 2, [2])
        estado = fila.ler(self.pasta)
        post = next(p for p in estado["posts"] if p["id"] == numero)
        item.mostrar_de_novo(post, self.pasta)
        fila.gravar(estado, self.pasta)
        self.assertNotIn("escolha", self.post(numero))
        self.assertEqual(self.tela(numero)["escolha"], {"par": 1, "teste": [1]})

    def test_capa_votada_que_nao_esta_na_lista_e_recusada(self):
        for torta in (3, -1, True, "1", None):
            with self.subTest(torta), self.assertRaisesRegex(ValueError, "capa_votada"):
                self.votado(capa_votada=torta)

    def test_escolha_que_nao_existe_e_recusada(self):
        numero = self.longo()
        for par, teste in ((3, [3]), (-1, [-1]), (0, [1]), (0, []), (0, [0, 0]), (True, [True]), ("0", ["0"]), (0, "0")):
            with self.subTest(par=par, teste=teste), self.assertRaises(Recusa):
                self.aprovar(numero, par, teste)
        self.assertEqual(self.post(numero)["estado"], "rascunho")

    def test_short_escolhe_uma_capa_e_nao_tem_teste(self):
        numero = self.curto()
        with self.assertRaises(Recusa):
            self.aprovar(numero, 0, [0, 1])
        self.aprovar(numero, 2, [2])
        self.assertEqual(self.post(numero)["titulo"], youtube_exemplo.CURTO["titulo"])
        self.assertIn("capa 3, falta pôr à mão", youtube.recado(self.pasta, [numero], "aprovar"))

    def test_quem_ja_subiu_nao_troca_de_par(self):
        numero = self.longo()
        self.mexer(lambda e: e["posts"][0].update(midia="abc"))
        with self.assertRaisesRegex(Recusa, "já subiu com o par 1"):
            self.aprovar(numero, 1, [1])
        self.assertEqual(self.aprovar(numero, 0, [0]), [numero])

    def test_desfazer_guarda_a_escolha_e_pede_outro_sim(self):
        numero = self.longo()
        self.aprovar(numero, 1, [0, 1])
        pacote.desfazer(self.pasta, [numero])
        tela = self.tela(numero)
        self.assertEqual((tela["estado"], tela["escolha"]), ("decidir", {"par": 1, "teste": [0, 1]}))

    def test_pacote_sem_pares_e_corte_sem_capa_seguem_como_antes(self):
        numero = self.curto(0)
        self.assertEqual(self.tela(numero)["pares"], [])
        self.assertEqual(pacote.aprovar(self.pasta, [self.toque(numero)], AGORA), [numero])
        self.assertNotIn("escolha", self.post(numero))

    def test_pares_errados_nao_abrem(self):
        self.longo()
        arquivo = self.raiz / "longo/p.json"
        certo = json.loads(arquivo.read_text())
        for pares in ([], certo["pares"] * 2, certo["pares"][1:], [{"titulo": "a"}], "x"):
            arquivo.write_text(json.dumps(certo | {"pares": pares}))
            with self.subTest(pares=pares), self.assertRaises(ErroDeEnvio):
                pacotes.ler(arquivo)


class Notas(ComYoutube):
    def anotar(self, numero, *notas):
        return youtube.agir(self.pasta, "anotar", [self.toque(numero, notas=list(notas))])

    def test_nota_tira_da_agenda_e_so_volta_refeito(self):
        numero = self.longo()
        self.aprovar(numero, 0, [0])
        self.anotar(numero, NOTA)
        tela = self.tela(numero)
        self.assertEqual((tela["estado"], tela["notas"], self.post(numero)["estado"]), ("mudando", [NOTA], "rascunho"))
        with self.assertRaisesRegex(Recusa, "ainda não voltaram"):
            self.aprovar(numero, 0, [0])
        self.assertIn("nota: Não chama", youtube.recado(self.pasta, [numero], "anotar"))
        (self.raiz / "longo/capa-1.png").write_bytes(capa(9, False))
        self.assertEqual(self.tela(numero)["estado"], "decidir")
        self.assertEqual(self.aprovar(numero, 0, [0]), [numero])

    def test_desistir_das_notas_devolve(self):
        numero = self.longo()
        self.anotar(numero, NOTA)
        youtube.agir(self.pasta, "trazer", [{"id": numero}])
        self.assertEqual(self.tela(numero)["estado"], "decidir")

    def test_recusar_e_trazer_de_volta(self):
        numero = self.curto()
        toque = self.toque(numero)
        youtube.agir(self.pasta, "recusar", [toque])
        self.assertEqual(self.tela(numero)["estado"], "recusado")
        with self.assertRaises(Recusa):
            youtube.agir(self.pasta, "recusar", [toque])
        youtube.agir(self.pasta, "trazer", [{"id": numero}])
        self.assertEqual(self.tela(numero)["estado"], "decidir")

    def test_pagina_velha_e_pedido_torto_sao_recusados(self):
        numero = self.longo()
        velho = self.toque(numero, notas=[NOTA])
        (self.raiz / "longo/d.txt").write_text(youtube_exemplo.DESCRICAO + " More.")
        with self.assertRaisesRegex(Recusa, "mudou"):
            youtube.agir(self.pasta, "anotar", [velho])
        for itens in (None, [], [1], [{"id": "z"}], [self.toque(numero, notas=[])], [self.toque(numero, notas=[{"texto": " "}])]):
            with self.subTest(itens=itens), self.assertRaises(Recusa):
                youtube.agir(self.pasta, "anotar", itens)

    def test_o_que_ja_saiu_nao_se_mexe_e_some_depois_de_14_dias(self):
        numero = self.longo()
        self.mexer(lambda e: e["posts"][0].update(estado="publicado", links=["https://youtu.be/x"]))
        self.assertEqual((self.tela(numero)["estado"], self.tela(numero)["link"]), ("saiu", "https://youtu.be/x"))
        for acao in ("anotar", "recusar", "trazer"):
            with self.subTest(acao), self.assertRaises(Recusa):
                youtube.agir(self.pasta, acao, [self.toque(numero, notas=[NOTA])])
        self.assertEqual(youtube.montar(self.pasta, AGORA + timedelta(days=15))["itens"], [])


class Conteudo(ComYoutube):
    def test_a_tela_traz_falas_capitulos_pares_e_capas(self):
        numero = self.longo()
        tela = self.tela(numero)
        self.assertEqual(tela["falas"], [[a, b] for a, b in youtube_exemplo.FALAS])
        self.assertEqual([nome for _, nome in tela["capitulos"]], ["The dry balcony", "Building the robot", "One month later"])
        self.assertEqual(tela["pares"], list(youtube_exemplo.TITULOS))
        self.assertEqual(youtube.arquivo(self.pasta, numero, "capa-1").read_bytes(), capa(1, False))
        self.assertEqual(youtube.arquivo(self.pasta, self.curto(), "capa-2").read_bytes(), capa(2, True))
        for nome in ("capa-3", "capa-9", "p.json", "../p.json", "capa--1"):
            self.assertIsNone(youtube.arquivo(self.pasta, numero, nome))
