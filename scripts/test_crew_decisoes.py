import datetime
import http.client
import json
import os
import threading
import types
import unittest
from unittest import mock

from scripts.test_crew_conversa import ConversaCase

CASA = "https://maquina.teste:8457"
CHAVE = "abcdef0123456789"
PAGINA = "http://maquina.teste:4388/session/" + CHAVE


def ha(segundos):
    return (datetime.datetime.now().astimezone() - datetime.timedelta(seconds=segundos)).isoformat()


class DecisoesCase(ConversaCase):
    def setUp(self):
        super().setUp()
        self.d = self.crew.module("crew_decisoes")
        self.lavish = os.path.join(self.state, "lavish.json")
        ambiente = mock.patch.dict(os.environ, CREW_LAVISH_STATE=self.lavish)
        ambiente.start()
        self.addCleanup(ambiente.stop)
        self.levados = []
        self.crew.module("crew_conversa").entregar = lambda d, texto: self.levados.append((d["id"], texto))

    def slide(self, question="Seguimos?", **campos):
        base = dict(pergunta=question, opcoes=[dict(nome="Sim"), dict(nome="Não")], recomendada="Sim", motivo="já funcionou",
                    se_errar="Volta fácil.", visual=dict(tipo="numeros", legenda="por dia", itens=[dict(valor="1", nome="hoje")]))
        caminho = os.path.join(self.state, "slide.json")
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in dict(base, **campos).items() if v is not None}, f)
        return caminho

    def perguntar(self, question="Seguimos?", worker="t-job", **campos):
        return self.ask(question, para="dono", worker=worker, slide=self.slide(question, **campos))["id"]

    def pular(self, ident, modo):
        d = self.crew.decisions()[ident]
        return self.d.pular(dict(id=ident, versao=d.get("reaberta_at") or d["at"], modo=modo, tela_ms=900))

    def mudar(self, ident, **campos):
        self.d.gravar(dict(id=ident, **campos))

    def sessao(self, *chat, status="open"):
        falas = [dict(role="user", text=texto, at=ha(segundos)) for texto, segundos in chat]
        with open(self.lavish, "w", encoding="utf-8") as f:
            json.dump(dict(sessions={CHAVE: dict(status=status, chat=falas, prompts=[])}), f)
        self.d.CACHE.clear()

    def faltam(self):
        return [c["id"] for c in self.d.lista()["faltam"]]

    def responder(self, ident, **pedido):
        d = self.crew.decisions()[ident]
        return self.d.responder(dict(dict(id=ident, versao=d.get("reaberta_at") or d["at"]), **pedido))

    def recusa(self, erro, ident, **pedido):
        with self.assertRaisesRegex(self.crew.Fail, erro):
            self.responder(ident, **pedido)

    def passar(self, ident, segundos=31):
        self.mudar(ident, answered_at=ha(segundos))
        self.d.rodada()


class Lista(DecisoesCase):
    def test_a_mais_urgente_vem_primeiro(self):
        solta = self.perguntar()
        trava = self.perguntar(trava="a montagem")
        amanha = self.perguntar(prazo="2099-01-02T10:00")
        antes = self.perguntar(prazo="2099-01-01T10:00")
        self.assertEqual(self.faltam(), [antes, amanha, trava, solta])

    def test_pergunta_ao_chief_nao_aparece(self):
        self.ask("só do chief?")
        self.assertEqual(self.faltam(), [])

    def test_o_teto_do_dia_segura_o_resto_menos_o_que_vence_hoje(self):
        with mock.patch.dict(os.environ, CREW_DECISOES_TETO="2"):
            ids = [self.perguntar("numero %d?" % n) for n in range(4)]
            self.assertEqual(self.faltam(), ids[:2])
            self.assertEqual(self.d.lista()["esperam"], 2)
            self.responder(ids[0], opcao="Sim")
            self.assertEqual(self.faltam(), ids[1:2])
            self.mudar(ids[3], prazo=ha(60))
            self.assertEqual(self.faltam(), [ids[3]])
            self.responder(ids[3], opcao="Sim")
            self.mudar(ids[2], prazo=ha(60))
            self.assertEqual(self.faltam(), [ids[2]])

    def test_sai_o_que_ficou_velho_e_o_chief_sabe_uma_vez(self):
        fechado, velha, viva = self.perguntar("do fechado?"), self.perguntar("velha?", worker="outro") if self.add_worker(name="outro", pane="w5:p1") else None, None
        meta = self.crew.read_meta("t-job")
        with open(self.crew.meta_path("t-job"), "w", encoding="utf-8") as f:
            json.dump(dict(meta, closed=ha(5)), f)
        self.mudar(velha, at=ha(8 * 86400))
        viva = self.perguntar("viva?", worker="outro")
        self.assertEqual(self.faltam(), [viva])
        self.d.rodada()
        self.d.rodada()
        avisos = [a for a in self.told_chief() if "saiu da lista" in a]
        self.assertEqual(len(avisos), 2)
        self.assertIn(fechado, " ".join(avisos))

    def test_pergunta_de_outra_maquina_nao_conta_como_agente_fechado(self):
        ident = self.perguntar()
        self.mudar(ident, worker="longe")
        self.assertEqual(self.faltam(), [])
        self.crew.module("crew_frota").maquina_do_pedido = lambda _: ("pc", "D1")
        self.assertEqual(self.faltam(), [ident])


