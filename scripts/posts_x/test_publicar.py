import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

from scripts.posts_x import agenda, api, fila, publicar
from scripts.posts_x.x_falso import XFalso

AGORA = datetime(2026, 1, 11, 12, 5, tzinfo=timezone.utc)
DEPOIS = AGORA + timedelta(hours=2)


class OutroCaminho:
    nome = "site"

    def __init__(self):
        self.enviados = []

    def publicar(self, parte, imagem=None, resposta_a=None):
        self.enviados.append(parte)
        return f"s{len(self.enviados)}"


class Base(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.raiz = Path(temporaria.name)
        self.pasta = self.raiz / "persona/posts"
        self.pasta.mkdir(parents=True)
        (self.pasta / "LIGADO-api").touch()
        self.x = XFalso()
        self.addCleanup(self.x.fechar)
        self.api = api.Api(lambda: ("42", {}), self.x.base, (self.pasta / "PARAR").exists)
        self.site = OutroCaminho()

    def por(self, *partes, imagem=None, aprovado=True, origem="aberta"):
        estado = fila.ler(self.pasta)
        pedido = {"partes": list(partes), "quando": "2026-01-11T12:00:00", "anexo": imagem, "origem": origem}
        post = fila.incluir(estado, pedido, self.pasta, AGORA)
        if aprovado:
            self.assertEqual(fila.aprovar(post, post["partes"], self.pasta, AGORA - timedelta(hours=1)), "")
        fila.gravar(estado, self.pasta)
        return post["id"]

    def mexer(self, acao):
        estado = fila.ler(self.pasta)
        resposta = acao(estado)
        fila.gravar(estado, self.pasta)
        return resposta

    def rodar(self, agora=AGORA):
        self.x.agora = agora
        return publicar.rodar(self.pasta, agora, {"api": self.api, "site": self.site})

    def retomar(self, numero, agora=DEPOIS, **mais):
        def acao(estado):
            rodada = publicar.Rodada(estado, self.pasta, agora, {"api": self.api})
            return publicar.retomar(rodada, numero, **mais)

        return self.mexer(acao)

    def post(self, numero):
        return fila.achar(fila.ler(self.pasta), numero)

    def png(self, conteudo=b"png aprovado"):
        arquivo = self.raiz / "grafico.png"
        arquivo.write_bytes(conteudo)
        return str(arquivo)


class OQueSai(Base):
    def test_desligado_ou_parado_nao_envia(self):
        self.por("um")
        (self.pasta / "PARAR").touch()
        self.rodar()
        (self.pasta / "PARAR").unlink()
        (self.pasta / "LIGADO-api").unlink()
        self.rodar()
        self.assertEqual(self.x.pedidos, [])

    def test_sai_o_texto_e_a_imagem_aprovados_e_guarda_o_link(self):
        numero = self.por("Um & dois", imagem=self.png())
        self.assertEqual(self.rodar(), [])
        self.assertEqual(self.x.imagens, [sha256(b"png aprovado").hexdigest()])
        self.assertEqual(self.x.postados(), [{"text": "Um & dois", "media": {"media_ids": ["m1"]}}])
        self.assertEqual(self.post(numero)["links"], ["https://x.com/i/web/status/1"])
        self.assertAlmostEqual(fila.ler(self.pasta)["gasto"]["2025-12-20"], 0.02)

    def test_uma_letra_mudada_volta_para_aprovacao(self):
        numero = self.por("um")
        self.mexer(lambda e: fila.achar(e, numero).update(partes=["uma"]))
        self.assertIn("não é o que foi aprovado", self.rodar()[0])
        self.assertEqual((self.x.pedidos, self.post(numero)["estado"]), ([], "rascunho"))

    def test_imagem_trocada_volta_para_aprovacao(self):
        numero = self.por("um", imagem=self.png())
        (self.pasta / "anexos" / self.post(numero)["anexo"]).write_bytes(b"outra")
        self.assertIn("não é o que foi aprovado", self.rodar()[0])
        self.assertEqual(self.x.pedidos, [])

    def test_link_so_com_sim_proprio_e_o_sim_vale_so_para_aquele_texto(self):
        numero = self.por("veja https://exemplo.com/a")
        self.assertIn("sim para o link", self.rodar()[0])
        self.mexer(lambda e: fila.liberar_link(e, numero, self.pasta))
        self.retomar(numero)
        self.assertEqual(self.rodar(DEPOIS), [])
        self.assertAlmostEqual(fila.ler(self.pasta)["gasto"]["2025-12-20"], 0.2)

    def test_resposta_a_outra_pessoa_nao_e_aprovada(self):
        numero = self.por("@fulano concordo", aprovado=False)
        aviso = self.mexer(lambda e: fila.aplicar_votos(e, f"{numero}: Aprovar", self.pasta, AGORA))
        self.assertIn("começa com @", aviso[0])
        self.rodar()
        self.assertEqual(self.x.pedidos, [])

    def test_aprovacao_vencida_nao_sai_sozinha(self):
        numero = self.por("um")
        self.assertIn("novo sim", self.rodar(AGORA + timedelta(hours=25))[0])
        self.assertEqual((self.x.pedidos, self.post(numero)["estado"]), ([], "rascunho"))

    def test_desfazer_antes_de_sair(self):
        numero = self.por("um")
        self.mexer(lambda e: fila.desfazer(e, numero))
        self.rodar()
        self.assertEqual(self.x.pedidos, [])

    def test_30_minutos_entre_posts_somando_os_caminhos(self):
        self.por("um")
        dois = self.por("dois")
        (self.pasta / "LIGADO-site").touch()
        self.mexer(lambda e: fila.escolher_caminho(e, "site", dois))
        self.rodar()
        self.rodar(AGORA + timedelta(minutes=29))
        self.assertEqual(len(self.x.postados()) + len(self.site.enviados), 1)
        self.rodar(AGORA + timedelta(minutes=30))
        self.assertEqual(len(self.x.postados()) + len(self.site.enviados), 2)

    def test_teto_conta_o_coletor(self):
        numero = self.por("um")
        estado = {"liberado": {"2025-12-20": 4990}, "gasto": {}}
        (self.pasta.parent / "bruto").mkdir()
        (self.pasta.parent / "bruto/x-estado.json").write_text(json.dumps(estado))
        self.assertIn("teto", self.rodar()[0])
        self.assertEqual((self.x.pedidos, self.post(numero)["estado"]), ([], "parado"))


class NuncaDuasVezes(Base):
    def test_o_que_ele_ja_postou_na_mao_nao_sai_de_novo(self):
        numero = self.por("um", imagem=self.png())
        self.x.agora = AGORA - timedelta(minutes=20)
        self.x.publicar({"text": "um"})
        self.assertIn("já estava na conta", self.rodar()[0])
        self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "publicado"))

    def test_mesmo_texto_em_outro_post_nao_sai(self):
        self.por("um")
        self.rodar()
        self.mexer(lambda e: e["posts"].append({**e["posts"][0], "id": "p2", "estado": "aprovado", "enviados": []}))
        self.assertIn("já saiu", self.rodar(DEPOIS)[0])
        self.assertEqual(len(self.x.postados()), 1)

    def test_publicou_sem_confirmar_para_a_fila_e_retomar_acha_o_post(self):
        numero, outro = self.por("um"), self.por("dois")
        self.x.falhas["post"] = ["cai_depois"]
        self.assertIn("Não sei se saiu", self.rodar()[0])
        self.assertEqual(self.rodar(DEPOIS), [])
        self.assertRaises(ValueError, self.mexer, lambda e: fila.escolher_caminho(e, "site", numero))
        self.retomar(numero)
        self.assertEqual((self.post(numero)["estado"], len(self.x.postados())), ("publicado", 1))
        self.rodar(DEPOIS)
        self.assertEqual(self.post(outro)["estado"], "publicado")

    def test_so_troca_de_caminho_com_a_conta_lida_sem_o_post(self):
        numero = self.por("um")
        self.x.falhas["post"] = ["cai"]
        self.rodar()
        self.assertIn("10 minutos", self.retomar(numero, AGORA + timedelta(minutes=5)))
        self.x.falhas["leitura"] = [500]
        self.assertIn("continua em dúvida", self.retomar(numero))
        self.retomar(numero)
        self.mexer(lambda e: fila.escolher_caminho(e, "site", numero))
        (self.pasta / "LIGADO-site").touch()
        self.rodar(DEPOIS)
        self.assertEqual((self.site.enviados, self.post(numero)["estado"]), (["um"], "publicado"))

    def test_erro_do_servidor_ou_texto_duplicado_sao_duvida(self):
        for falha in ((500, "erro"), (403, "You are not allowed to create a Tweet with duplicate content")):
            numero = self.por(f"um {falha[0]}")
            self.x.falhas["post"] = [falha]
            self.rodar()
            self.assertEqual(self.post(numero)["estado"], "duvida")
            self.retomar(numero)
            self.mexer(lambda e, n=numero: fila.desfazer(e, n))

    def test_queda_do_processo_no_meio_do_envio_vira_duvida_e_nao_reenvia(self):
        numero = self.por("um")
        original = self.api.publicar

        def publicar_e_morrer(*dados):
            original(*dados)
            raise SystemExit

        self.api.publicar = publicar_e_morrer
        self.assertRaises(SystemExit, self.rodar)
        self.api.publicar = original
        self.assertIn("caiu no meio", self.rodar(DEPOIS)[0])
        self.assertEqual((len(self.x.postados()), self.post(numero)["estado"]), (1, "duvida"))
        self.assertEqual(fila.ler(self.pasta)["registro"][0]["situacao"], "tentando")

    def test_o_que_pode_ter_saido_conta_mesmo_sem_o_post_na_fila(self):
        numero = self.por("um")
        anotacao = {"post": "apagado", "parte": 0, "chave": "um", "quando": AGORA.isoformat(), "situacao": "duvida"}
        self.mexer(lambda e: e["registro"].append(anotacao))
        self.assertIn("pode ter saído", self.rodar(DEPOIS)[0])
        self.assertEqual((self.x.pedidos, self.post(numero)["estado"]), ([], "parado"))

    def test_thread_recusada_no_meio_diz_onde_parou_e_continua_dali(self):
        numero = self.por("um", "dois", "três")
        self.x.falhas["post"] = [None, (403, "nope")]
        self.assertIn("1 de 3 no ar", self.rodar()[0])
        self.retomar(numero)
        self.assertEqual(self.rodar(DEPOIS), [])
        self.assertEqual([c["text"] for c in self.x.postados()], ["um", "dois", "dois", "três"])
        self.assertEqual([c.get("reply", {}).get("in_reply_to_tweet_id") for c in self.x.postados()[2:]], ["1", "2"])

    def test_botao_de_parar_no_meio_da_thread(self):
        numero = self.por("um", "dois")
        original = self.api.publicar

        def publicar_e_parar(*dados):
            numero = original(*dados)
            (self.pasta / "PARAR").touch()
            return numero

        self.api.publicar = publicar_e_parar
        self.assertIn("botão de parar", self.rodar()[0])
        self.assertEqual((len(self.x.postados()), self.post(numero)["estado"]), (1, "parado"))

    def test_chave_apagada_no_meio_do_fio_para_na_parte_seguinte(self):
        (self.pasta / "LIGADO-api").unlink()
        (self.pasta / "LIGADO-site").touch()
        self.mexer(lambda e: e.update(caminho_padrao="site"))
        numero = self.por("um", "dois", "três")
        original = self.site.publicar

        def publicar_e_desligar(*dados):
            feito = original(*dados)
            (self.pasta / "LIGADO-site").unlink()
            return feito

        self.site.publicar = publicar_e_desligar
        avisos = self.rodar()
        self.assertEqual((self.site.enviados, self.post(numero)["estado"], self.post(numero)["enviados"]), (["um"], "parado", ["s1"]))
        self.assertIn("LIGADO-site", avisos[0])
        self.assertIn("1 de 3 no ar", avisos[0])
        (self.pasta / "LIGADO-site").touch()
        self.assertEqual((self.rodar(DEPOIS), self.site.enviados), ([], ["um"]))

    def fio_tocado_com(self, arquivo):
        (self.pasta / "LIGADO-api").unlink()
        numero = self.por("um", "dois", "três")
        self.mexer(lambda e: fila.achar(e, numero).update(caminho="site", toque="site"))
        original = self.site.publicar

        def publicar_e_criar(*dados):
            feito = original(*dados)
            if arquivo:
                (self.pasta / arquivo).touch()
            return feito

        self.site.publicar = publicar_e_criar
        return numero, "".join(self.rodar())

    def test_o_toque_manda_o_fio_inteiro_sem_a_chave(self):
        numero, _ = self.fio_tocado_com(None)
        self.assertEqual((self.site.enviados, self.post(numero)["estado"]), (["um", "dois", "três"], "publicado"))

    def test_parar_no_meio_para_o_fio_tocado(self):
        numero, aviso = self.fio_tocado_com("PARAR")
        self.assertEqual((self.site.enviados, self.post(numero)["estado"]), (["um"], "parado"))
        self.assertIn("botão de parar", aviso)

    def test_parado_site_no_meio_para_o_fio_tocado(self):
        numero, aviso = self.fio_tocado_com("PARADO-site")
        self.assertEqual((self.site.enviados, self.post(numero)["estado"]), (["um"], "parado"))
        self.assertIn("PARADO-site", aviso)

    def tocado_e_votado(self, *votos):
        (self.pasta / "LIGADO-api").unlink()
        numero = self.por("um")
        self.mexer(lambda e: fila.achar(e, numero).update(toque="api"))
        for voto in votos:

            def votar(estado, voto=voto):
                linha = f"{fila.nome_do_pedido(fila.achar(estado, numero))}: {voto}"
                fila.aplicar_votos(estado, linha, self.pasta, AGORA)

            self.mexer(votar)
        self.rodar()
        return self.post(numero)

    def test_texto_trocado_por_voto_perde_o_toque(self):
        post = self.tocado_e_votado('Mudar: "outro que a tela nunca mostrou"')
        self.assertEqual((post["estado"], post.get("toque"), self.x.no_ar), ("aprovado", None, []))

    def test_voto_reprovado_e_depois_aprovado_perde_o_toque(self):
        post = self.tocado_e_votado(f'Mudar: "{"a" * 281}"', "Aprovar")
        self.assertEqual((post["estado"], post.get("toque"), self.x.no_ar), ("aprovado", None, []))

    def test_voto_nao_derruba_o_toque(self):
        post = self.tocado_e_votado("Não")
        self.assertEqual((post["estado"], post.get("toque"), self.x.no_ar), ("recusado", None, []))

    def test_imagem_que_nao_sobe_e_recusa_clara(self):
        numero = self.por("um", imagem=self.png())
        self.x.falhas["imagem"] = ["cai"]
        self.assertIn("antes de publicar", self.rodar()[0])
        self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "parado"))


class Agenda(Base):
    def test_agendar_nao_liga_nada(self):
        chamadas = []
        agenda.instalar(self.raiz / "unidades", lambda comando, **_: chamadas.append(comando))
        self.assertEqual(len(list((self.raiz / "unidades").iterdir())), 2)
        self.assertNotIn("LIGADO", str(chamadas))
        servico = (self.raiz / "unidades/posts-x-publicar.service").read_text(encoding="utf-8")
        pasta = servico.split("WorkingDirectory=")[1].splitlines()[0]
        self.assertTrue((Path(pasta) / "scripts/posts_x/publicar.py").is_file())


if __name__ == "__main__":
    unittest.main()
