import contextlib
import io
import json
from unittest import mock

from scripts.video.publicar import acesso, envio, pacote, test_envio, unico, uso
from scripts.video.publicar.api import ErroDeEnvio, FalhaPassageira

VIDEOS = test_envio.VIDEOS


class ComSim(test_envio.ComServidor):
    def setUp(self):
        super().setUp()
        self.respostas = self.pasta / "respostas.jsonl"
        self.respostas.write_text("")
        self.posts = self.pasta / "posts"
        self.posts.mkdir()
        self.duracao = "PT15M55S"
        original = self.mundo.criar_video

        def criar(sessao):
            video = original(sessao)
            self.mundo.videos[video]["contentDetails"]["duration"] = self.duracao
            return video

        self.mundo.criar_video = criar
        trocas = {"PASTA": self.pasta / "unico", "RESPOSTAS": self.respostas, "POSTS": self.posts}
        for nome, valor in trocas.items():
            alvo = mock.patch.object(unico, nome, valor)
            alvo.start()
            self.addCleanup(alvo.stop)
        dados = json.loads((self.pasta / "pacote.json").read_text())
        (self.pasta / "pacote.json").write_text(json.dumps({**dados, "duracao_s": 955.2}))
        self.codigo = unico.congelar(self.pasta / "pacote.json")
        self.guardada = unico.PASTA / self.codigo
        self.feita = unico.pergunta(pacote.ler(self.guardada / "pacote.json"), self.codigo)

    def linha(self, **mudancas):
        base = {"id": unico.id_da_pergunta(self.feita), "tipo": "resposta", "resposta": unico.SIM, "aprovou": self.feita["efeito"]}
        with open(self.respostas, "a", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps({**base, **mudancas}, ensure_ascii=False) + "\n")

    def api(self):
        return unico.ApiComSim(acesso.Credencial(self.pasta, self.base + "/token"), self.base, self.esperas.append)

    def enviar(self):
        return unico.enviar(self.codigo, self.api(), self.pasta)

    def mudar(self, nome, conteudo):
        (self.guardada / nome).chmod(0o600)
        (self.guardada / nome).write_bytes(conteudo)

    def no_pedaco(self, posicao, acao):
        original = envio.mandar_pedaco

        def mandar(api, diario, arquivo, faixa):
            if faixa[0] == posicao:
                acao()
            return original(api, diario, arquivo, faixa)

        return mock.patch.object(envio, "mandar_pedaco", mandar)


class Sim(ComSim):
    def nada_subiu(self, trecho):
        self.recusa(trecho)
        self.assertEqual(self.mundo.pedidos, [])

    def test_com_o_sim_sobe_um_nao_listado_e_rodar_de_novo_nao_repete(self):
        self.linha()
        for _ in range(2):
            self.assertEqual(self.enviar(), ("https://youtu.be/video1", [], []))
        self.assertEqual(len(self.mundo.videos), 1)
        video = self.mundo.videos["video1"]
        self.assertEqual((video["bytes"], video["status"]["privacyStatus"]), (self.conteudo, "unlisted"))

    def test_so_o_sim_exato_desta_pergunta_vale(self):
        ruins = (
            {"id": "outra"}, {"tipo": "nao-sei"}, {"tipo": "desfeita"}, {"resposta": unico.NAO},
            {"resposta": "sim, mas mude a capa", "aprovou": False}, {"aprovou": "outro efeito"},
        )
        self.nada_subiu("falta o sim")
        for ruim in ruins:
            with self.subTest(ruim=ruim):
                self.respostas.write_text("")
                self.linha(**ruim)
                self.nada_subiu("falta o sim")

    def test_sim_desfeito_ou_registro_quebrado_nao_vale(self):
        self.linha()
        self.linha(tipo="desfeita")
        self.nada_subiu("falta o sim")
        self.linha()
        with open(self.respostas, "a", encoding="utf-8") as arquivo:
            arquivo.write('{"id": ')
        self.nada_subiu("não consegui ler as respostas")

    def test_trocar_qualquer_parte_pede_outro_sim(self):
        self.linha()
        dados = json.loads((self.guardada / "pacote.json").read_text())
        novos = {nome: b"outro" for nome in unico.ARQUIVOS.values()}
        novos["pacote.json"] = json.dumps({**dados, "titulo": "Outro"}).encode()
        for nome, conteudo in novos.items():
            with self.subTest(nome=nome):
                antes = (self.guardada / nome).read_bytes()
                self.mudar(nome, conteudo)
                self.nada_subiu("mudou; prepare de novo")
                self.mudar(nome, antes)

    def test_pacote_novo_tem_outro_codigo_e_o_sim_antigo_nao_serve(self):
        self.linha()
        antes = self.codigo
        (self.pasta / "m.png").write_bytes(b"\x89PNGoutra")
        self.codigo = unico.congelar(self.pasta / "pacote.json")
        self.assertNotEqual(self.codigo, antes)
        self.nada_subiu("falta o sim")

    def test_pacote_com_pares_sobe_o_primeiro_e_guarda_o_mesmo_codigo(self):
        caminho = self.pasta / "pacote.json"
        dados = json.loads(caminho.read_text())
        primeiro = {campo: dados[campo] for campo in ("titulo", "miniatura")}
        caminho.write_text(json.dumps({**dados, "pares": [primeiro, {**primeiro, "titulo": "Outro título"}]}))
        self.assertEqual(unico.congelar(caminho), self.codigo)
        self.linha()
        self.assertEqual(self.enviar(), ("https://youtu.be/video1", [], []))
        self.assertEqual(self.mundo.videos["video1"]["snippet"]["title"], dados["titulo"])

    def test_freio_puxado_impede(self):
        self.linha()
        for nome in unico.FREIOS:
            with self.subTest(nome=nome):
                (self.posts / nome).touch()
                self.nada_subiu(nome)
                (self.posts / nome).unlink()

    def test_codigo_que_nao_e_codigo(self):
        self.codigo = "../fora"
        self.nada_subiu("64 letras")