class Resposta(DecisoesCase):
    def test_some_da_lista_e_chega_ao_agente_e_ao_chief_depois_da_graca(self):
        ident = self.perguntar()
        self.responder(ident, opcao="Sim", texto=" mas  devagar ")
        self.assertEqual(self.faltam(), [])
        self.assertEqual(self.d.lista()["respondidas"][0]["resposta"], "Sim. O dono acrescentou: mas devagar")
        self.d.rodada()
        self.assertEqual(self.levados, [])
        self.passar(ident)
        self.d.rodada()
        self.assertEqual(self.levados, [(ident, "Sim. O dono acrescentou: mas devagar")])
        self.assertEqual(sum("o dono respondeu " + ident in a for a in self.told_chief()), 1)

    def test_queda_entre_o_agente_e_o_chief_nao_repete_ao_agente(self):
        ident = self.perguntar()
        self.responder(ident, opcao="Sim")
        with mock.patch.object(self.d, "ao_chief", side_effect=OSError("disco")), self.assertRaises(OSError):
            self.passar(ident)
        self.d.rodada()
        self.assertEqual(len(self.levados), 1)
        self.assertTrue(any("o dono respondeu" in a for a in self.told_chief()))

    def test_agente_fora_do_ar_o_chief_fica_sabendo(self):
        ident = self.perguntar()
        self.crew.module("crew_conversa").entregar = mock.Mock(side_effect=self.crew.Fail("send", "painel sumiu"))
        self.responder(ident, opcao="Não")
        self.passar(ident)
        self.assertIn("painel sumiu", self.told_chief()[-1])

    def test_de_outra_maquina_a_resposta_vai_pela_frota(self):
        ident, frota = self.perguntar(), self.crew.module("crew_frota")
        frota.maquina_do_pedido = lambda _: ("pc", "D7")
        frota.repassar = mock.Mock(return_value={})
        self.responder(ident, opcao="Sim")
        self.passar(ident)
        frota.repassar.assert_called_once_with("pc", ["answer", "--", "D7", "Sim"])

    def test_desfazer_antes_da_entrega_e_silencioso(self):
        ident = self.perguntar()
        self.responder(ident, opcao="Sim")
        self.assertFalse(self.d.desfazer(dict(id=ident))["avisado"])
        self.d.rodada()
        self.assertEqual((self.levados, self.faltam()), ([], [ident]))

    def test_desfazer_depois_manda_parar_e_a_nova_resposta_vai_em_seguida(self):
        ident = self.perguntar()
        self.responder(ident, opcao="Sim")
        self.passar(ident)
        self.assertTrue(self.d.desfazer(dict(id=ident))["avisado"])
        self.responder(ident, opcao="Não")
        self.passar(ident)
        self.assertIn("DESFEZ a resposta «Sim»", self.levados[1][1])
        self.assertEqual(self.levados[2], (ident, "Não"))
        self.assertEqual(len(self.levados), 3)

    def test_repetir_o_mesmo_toque_nao_da_erro_e_outro_diferente_da(self):
        ident = self.perguntar()
        versao = self.crew.decisions()[ident]["at"]
        self.responder(ident, opcao="Sim")
        self.assertTrue(self.responder(ident, opcao="Sim")["ok"])
        self.recusa("já foi respondida", ident, opcao="Não")
        self.d.desfazer(dict(id=ident))
        self.recusa("a pergunta mudou", ident, opcao="Sim", versao=versao)

    def test_recusa_vazia_opcao_inventada_e_texto_enorme(self):
        ident = self.perguntar()
        self.recusa("vazia", ident, opcao=None)
        self.recusa("não existe mais", ident, opcao="Talvez")
        self.recusa("passou", ident, texto="a" * 5001)
        with self.assertRaisesRegex(self.crew.Fail, "não existe"):
            self.d.responder(dict(id=self.ask("do chief?")["id"], opcao="Sim"))

    def test_linha_cortada_no_registro_nao_engole_a_resposta(self):
        ident = self.perguntar()
        with open(self.crew.DECISIONS, "a", encoding="utf-8") as f:
            f.write('{"id": "D9", "sta')
        self.responder(ident, opcao="Sim")
        self.assertEqual(self.crew.decisions()[ident]["status"], "answered")


