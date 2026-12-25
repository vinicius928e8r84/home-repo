import os
import types
import unittest
from unittest import mock

from scripts.test_crew_decisoes import PAGINA, DecisoesCase, ha


class ChiefEDono(DecisoesCase):
    def do_chief(self, ident, texto="Sim, siga"):
        return self.crew.module("crew_conversa").answer(types.SimpleNamespace(id=ident, answer=texto))

    def test_o_toque_do_dono_durante_a_entrega_do_chief_nao_some_calado(self):
        ident, erros = self.perguntar(), []

        def dono_toca(d, texto):
            try:
                self.responder(ident, opcao="Não")
            except self.crew.Fail as e:
                erros.append(e.error)
        self.crew.module("crew_conversa").entregar = dono_toca
        self.do_chief(ident)
        d = self.crew.decisions()[ident]
        self.assertEqual((d["answer"], d.get("opcao"), d.get("via"), len(erros)), ("Sim, siga", None, None, 1))
        self.passar(ident)
        self.assertFalse(any("o dono respondeu" in a for a in self.told_chief()))

    def test_o_chief_nao_passa_por_cima_do_dono_que_tocou_um_instante_antes(self):
        ident, trancado = self.perguntar(), self.d.trancado

        def dono_antes():
            self.d.trancado = trancado
            self.responder(ident, opcao="Não")
            return trancado()
        self.d.trancado = dono_antes
        with self.assertRaisesRegex(self.crew.Fail, "already answered: Não"):
            self.do_chief(ident)
        self.assertEqual((self.crew.decisions()[ident]["answer"], self.levados), ("Não", []))

    def test_entrega_que_quebra_reabre_e_da_para_responder_de_novo(self):
        ident, inteira = self.perguntar(), self.crew.module("crew_conversa").entregar
        self.crew.module("crew_conversa").entregar = mock.Mock(side_effect=self.crew.Fail("send", "painel sumiu"))
        with self.assertRaisesRegex(self.crew.Fail, "painel sumiu"):
            self.do_chief(ident)
        self.assertEqual(self.faltam(), [ident])
        self.crew.module("crew_conversa").entregar = inteira
        self.do_chief(ident)
        self.assertEqual(self.levados, [(ident, "Sim, siga")])

    def test_responde_e_desfaz_enquanto_a_entrega_demora(self):
        lenta, outra = self.perguntar(), self.perguntar("outra?")
        self.responder(lenta, opcao="Sim")
        self.mudar(lenta, answered_at=ha(31))
        ditos = []

        def demora(d, texto):
            ditos.append(texto)
            if len(ditos) == 1:
                self.responder(outra, opcao="Não")
                self.desfazer(lenta)
        with mock.patch.object(self.crew.module("crew_fila"), "ESPERA_DA_TRAVA_SEGUNDOS", 0.2):
            self.crew.module("crew_conversa").entregar = demora
            self.d.rodada()
        self.assertEqual((self.crew.decisions()[lenta]["status"], self.crew.decisions()[outra]["status"]), ("open", "answered"))
        self.assertFalse(any("o dono respondeu " + lenta in a for a in self.told_chief()))
        self.d.rodada()
        self.assertIn("DESFEZ a resposta «Sim»", ditos[1])

    def test_queda_no_meio_da_entrega_entrega_de_novo(self):
        ident = self.perguntar()
        self.responder(ident, opcao="Sim")
        self.crew.module("crew_conversa").entregar = mock.Mock(side_effect=KeyboardInterrupt)
        with self.assertRaises(KeyboardInterrupt):
            self.passar(ident)
        self.crew.module("crew_conversa").entregar = lambda d, texto: self.levados.append(texto)
        self.d.rodada()
        self.assertEqual(self.levados, ["Sim"])

    def cair_no_meio(self, ident, texto="Sim, siga"):
        inteira = self.crew.module("crew_conversa").entregar
        self.crew.module("crew_conversa").entregar = mock.Mock(side_effect=KeyboardInterrupt)
        with self.assertRaises(KeyboardInterrupt):
            self.do_chief(ident, texto)
        self.crew.module("crew_conversa").entregar = inteira

    def test_answer_interrompido_no_meio_se_repete_e_chega_uma_vez(self):
        ident = self.perguntar()
        self.cair_no_meio(ident)
        self.passar(ident)
        self.assertFalse(any("o dono respondeu" in a for a in self.told_chief()))
        with self.assertRaisesRegex(self.crew.Fail, "repeat the same answer"):
            self.do_chief(ident, "Não")
        self.assertTrue(self.do_chief(ident)["delivered"])
        self.assertEqual((self.levados, self.crew.decisions()[ident]["entrega"]), ([(ident, "Sim, siga")], "feita"))
        self.assertTrue(self.do_chief(ident)["repetida"])
        self.assertEqual(len(self.levados), 1)

    def test_answer_que_nao_chegou_se_repete_e_chega_quando_o_worker_volta(self):
        ident = self.perguntar()
        inteira = self.crew.module("crew_conversa").entregar
        self.crew.module("crew_conversa").entregar = mock.Mock(return_value="not delivered: the worker is closed or its Pi is gone")
        for _ in range(2):
            volta = self.do_chief(ident)
            self.assertEqual((volta["delivered"], volta["repetida"]), (False, False))
        self.crew.module("crew_conversa").entregar = inteira
        self.assertTrue(self.do_chief(ident)["delivered"])
        self.assertTrue(self.do_chief(ident)["repetida"])
        self.assertEqual((self.levados, self.crew.decisions()[ident]["entrega"]), ([(ident, "Sim, siga")], "feita"))

    def test_decisao_do_proprio_chief_nao_fica_a_caminho(self):
        ident = self.perguntar()
        self.crew.module("crew_conversa").entregar = mock.Mock(return_value="a decision of the chief's own: act on it")
        self.do_chief(ident)
        self.assertEqual(self.crew.decisions()[ident]["entrega"], "feita")

    def test_answer_nao_se_repete_por_cima_do_toque_do_dono(self):
        ident = self.perguntar()
        self.responder(ident, opcao="Sim")
        with self.assertRaisesRegex(self.crew.Fail, "already answered"):
            self.do_chief(ident, "Sim")

    def test_resposta_do_dono_a_caminho_nao_pede_para_o_chief_repetir(self):
        ident = self.perguntar()
        self.responder(ident, opcao="Sim")
        self.mudar(ident, entrega="indo")
        with self.assertRaisesRegex(self.crew.Fail, "already answered: Sim$"):
            self.do_chief(ident, "Não")

    def test_resposta_do_chief_nao_faz_ler_a_conversa_dele_atras_de_recibo(self):
        self.do_chief(self.perguntar())
        self.crew.module("crew_recibo").ler = mock.Mock(side_effect=AssertionError("leu"))
        self.d.rodada()

    def test_repeticao_que_falha_reabre(self):
        ident = self.perguntar()
        self.cair_no_meio(ident)
        self.crew.module("crew_conversa").entregar = mock.Mock(side_effect=self.crew.Fail("send", "painel sumiu"))
        with self.assertRaisesRegex(self.crew.Fail, "painel sumiu"):
            self.do_chief(ident)
        self.assertEqual((self.faltam(), self.crew.decisions()[ident]["entrega"]), ([ident], None))