class NoMeio(ComSim):
    def setUp(self):
        super().setUp()
        self.linha()

    def test_sim_desfeito_antes_do_ultimo_pedaco_nao_cria_o_video(self):
        with self.no_pedaco(2000, lambda: self.linha(tipo="desfeita")):
            self.recusa("falta o sim")
        self.assertEqual(self.mundo.videos, {})

    def test_arquivo_trocado_durante_o_envio_nao_cria_o_video(self):
        with self.no_pedaco(2000, lambda: self.mudar("video.mp4", b"z" * len(self.conteudo))):
            self.recusa("mudou durante o envio")
        self.assertEqual(self.mundo.videos, {})

    def test_internet_fora_por_minutos_espera_e_continua_a_mesma_sessao(self):
        def cair():
            if len(self.esperas) == 0:
                self.mundo.falhas += [("PUT", VIDEOS, 503)] * 20

        with self.no_pedaco(1000, cair):
            self.assertEqual(self.enviar(), ("https://youtu.be/video1", [], []))
        self.assertGreaterEqual(self.esperas.count(unico.ESPERA_SEM_INTERNET_S), 3)
        self.assertEqual((len(self.mundo.sessoes), self.mundo.videos["video1"]["bytes"]), (1, self.conteudo))

    def test_internet_que_nao_volta_desiste(self):
        self.mundo.falhas += [("PUT", VIDEOS, 503)] * 40
        with mock.patch.object(unico, "VOLTAS_SEM_INTERNET", 2), self.assertRaises(FalhaPassageira):
            self.enviar()
        self.assertEqual(self.mundo.videos, {})

    def test_resposta_final_perdida_nao_cria_outro(self):
        self.perder_a_ultima_resposta()
        self.assertEqual(self.enviar()[0], "https://youtu.be/video1")
        self.assertEqual(len(self.mundo.videos), 1)

    def test_duracao_diferente_acusa(self):
        self.duracao = "PT15M20S"
        self.assertEqual(self.enviar()[1], ["duração: o YouTube diz 920 s, o pacote pede 955.2 s"])

    def test_duracao_com_hora_e_ausente(self):
        self.assertEqual([unico.segundos_lidos(d) for d in ("PT1H2M3S", "PT40S", None)], [3723, 40, None])


class Comandos(ComSim):
    def rodar(self, *args):
        saida, erro = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            codigo = uso.main(["unico", *args])
        return codigo, saida.getvalue() + erro.getvalue()

    def test_preparar_escreve_a_pergunta_e_pronto_so_le(self):
        codigo, saida = self.rodar("preparar", str(self.pasta / "pacote.json"))
        self.assertEqual((codigo, self.codigo in saida, unico.SIM in saida), (0, True, True))
        self.assertEqual(self.rodar("pronto", self.codigo)[0], 1)
        self.linha()
        self.assertEqual(self.rodar("pronto", self.codigo)[0], 0)
        self.assertEqual(self.mundo.pedidos, [])

    def test_enviar_pelo_comando(self):
        self.linha()
        api = self.api()
        with mock.patch.object(unico, "ApiComSim", lambda _: api), mock.patch.object(unico.enviar, "__defaults__", (self.pasta,)):
            codigo, saida = self.rodar("enviar", self.codigo)
        self.assertEqual((codigo, "tudo lido de volta" in saida), (0, True))

    def test_pacote_reprovado_nao_fica_guardado(self):
        with mock.patch.object(pacote, "problemas", return_value=["ruim"]), self.assertRaises(ErroDeEnvio):
            unico.congelar(self.pasta / "pacote.json")
        self.assertEqual([p.name for p in unico.PASTA.iterdir()], [self.codigo])