class Aprovacao(DecisoesCase):
    def gasto(self):
        return self.perguntar(opcoes=[dict(nome="Sim", aprova=True), dict(nome="Não")], tipo="gasto", efeito="gasta até US$ 9, uma vez")

    def test_so_vale_com_o_sim_confirmado_e_leva_o_que_foi_aprovado(self):
        ident = self.gasto()
        self.recusa("falta confirmar", ident, opcao="Sim")
        self.recusa("falta confirmar", ident, opcao="Sim", confirmado="true")
        self.responder(ident, opcao="Sim", confirmado=True)
        self.assertEqual(self.crew.decisions()[ident]["answer"], "Sim (aprovou exatamente isto: gasta até US$ 9, uma vez)")

    def test_nao_dispensa_confirmar_e_so_texto_nao_aprova(self):
        self.responder(self.gasto(), opcao="Não")
        ident = self.gasto()
        self.responder(ident, texto="sim, pode")
        self.assertTrue(self.crew.decisions()[ident]["answer"].startswith("O dono comentou, sem aprovar"))


class Slide(DecisoesCase):
    def test_o_que_nao_cabe_num_slide_e_recusado(self):
        sim, nao = dict(nome="Sim"), dict(nome="Não")
        placar = dict(tipo="placar", legenda="votos", feito=3, precisa=8, total=9)
        errados = dict(
            longa=dict(pergunta="a " * 13), motivo_longo=dict(motivo="a " * 9), sem_motivo=dict(motivo=None), sem_risco=dict(se_errar=None), sem_diferenca=dict(visual=None),
            quatro=dict(opcoes=[sim, nao, dict(nome="C"), dict(nome="D")]), uma=dict(opcoes=[sim]), iguais=dict(opcoes=[sim, sim]), fora=dict(recomendada="Talvez"),
            merge_sem_efeito=dict(tipo="merge"), aprova_sem_tipo=dict(opcoes=[dict(sim, aprova=True), nao]), efeito_sem_aprova=dict(tipo="gasto", efeito="gasta US$ 9"),
            numero_solto=dict(opcoes=[dict(sim, valor=10), nao]), item_solto=dict(visual=dict(tipo="numeros", legenda="x", itens=[dict(valor=1, nome="hoje")])),
            legenda=dict(visual=dict(placar, legenda=3)), placar=dict(visual=dict(placar, feito=10)), prazo=dict(prazo="amanhã"), pagina=dict(pagina="http://x/"),
            inventado=dict(cor="azul"), meia_foto=dict(opcoes=[dict(sim, imagem="a.png"), nao]), svg=dict(opcoes=[dict(sim, imagem="a.svg"), dict(nao, imagem="b.svg")]))
        for nome, errado in errados.items():
            with self.subTest(nome), self.assertRaisesRegex(self.crew.Fail, "slide: "):
                self.perguntar(**errado)
        self.assertEqual(self.crew.decisions(), {})
        self.assertTrue(self.perguntar(visual=placar))

    def test_slide_so_vale_para_o_dono(self):
        with self.assertRaisesRegex(self.crew.Fail, "só vale com --para dono"):
            self.ask(slide=self.slide())

    def test_a_foto_fica_guardada_mesmo_se_o_original_sumir(self):
        fotos = [os.path.join(self.state, n + ".png") for n in "ab"]
        for foto in fotos:
            with open(foto, "wb") as f:
                f.write(foto.encode())
        self.perguntar(visual=None, opcoes=[dict(nome="Sim", imagem="a.png"), dict(nome="Não", imagem="b.png")])
        for foto in fotos:
            os.remove(foto)
        nomes = [o["imagem"] for o in self.d.lista()["faltam"][0]["opcoes"]]
        self.assertEqual(sorted(nomes), sorted(os.listdir(self.crew.module("crew_slide").pasta())))

    def test_pergunta_antiga_sem_slide_ainda_da_para_responder(self):
        ident = self.ask("Pode seguir? Longa explicação.", para="dono")["id"]
        cartao = self.d.lista()["faltam"][0]
        self.assertEqual((cartao["titulo"], cartao["recomendada"]), ("Pode seguir?", "Fazer o recomendado"))
        self.responder(ident, opcao="Fazer o recomendado")