class OutraMaquina(DecisoesCase):
    def setUp(self):
        super().setUp()
        self.frota, self.la, self.ouviu, self.caem = self.crew.module("crew_frota"), {}, [], []
        self.frota.maquina_do_pedido = lambda _: ("pc", "D7")
        self.frota.repassar = self.repassar

    def repassar(self, _maquina, argv):
        repetida = argv[0] == "answer" and self.la.get("D7") == argv[3]
        if argv[0] == "answer" and "D7" in self.la and not repetida:
            raise self.crew.Fail("answer", "pc: D7 was already answered: " + self.la["D7"])
        if argv[0] == "answer":
            self.la["D7"] = argv[3]
        if not repetida:
            self.ouviu.append(argv[3])
        if self.caem:
            raise self.caem.pop()
        return dict(ok=True, repetida=repetida)

    def test_answer_que_nao_chegou_la_se_repete(self):
        ident = self.perguntar()
        pedido = types.SimpleNamespace(id=ident, answer="Sim", fn=None)
        voltas = [dict(ok=True, delivered=False, note="not delivered: fechado"), dict(ok=True, delivered=True, note=None)]
        self.frota.repassar = mock.Mock(side_effect=voltas)
        self.assertFalse(self.frota.responder(pedido)["delivered"])
        self.assertTrue(self.frota.responder(pedido)["delivered"])
        self.assertTrue(self.frota.responder(pedido)["repetida"])
        self.assertEqual((self.frota.repassar.call_count, self.crew.decisions()[ident]["entrega"]), (2, "feita"))

    def test_answer_do_chief_interrompido_se_repete_la(self):
        ident = self.perguntar()
        pedido = types.SimpleNamespace(id=ident, answer="Sim", fn=mock.Mock(side_effect=AssertionError("foi por aqui")))
        self.caem.append(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.frota.responder(pedido)
        self.assertEqual(self.frota.responder(pedido)["na_maquina"], "D7")
        self.assertTrue(self.frota.responder(pedido)["repetida"])
        self.assertEqual((self.ouviu, self.crew.decisions()[ident]["entrega"]), (["Sim"], "feita"))


class SemSlide(DecisoesCase):
    def test_fazer_o_recomendado_pede_segundo_toque_e_diz_o_que_foi_aprovado(self):
        ident = self.ask("Posso gastar US$ 50 no anúncio?", recommend="Pagar US$ 50 agora", para="dono")["id"]
        self.recusa("falta confirmar", ident, opcao="Fazer o recomendado")
        self.assertEqual([o["confirma"] for o in self.d.lista()["faltam"][0]["opcoes"]], [True, False])
        self.responder(ident, opcao="Fazer o recomendado", confirmado=True)
        self.assertIn("Pagar US$ 50 agora", self.crew.decisions()[ident]["answer"])
        outra = self.ask("E mais US$ 50?", recommend="Pagar", para="dono")["id"]
        self.responder(outra, opcao="Não fazer")


class SegundoEnvio(DecisoesCase):
    def test_o_que_o_dono_manda_depois_chega_mesmo_se_a_resposta_do_chief_nao_chegou(self):
        ident = self.pagina()
        with mock.patch.object(self.crew.module("crew_conversa"), "entregar", return_value="not delivered: fechado"):
            self.crew.module("crew_conversa").answer(types.SimpleNamespace(id=ident, answer="Sim, siga"))
        self.mudar(ident, answered_at=ha(100))
        self.sessao(("troque o fundo", 40))
        self.d.recolher_das_paginas()
        self.assertIn("troque o fundo", self.crew.decisions()[ident]["answer"])

    def pagina(self, **campos):
        self.sessao()
        ident = self.perguntar(**dict(dict(opcoes=None, recomendada=None, motivo=None, se_errar=None, visual=None, pagina=PAGINA), **campos))
        self.mudar(ident, at=ha(900))
        return ident

    def test_o_que_ele_envia_depois_tambem_chega_uma_vez(self):
        ident = self.pagina()
        self.sessao(("pode publicar", 300))
        self.d.rodada()
        self.sessao(("pode publicar", 300), ("espera, NÃO publica ainda", 5))
        self.d.rodada()
        self.assertEqual(len(self.levados), 1)
        self.sessao(("pode publicar", 300), ("espera, NÃO publica ainda", 25))
        self.d.rodada()
        self.d.rodada()
        self.assertEqual(len(self.levados), 2)
        self.assertIn("NÃO publica ainda", self.levados[1][1])
        self.assertNotIn("pode publicar", self.levados[1][1])
        self.assertIn("NÃO publica ainda", self.told_chief()[-1])
        self.assertIn("NÃO publica ainda", self.crew.decisions()[ident]["answer"])

    def test_o_envio_de_uma_pergunta_nova_na_mesma_pagina_nao_vai_para_a_velha(self):
        velha = self.pagina()
        self.sessao(("sim", 300))
        self.d.rodada()
        nova = self.perguntar("e agora?", opcoes=None, recomendada=None, motivo=None, se_errar=None, visual=None, pagina=PAGINA)
        self.mudar(nova, at=ha(200))
        self.sessao(("sim", 300), ("da nova", 60))
        self.d.rodada()
        self.assertEqual([i for i, _ in self.levados], [velha, nova])

    def test_texto_de_pagina_que_gasta_nao_aprova(self):
        ident = self.pagina()
        self.mudar(ident, tipo="gasto")
        self.sessao(("Sim", 60))
        self.d.rodada()
        self.assertIn("sem aprovar", self.crew.decisions()[ident]["answer"])


class Gasto(DecisoesCase):
    def test_so_o_que_nao_faz_nada_vale_com_um_toque(self):
        opcoes = [dict(nome="Gastar US$ 5", aprova=True), dict(nome="Gastar US$ 50", aprova=True), dict(nome="Não", nada=True)]
        gasto = dict(tipo="gasto", efeito="gasta o valor da opção", recomendada="Não")
        ident = self.perguntar(opcoes=opcoes, **gasto)
        self.recusa("falta confirmar", ident, opcao="Gastar US$ 50")
        self.assertEqual([o["confirma"] for o in self.d.lista()["faltam"][0]["opcoes"]], [True, True, False])
        self.responder(ident, opcao="Não")
        antiga = self.perguntar(opcoes=opcoes, **gasto)
        self.mudar(antiga, opcoes=[dict(nome="Gastar US$ 5", aprova=True), dict(nome="Gastar US$ 50")])
        self.recusa("falta confirmar", antiga, opcao="Gastar US$ 50")

    def test_o_slide_diz_o_que_cada_opcao_faz(self):
        sim, nao = dict(nome="Sim", aprova=True), dict(nome="Não", nada=True)
        base = dict(tipo="gasto", efeito="gasta US$ 9")
        errados = (dict(base, opcoes=[sim, dict(nome="Não")]), dict(base, opcoes=[dict(sim, nada=True), nao]), dict(base, opcoes=[dict(nome="Sim", nada=True), nao]),
                   dict(opcoes=[dict(nome="Sim"), nao]), dict(base, opcoes=[sim, nao], pagina=PAGINA))
        for errado in errados:
            with self.subTest(errado), self.assertRaisesRegex(self.crew.Fail, "slide: "):
                self.perguntar(**errado)


class Disco(DecisoesCase):
    def test_nova_tentativa_so_diz_salva_quando_o_disco_confirma(self):
        ident, notas = self.perguntar(), self.crew.module("crew_notas")
        nota = dict(id=ident, evento="a" * 32, texto="oi")
        with mock.patch.object(os, "fsync", side_effect=OSError("cheio")):
            for _ in range(2):
                with self.assertRaises(OSError):
                    self.responder(ident, opcao="Sim")
                with self.assertRaises(OSError):
                    notas.anotar(nota)
        self.assertTrue(self.responder(ident, opcao="Sim")["ok"])
        self.assertTrue(notas.anotar(nota)["ok"])

    def test_desfazer_so_a_resposta_que_estava_na_tela(self):
        ident = self.perguntar()
        self.responder(ident, opcao="Sim")
        na_tela = self.crew.decisions()[ident]["answered_at"]
        self.mudar(ident, answered_at=ha(5), answer="Não", opcao="Não")
        with self.assertRaisesRegex(self.crew.Fail, "mudou"):
            self.d.desfazer(dict(id=ident, versao=na_tela))
        self.assertEqual(self.crew.decisions()[ident]["answer"], "Não")

    def test_resumo_da_rodada_so_traz_o_que_veio_depois(self):
        antes, depois, _ = self.perguntar(), self.perguntar("Publico hoje?"), self.perguntar("falta esta?")
        self.responder(antes, opcao="Não")
        self.mudar(antes, answered_at=ha(600))
        self.responder(depois, opcao="Sim")
        for evento, texto in (("b", "com calma"), ("c", "apagada")):
            self.crew.module("crew_notas").anotar(dict(id=depois, evento=evento * 32, texto=texto))
        self.crew.module("crew_notas").apagar(dict(evento="c" * 32))
        feita, nota, falta = self.d.resumo_da_rodada(ha(60))
        self.assertIn("Publico hoje?: Sim", feita)
        self.assertIn("com calma", nota)
        self.assertIn("1 sem resposta", falta)


if __name__ == "__main__":
    unittest.main()
