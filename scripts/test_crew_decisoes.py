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

    def perguntar(self, question="Seguimos?", **extra):
        return self.ask(question, para="dono", **dict(dict(opcoes="Sim|Não", recomendada="Sim"), **extra))["id"]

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
        return self.perguntar(tipo="gasto", efeito="gasta até US$ 9, uma vez")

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

    def test_o_pedido_sem_efeito_e_recusado(self):
        for errado in (dict(tipo="merge"), dict(recomendada="Talvez"), dict(prazo="amanhã"), dict(pagina="http://x/")):
            with self.subTest(errado), self.assertRaises(self.crew.Fail):
                self.perguntar(**errado)
        with self.assertRaisesRegex(self.crew.Fail, "só vale com --para dono"):
            self.ask(prazo="2099-01-01T10:00")


class Paginas(DecisoesCase):
    def pagina(self):
        self.sessao()
        return self.perguntar(opcoes=None, recomendada=None, pagina=PAGINA)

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

    def test_sem_disco_nao_diz_recebido(self):
        ident = self.perguntar()
        pedido = dict(id=ident, versao=self.crew.decisions()[ident]["at"], opcao="Sim")
        with mock.patch.object(self.d, "gravar", side_effect=OSError("cheio")):
            self.assertEqual(self.chamar("/api/responder", pedido)[0], 500)

    def test_sem_origem_nao_sobe(self):
        with self.assertRaises(self.crew.Fail):
            self.crew.module("crew_decisoes").comando(types.SimpleNamespace(servir=True, porta=0, origem=None, id=None))


if __name__ == "__main__":
    unittest.main()