class Pular(DecisoesCase):
    def test_depois_continua_na_lista_e_nao_e_resposta(self):
        ident = self.perguntar()
        self.pular(ident, "depois")
        self.pular(ident, "depois")
        self.d.rodada()
        d = self.crew.decisions()[ident]
        self.assertEqual((d["status"], d["depois"], d["tela_ms"], self.faltam(), self.levados), ("open", 2, 900, [ident], []))

    def test_nao_sei_sai_avisa_o_chief_uma_vez_e_da_para_desfazer(self):
        ident = self.perguntar()
        self.pular(ident, "nao-sei")
        self.d.rodada()
        self.assertEqual((self.faltam(), self.told_chief(), self.levados), ([], [], []))
        self.mudar(ident, nao_sei_at=ha(31))
        self.d.rodada()
        self.d.rodada()
        self.assertEqual(sum("Não sei" in a for a in self.told_chief()), 1)
        self.d.desfazer(dict(id=ident))
        self.assertEqual((self.faltam(), self.crew.decisions()[ident]["status"]), ([ident], "open"))

    def test_modo_inventado_e_pergunta_respondida_sao_recusados(self):
        ident = self.perguntar()
        with self.assertRaisesRegex(self.crew.Fail, "não entendi"):
            self.pular(ident, "nunca")
        self.responder(ident, opcao="Sim")
        with self.assertRaisesRegex(self.crew.Fail, "já foi respondida"):
            self.pular(ident, "nao-sei")

    def test_tempo_de_tela_so_guarda_numero_que_faz_sentido(self):
        for veio, fica in ((1200, 1200), (-1, None), (True, None), ("9", None), (10 ** 9, None)):
            ident = self.perguntar()
            self.responder(ident, opcao="Sim", tela_ms=veio)
            self.assertEqual(self.crew.decisions()[ident]["tela_ms"], fica)


class Paginas(DecisoesCase):
    def pagina(self):
        self.sessao()
        return self.perguntar(opcoes=None, recomendada=None, motivo=None, se_errar=None, visual=None, pagina=PAGINA)

    def test_enviou_na_pagina_a_resposta_anda_sozinha(self):
        ident = self.pagina()
        self.assertEqual(self.faltam(), [ident])
        self.mudar(ident, at=ha(600))
        self.sessao(("antiga", 900), ("gostei da A", 100), ("troque o fundo", 5))
        self.assertEqual(self.faltam(), [])
        self.d.rodada()
        self.assertEqual(self.levados, [])
        self.sessao(("antiga", 900), ("gostei da A", 100), ("troque o fundo", 25), status="ended")
        self.d.rodada()
        self.assertEqual(self.levados, [(ident, "- gostei da A\n- troque o fundo")])
        self.assertIn("gostei da A", self.told_chief()[-1])

    def test_pagina_fechada_sem_envio_sai_e_lavish_ilegivel_nao_tira_nada(self):
        ident = self.pagina()
        self.sessao(status="ended")
        self.assertEqual(self.faltam(), [])
        with open(self.lavish, "w", encoding="utf-8") as f:
            f.write("{cortado")
        self.assertEqual(self.faltam(), [ident])

    def test_desfeita_de_pagina_fechada_volta_para_responder_ali(self):
        ident = self.pagina()
        self.mudar(ident, at=ha(600))
        self.sessao(("sim", 60), status="ended")
        self.d.rodada()
        self.d.desfazer(dict(id=ident))
        cartao = self.d.lista()["faltam"][0]
        self.assertEqual((cartao["id"], cartao["pagina"]), (ident, None))


class Recibo(DecisoesCase):
    def setUp(self):
        super().setUp()
        self.conversa = os.path.join(self.state, "x_chief.jsonl")
        self.recibo = self.crew.module("crew_recibo")
        self.recibo.conversa_do_chief = lambda: self.conversa if os.path.exists(self.conversa) else None

    def chief(self, **entrada):
        with open(self.conversa, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(timestamp="2026-01-01T10:00:00Z", **entrada)) + "\n")

    def passos(self):
        return [p["nome"] for p in self.d.lista()["respondidas"][0]["passos"]]

    def entregue(self):
        ident = self.perguntar()
        self.responder(ident, opcao="Sim")
        self.passar(ident)
        return ident, self.recibo.marca(self.d.codigo_de(self.crew.decisions()[ident]))

    def test_so_diz_lido_quando_o_aviso_entrou_e_o_chief_falou_depois(self):
        _, marca = self.entregue()
        self.assertIn(marca, self.told_chief()[-1])
        self.d.rodada()
        self.assertEqual(self.passos(), ["Salva"])
        self.chief(type="message", message=dict(role="assistant", stopReason="stop", content=[dict(type="text", text=marca)]))
        self.d.rodada()
        self.assertEqual(self.passos(), ["Salva"])
        self.chief(type="custom_message", content="aviso (%s)" % marca)
        self.d.rodada()
        self.assertEqual(self.passos(), ["Salva"])
        self.chief(type="message", message=dict(role="assistant", stopReason="error", content=[]))
        self.d.rodada()
        self.assertEqual(self.passos(), ["Salva"])
        self.chief(type="message", message=dict(role="assistant", stopReason="stop", content=[]))
        self.d.rodada()
        self.assertEqual(self.passos(), ["Salva", "Chief leu"])

    def test_andamento_e_feita_so_com_resposta_e_somem_na_troca(self):
        aberta = self.perguntar("outra?")
        with self.assertRaises(self.crew.Fail):
            self.d.marcar(aberta, "feita_at")
        ident, _ = self.entregue()
        self.d.marcar(ident, "andamento_at")
        self.d.marcar(ident, "feita_at")
        self.assertEqual(self.passos(), ["Salva", "Em andamento", "Feita"])
        self.responder(ident, versao=self.crew.decisions()[ident]["answered_at"], opcao="Não", trocar=True)
        self.assertEqual(self.passos(), ["Salva"])
        self.passar(ident)
        self.assertTrue(any("DESFEZ a resposta «Sim»" in a for a in self.told_chief()))

    def test_repetir_o_mesmo_envio_confirma_sem_gravar_de_novo(self):
        ident = self.perguntar()
        versao = self.crew.decisions()[ident]["at"]
        self.responder(ident, versao=versao, opcao="Sim", evento="a" * 32)
        antes = os.path.getsize(self.crew.DECISIONS)
        self.assertEqual(self.responder(ident, versao=versao, opcao="Sim", evento="a" * 32)["respondida"]["escolha"], "Sim")
        self.assertEqual(os.path.getsize(self.crew.DECISIONS), antes)

    def test_a_fila_do_aparelho_troca_so_o_que_ela_mesma_mandou(self):
        ident = self.perguntar()
        versao = self.crew.decisions()[ident]["at"]
        self.responder(ident, versao=versao, opcao="Sim", evento="a" * 32)
        self.recusa("já foi respondida", ident, versao=versao, opcao="Não", substitui=["b" * 32])
        self.recusa("já foi respondida", ident, versao=versao, opcao="Não")
        self.recusa("já foi respondida", ident, versao="2020-01-01T00:00:00Z", opcao="Não", trocar=True)
        self.responder(ident, versao=versao, opcao="Não", substitui=["a" * 32])
        self.assertEqual(self.crew.decisions()[ident]["answer"], "Não")

    def test_trocar_para_o_gasto_ainda_pede_confirmacao(self):
        ident = self.perguntar(tipo="gasto", efeito="Gasta US$ 5.", opcoes=[dict(nome="Sim", aprova=True), dict(nome="Não")])
        self.responder(ident, opcao="Não")
        self.recusa("falta confirmar", ident, versao=self.crew.decisions()[ident]["answered_at"], opcao="Sim", trocar=True)


class Notas(DecisoesCase):
    def setUp(self):
        super().setUp()
        self.notas = self.crew.module("crew_notas")

    def anotar(self, ident, evento="a" * 32, **campos):
        return self.notas.anotar(dict(dict(id=ident, evento=evento, texto="mais claro", elemento="opção", opcao="Sim", trecho="", x=0.5, y=2), **campos))

    def test_grava_onde_foi_e_nao_responde(self):
        ident = self.perguntar()
        self.anotar(ident)
        self.anotar(ident)
        self.assertEqual(self.crew.decisions()[ident]["status"], "open")
        [nota] = self.d.lista()["faltam"][0]["notas"]
        self.assertEqual((nota["texto"], nota["opcao"], nota["x"], nota["y"]), ("mais claro", "Sim", 0.5, 1))
        self.d.rodada()
        self.d.rodada()
        self.assertEqual(len(self.levados), 1)
        self.assertIn("não é resposta nem aprovação", self.levados[0][1])
        self.assertEqual(sum("mais claro" in a for a in self.told_chief()), 1)

    def test_apagada_some_e_o_chief_sabe_so_se_ja_tinha_ido(self):
        ident = self.perguntar()
        self.anotar(ident)
        self.notas.apagar(dict(evento="a" * 32))
        self.d.rodada()
        self.assertEqual(self.told_chief(), [])
        self.anotar(ident, evento="b" * 32)
        self.d.rodada()
        self.notas.apagar(dict(evento="b" * 32))
        self.d.rodada()
        self.d.rodada()
        self.assertEqual(self.d.lista()["faltam"][0]["notas"], [])
        self.assertEqual(sum("APAGOU" in a for a in self.told_chief()), 1)

    def test_recusa_nota_torta(self):
        ident = self.perguntar()
        for errada in (dict(texto=" "), dict(texto="x" * 5001), dict(evento="../x"), dict(evento=None), dict(id="D999")):
            with self.subTest(errada), self.assertRaises(self.crew.Fail):
                self.anotar(ident, **errada)


CONVERSA = """
class Recusa(Exception):
    codigo = 403
def atender(h, origens):
    if h.path != "/api/conversa":
        return False
    h.send_response(204); h.end_headers()
    return True
def dono(h):
    if h.headers.get("Dono") != "sim":
        raise Recusa("outro login")
"""


class Porta(DecisoesCase):
    def setUp(self):
        super().setUp()
        self.servidor = self.crew.module("crew_decisoes_servidor").montar(0, [CASA])
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def chamar(self, caminho, corpo=None, **cabecalhos):
        conexao = http.client.HTTPConnection("127.0.0.1", self.servidor.server_port, timeout=5)
        self.addCleanup(conexao.close)
        todos = {"Host": "maquina.teste:8457", "Origin": CASA, "Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in cabecalhos.items()}}
        dados = json.dumps(corpo) if corpo is not None else None
        conexao.request("POST" if dados else "GET", caminho, dados, {k: v for k, v in todos.items() if v})
        resposta = conexao.getresponse()
        return resposta.status, resposta.read().decode("utf-8")

    def test_responde_pela_porta_e_ja_esta_no_disco(self):
        ident = self.perguntar()
        pedido = dict(id=ident, versao=self.crew.decisions()[ident]["at"], opcao="Sim")
        self.assertEqual(self.chamar("/api/responder", pedido)[0], 200)
        with open(self.crew.DECISIONS, encoding="utf-8") as f:
            self.assertEqual(json.loads(f.readlines()[-1])["answer"], "Sim")

    def test_recusa_outra_origem_outra_casa_e_formulario(self):
        ident = self.perguntar()
        pedido = dict(id=ident, versao=self.crew.decisions()[ident]["at"], opcao="Sim")
        for errado in (dict(Origin="https://mau.teste"), dict(Origin="null"), dict(Origin=None), dict(Host="mau.teste")):
            with self.subTest(errado):
                self.assertEqual(self.chamar("/api/responder", pedido, **errado)[0], 403)
        self.assertEqual(self.chamar("/api/responder", pedido, Content_Type="text/plain")[0], 404)
        self.assertEqual(self.chamar("/api/lista", Host="mau.teste")[0], 403)
        self.assertEqual(self.crew.decisions()[ident]["status"], "open")

    def test_pedido_torto_nao_derruba(self):
        self.assertEqual(self.chamar("/api/responder", [1])[0], 400)
        self.assertEqual(self.chamar("/api/responder", dict(id=["x"]))[0], 409)
        self.assertEqual(self.chamar("/api/responder", dict(id="x" * 50000))[0], 400)
        self.assertEqual(self.chamar("/../crew.py")[0], 404)
        self.assertEqual(self.chamar("/")[0], 200)

    def test_pular_foto_e_letra_pela_porta(self):
        ident = self.perguntar()
        pedido = dict(id=ident, versao=self.crew.decisions()[ident]["at"], modo="nao-sei")
        self.assertEqual(self.chamar("/api/pular", pedido, Origin="https://mau.teste")[0], 403)
        self.assertEqual(self.chamar("/api/pular", pedido)[0], 200)
        for fora in ("/midia/../../decisions.jsonl", "/midia/..%2f..%2fdecisions.jsonl", "/midia/" + "a" * 24 + ".png"):
            self.assertEqual(self.chamar(fora)[0], 404)

    def test_sem_disco_nao_diz_recebido(self):
        ident = self.perguntar()
        pedido = dict(id=ident, versao=self.crew.decisions()[ident]["at"], opcao="Sim")
        with mock.patch.object(self.d, "gravar", side_effect=OSError("cheio")):
            self.assertEqual(self.chamar("/api/responder", pedido)[0], 500)

    def test_so_o_dono_responde_quando_ha_conversa(self):
        caminho = os.path.join(self.state, "conversa.py")
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(CONVERSA)
        self.servidor.conversa = self.crew.module("crew_decisoes_servidor").carregar_conversa(caminho)
        ident = self.perguntar()
        pedido = dict(id=ident, versao=self.crew.decisions()[ident]["at"], opcao="Sim")
        self.assertEqual(self.chamar("/api/conversa")[0], 204)
        self.assertEqual(self.chamar("/api/responder", pedido)[0], 403)
        self.assertEqual(self.crew.decisions()[ident]["status"], "open")
        self.assertEqual(self.chamar("/api/responder", pedido, Dono="sim")[0], 200)
        with self.assertRaises(self.crew.Fail):
            self.crew.module("crew_decisoes_servidor").carregar_conversa(caminho + "x")

    def test_video_vai_em_pedacos(self):
        for nome in ("a.mp4", "b.mp4"):
            with open(os.path.join(self.state, nome), "wb") as f:
                f.write(b"0123456789" + nome.encode())
        self.perguntar(visual=None, opcoes=[dict(nome="Sim", video="a.mp4"), dict(nome="Não", video="b.mp4")])
        video = "/midia/" + self.d.lista()["faltam"][0]["opcoes"][0]["video"]
        self.assertEqual(self.chamar(video, Range="bytes=2-5"), (206, "2345"))
        self.assertEqual(self.chamar(video, Range="bytes=-3"), (206, "mp4"))
        self.assertEqual(self.chamar(video, Range="bytes=99-")[0], 416)
        self.assertEqual(self.chamar(video, Range="lixo"), (200, "0123456789a.mp4"))

    def test_sem_origem_nao_sobe(self):
        with self.assertRaises(self.crew.Fail):
            self.crew.module("crew_decisoes").comando(types.SimpleNamespace(servir=True, porta=0, origem=None, id=None))


if __name__ == "__main__":
    unittest.main()
