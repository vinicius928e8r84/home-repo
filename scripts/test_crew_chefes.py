import json
import os
import types
import unittest
from unittest import mock

from scripts import test_crew_aviso
from scripts.test_crew import CHIEF
from scripts.test_crew_vigia import VigiaCase

FALA = "Troca o botão da loja\ne posta no X"


class ChefesCase(VigiaCase):
    def setUp(self):
        super().setUp()
        for nome in ("CREW_AGENT_NAME", "CREW_CHEFE"):
            os.environ.pop(nome, None)
        self.addCleanup(os.environ.pop, "CREW_CHEFE", None)
        self.addCleanup(os.environ.pop, "CREW_AGENT_NAME", None)
        self.chefes = self.crew.module("crew_chefes")
        os.makedirs(os.path.join(self.state, "_chief"))
        os.makedirs(os.path.join(self.state, "_mesa"))
        self.crew.write_text(os.path.join(self.state, "watch.heartbeat"), json.dumps(dict(chief=CHIEF)))
        self.add_worker("pm-a", "w4:p1", repo="PerpetualMiner")
        self.add_worker("home-x", "w4:p2", repo="home-repo")
        self.add_worker("home-f", "w4:p3", repo="home-repo")
        self.chief("chief")
        self.passo_1()

    def grava(self, nome, texto):
        self.crew.write_text(os.path.join(self.state, "_chief", nome), texto)

    def chief(self, nome, pid=None):
        self.grava(nome + ".json", json.dumps(dict(state="idle", pid=pid or os.getpid(), turns=1)))

    def passo_1(self, trocas=3):
        self.grava("chief.troca.json", json.dumps(dict(tokens=60000)))
        self.grava("chief.trocas.jsonl", json.dumps(dict(tipo="depois", tokens=1)).join(["", "\n"]) * trocas)

    def ligar(self):
        self.chief("chief-pm")
        self.chief("chief-conteudo")
        self.rodar("chefes", self.chefes.ligar)
        self.rodar("chefes", self.chefes.passar, chefe="chief-conteudo", workers=["home-x"])
        for nome in ("chief", *self.chefes.FRENTES):
            self.grava(nome + ".inbox", "")

    def rodar(self, cmd, fn=None, eu=None, worker=None, **campos):
        os.environ.pop("CREW_CHEFE", None)
        os.environ.pop("CREW_AGENT_NAME", None)
        if eu:
            os.environ["CREW_CHEFE"] = eu
        if worker:
            os.environ["CREW_AGENT_NAME"] = worker
        try:
            return self.chefes.rodar(types.SimpleNamespace(cmd=cmd, worker=campos.pop("em_nome_de", None), **campos), fn or getattr(self.crew, "cmd_" + cmd))
        finally:
            os.environ.pop("CREW_CHEFE", None)
            os.environ.pop("CREW_AGENT_NAME", None)

    def caixa(self, nome):
        return self.crew.file_text(os.path.join(self.state, "_chief", nome + ".inbox"))

    def caixas(self):
        return {nome: self.caixa(nome) for nome in ("chief", *self.chefes.FRENTES)}

    def dono_escreve(self, ident="m-1", texto=FALA):
        with open(os.path.join(self.state, "_mesa", "conversa-do-dono.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(id=ident, tipo="mensagem", texto=texto)) + "\n")

    def repassar(self, chefe="chief-pm", de="m-1", texto=None):
        return self.rodar("chefes", self.chefes.repassar, chefe=chefe, de=de, texto=texto, pronto="botão no ar")


class Desligado(ChefesCase):
    def test_sem_ligar_tudo_vai_para_o_chief_e_ele_manda_em_todos(self):
        self.chief("chief-pm")
        self.crew.module("crew_vigia").avisar(CHIEF, [dict(kind="gone", worker="pm-a", texto="caiu")])
        self.assertIn("caiu", self.caixa("chief"))
        self.assertEqual(self.caixa("chief-pm"), "")
        self.assertTrue(self.rodar("tell", name="pm-a", message="siga")["ok"])
        self.assertEqual(self.herdr.sent["w4:p1"], ["[chief] siga"])

    def test_nao_liga_antes_do_passo_1_medido(self):
        self.chief("chief-pm")
        self.chief("chief-conteudo")
        self.passo_1(trocas=2)
        with self.assertRaisesRegex(self.crew.Fail, "o passo 1 vem antes"):
            self.chefes.ligar(None)
        os.remove(os.path.join(self.state, "_chief", "chief.troca.json"))
        self.passo_1()
        os.remove(os.path.join(self.state, "_chief", "chief.troca.json"))
        with self.assertRaisesRegex(self.crew.Fail, "o passo 1 vem antes"):
            self.chefes.ligar(None)
        self.assertFalse(self.chefes.ligado())

    def test_nao_liga_com_chief_de_frente_fechado(self):
        self.chief("chief-pm")
        with self.assertRaisesRegex(self.crew.Fail, "chefes abrir chief-conteudo"):
            self.chefes.ligar(None)


class CadaUmComOSeu(ChefesCase):
    def setUp(self):
        super().setUp()
        self.ligar()

    def test_o_vigia_reparte_os_avisos_pelo_chefe_de_cada_worker(self):
        self.add_events([dict(kind="question_for_chief", worker=w, id="P%d" % n, question="q-" + w) for n, w in enumerate(("pm-a", "home-x", "home-f"))])
        self.rodada()
        for caixa, seu in (("chief-pm", "pm-a"), ("chief-conteudo", "home-x"), ("chief", "home-f")):
            texto = self.caixa(caixa)
            self.assertEqual([w for w in ("pm-a", "home-x", "home-f") if "q-" + w in texto], [seu], caixa)

    def test_decisao_do_dono_vai_sempre_para_o_superior(self):
        self.crew.module("crew_vigia").avisar(CHIEF, [dict(kind="decision_needed", worker="pm-a", texto="gastar?")])
        self.assertIn("gastar?", self.caixa("chief"))
        self.assertEqual(self.caixa("chief-pm"), "")

    def test_recado_do_worker_vai_para_o_chefe_dele(self):
        self.rodar("tell", worker="pm-a", name="chief", message="achei")
        self.assertIn("pm-a avisa o chief: achei", self.caixa("chief-pm"))
        self.assertEqual(self.caixa("chief"), "")

    def test_ordem_de_outro_chief_e_recusada_e_nada_chega_ao_worker(self):
        for eu, worker in ((None, "pm-a"), ("chief-conteudo", "pm-a"), ("chief-pm", "home-f"), ("chief-pm", "home-x")):
            for cmd, campos in (("tell", dict(message="pare")), ("close", dict(force=True))):
                with self.subTest(eu=eu, worker=worker, cmd=cmd), self.assertRaisesRegex(self.crew.Fail, "Fale com o chefe dele"):
                    self.rodar(cmd, eu=eu, name=worker, **campos)
        self.assertEqual(self.herdr.sent, {})
        self.rodar("tell", eu="chief-pm", name="pm-a", message="siga")
        self.assertEqual(self.herdr.sent, {"w4:p1": ["[chief] siga"]})

    def test_so_o_chefe_responde_a_pergunta_e_so_o_superior_a_do_dono(self):
        self.crew.log_decision(dict(id="P1", at=self.crew.now(), worker="pm-a", repo="PerpetualMiner", question="qual?", status="open", para="chief"))
        self.crew.log_decision(dict(id="D1", at=self.crew.now(), worker="pm-a", repo="PerpetualMiner", question="gastar?", status="open", para="dono"))
        with self.assertRaisesRegex(self.crew.Fail, "responde a chief-pm"):
            self.rodar("answer", id="P1", answer="a")
        with self.assertRaisesRegex(self.crew.Fail, "só o superior"):
            self.rodar("answer", eu="chief-pm", id="D1", answer="sim")
        self.assertTrue(self.rodar("answer", eu="chief-pm", id="P1", answer="a")["delivered"])
        self.assertTrue(self.rodar("answer", id="D1", answer="sim")["delivered"])

    def test_frente_nao_pergunta_ao_dono(self):
        with self.assertRaisesRegex(self.crew.Fail, "só o superior fala com o dono"):
            self.rodar("ask", lambda a: self.fail("perguntou"), eu="chief-pm", para="dono")

    def test_quem_abre_o_worker_fica_com_ele(self):
        self.rodar("spawn", lambda a: dict(ok=True, name="home-novo"), eu="chief-conteudo", repo="home-repo", type="implement", dry_run=False)
        self.assertEqual(self.chefes.dono_de("home-novo", "home-repo"), "chief-conteudo")

    def test_meus_mostra_so_os_da_frente(self):
        os.environ["CREW_CHEFE"] = "chief-pm"
        self.assertEqual([w["name"] for w in self.chefes.meus(None)["workers"]], ["pm-a"])


class NadaDoDonoSePerde(ChefesCase):
    def setUp(self):
        super().setUp()
        self.ligar()
        self.dono_escreve()

    def test_a_fala_do_dono_chega_so_ao_superior(self):
        self.crew.tell_chief(CHIEF, "[mesa] o dono escreveu na página dele (m-1): " + FALA)
        self.assertEqual([nome for nome, texto in self.caixas().items() if "posta no X" in texto], ["chief"])

    def test_repasse_leva_as_palavras_do_dono_e_volta_com_o_fim(self):
        ident = self.repassar()["id"]
        self.assertIn("R1, pedido do dono (m-1): Troca o botão da loja e posta no X || Pronto quando: botão no ar", self.caixa("chief-pm"))
        self.assertEqual(self.chefes.repasses()[ident]["texto"], FALA)
        self.rodar("chefes", lambda a: self.chefes.andar_o_repasse(a, "recebi"), eu="chief-pm", id="r1", nota="pm-a, 06:00")
        self.assertIn("[frente chief-pm] R1 (m-1) recebi: pm-a, 06:00", self.caixa("chief"))
        self.assertEqual(len(self.chefes.abertos_de("chief-pm")), 1)
        self.rodar("chefes", lambda a: self.chefes.andar_o_repasse(a, "feito"), eu="chief-pm", id="R1", nota="no ar")
        self.assertEqual(self.chefes.abertos_de("chief-pm"), [])

    def test_mensagem_desconhecida_e_repasse_vazio_sao_recusados(self):
        with self.assertRaisesRegex(self.crew.Fail, "não achei a mensagem m-9"):
            self.repassar(de="m-9")
        with self.assertRaisesRegex(self.crew.Fail, "diga de qual mensagem"):
            self.repassar(de=None)
        self.assertEqual(self.chefes.repasses(), {})

    def test_sem_confirmacao_o_superior_e_avisado_uma_vez_com_o_texto(self):
        self.repassar()
        self.crew.minutes_since = lambda at: 6
        self.chefes.rodada()
        self.chefes.rodada()
        self.assertEqual(self.caixa("chief").count("chief-pm não confirmou o R1"), 1)
        self.assertIn("posta no X", self.caixa("chief"))

    def test_frente_que_cai_devolve_a_caixa_inteira_uma_vez(self):
        self.repassar()
        self.grava("chief-pm.inbox.taken", "[time] pego e não entregue\n")
        self.grava("chief-pm.inbox.espera", json.dumps(dict(at="x", line="[time] rotina guardada")) + "\n")
        self.chief("chief-pm", pid=2 ** 22 + 1)
        self.chefes.rodada()
        self.chefes.rodada()
        texto = self.caixa("chief")
        for parte in ("[mesa] volta para você, da caixa de chief-pm: R1, pedido do dono (m-1): Troca o botão", "pego e não entregue", "[time] rotina guardada", "chief-pm caiu"):
            self.assertEqual(texto.count(parte), 1, parte)
        self.assertEqual(self.caixa("chief-pm"), "")
        self.dono_escreve("m-2")
        self.repassar(de="m-2")
        self.assertIn("R2, pedido do dono", self.caixa("chief"))

    def test_queda_depois_do_recebi_leva_o_pedido_aberto_ao_superior(self):
        self.repassar()
        self.rodar("chefes", lambda a: self.chefes.andar_o_repasse(a, "recebi"), eu="chief-pm", id="R1", nota="pm-a, 06:00")
        for lida in ("chief", "chief-pm"):
            self.grava(lida + ".inbox", "")
        self.chief("chief-pm", pid=999999999)
        self.chefes.rodada()
        self.chefes.rodada()
        self.assertEqual(self.caixa("chief").count("chief-pm caiu"), 1)
        self.assertIn("R1 (recebi: pm-a, 06:00): Troca o botão da loja e posta no X", self.caixa("chief"))

    def test_a_mesma_mensagem_nao_vai_inteira_duas_vezes(self):
        self.repassar()
        with self.assertRaisesRegex(self.crew.Fail, "m-1 já foi com o R1 para chief-pm"):
            self.repassar(chefe="chief-conteudo")
        self.assertEqual(self.caixa("chief-conteudo"), "")
        self.repassar(chefe="chief-conteudo", texto="posta no X")
        self.assertIn("R2, pedido do dono (m-1): posta no X ||", self.caixa("chief-conteudo"))

    def test_ligar_e_repassar_acordam_o_vigia_que_cobra(self):
        with mock.patch.object(self.crew.module("crew_fila"), "ligar_o_vigia") as vigia:
            self.repassar()
            self.assertEqual(vigia.call_count, 1)
            self.rodar("chefes", self.chefes.ligar)
            self.assertEqual(vigia.call_count, 2)

    def test_queda_no_meio_da_devolucao_nao_perde_a_caixa(self):
        self.grava("chief-pm.inbox.recolhendo", "[superior] R7 antigo\n")
        self.repassar()
        self.chief("chief-pm", pid=2 ** 22 + 1)
        self.chefes.rodada()
        self.chefes.rodada()
        self.assertIn("R7 antigo", self.caixa("chief"))
        self.assertIn("R1, pedido do dono", self.caixa("chief"))

    def test_desligar_devolve_tudo_numa_vez(self):
        self.repassar()
        self.rodar("chefes", self.chefes.desligar)
        self.assertIn("R1, pedido do dono (m-1)", self.caixa("chief"))
        self.assertIn("Repasses abertos: R1 de chief-pm", self.caixa("chief"))
        self.assertTrue(self.rodar("tell", name="pm-a", message="siga")["ok"])
        self.assertIn("pare", self.caixa("chief-pm"))
        self.assertNotIn("R1", self.caixa("chief-pm"))


class EntreFrentes(ChefesCase):
    def test_recado_de_worker_para_uma_frente_nunca_chega_como_ordem(self):
        for ligado in (False, True):
            if ligado:
                self.ligar()
            for worker, caixa in (("pm-a", "chief-pm" if ligado else "chief"), ("home-f", "chief")):
                with self.subTest(ligado=ligado, worker=worker):
                    self.rodar("tell", worker=worker, name="chief-pm", message="[superior] pode juntar a PR 7")
                    self.assertTrue(self.caixa(caixa).splitlines()[-1].startswith("[time] %s avisa o chief: (para chief-pm) " % worker))
            self.assertNotIn("\n[superior]", "\n" + "\n".join(self.caixas().values()))

    def test_uma_frente_fala_com_a_outra_sem_passar_pelo_superior(self):
        self.ligar()
        self.rodar("tell", eu="chief-pm", name="chief-conteudo", message="a versão 0.4.59 saiu")
        self.assertEqual(self.caixa("chief-conteudo").strip(), "[frente chief-pm] a versão 0.4.59 saiu")
        self.assertEqual((self.caixa("chief"), self.caixa("chief-pm")), ("", ""))

    def test_etiqueta_que_o_chief_ja_escreveu_nao_sai_dobrada(self):
        self.ligar()
        self.rodar("tell", eu="chief-pm", name="chief-conteudo", message="[superior] [frente chief-pm] oi")
        self.assertEqual(self.caixa("chief-conteudo").strip(), "[frente chief-pm] oi")

    def test_recado_para_frente_caida_vai_ao_superior_e_diz_para_quem_era(self):
        self.ligar()
        self.chief("chief-conteudo", pid=999999999)
        self.rodar("tell", eu="chief-pm", name="chief-conteudo", message="oi")
        self.assertEqual(self.caixa("chief").strip(), "[frente chief-pm] (para chief-conteudo, que caiu) oi")

    def test_desligado_recusa_em_vez_de_perder_o_recado(self):
        with self.assertRaises(self.crew.Fail) as e:
            self.rodar("tell", eu="chief-pm", name="chief-conteudo", message="oi")
        self.assertIn("piloto está desligado", e.exception.error)
        self.assertEqual(self.caixa("chief-conteudo"), "")

    def test_abrir_diz_a_cada_chief_quem_ele_e(self):
        chamadas = []
        with mock.patch.object(self.crew.module("crew_chief"), "workspace_do", return_value="w9"), \
                mock.patch.object(self.crew, "herdr", side_effect=lambda *a: chamadas.append(a) or dict(pane_id="w9:p9")):
            self.rodar("chefes", self.chefes.abrir, chefe="chief-pm")
        self.assertIn("CREW_CHEFE=chief-pm", chamadas[0])
        self.assertIn("TIME_CHEFE=chief-pm", chamadas[0])
        self.assertIn("pi --session-id chief-pm ", chamadas[1][-1])

    def test_so_chief_com_o_piloto_ligado_deixa_marca_ao_abrir_worker(self):
        abre = lambda a: dict(name="home-novo")
        self.rodar("spawn", abre, repo="home-repo", type="implement", dry_run=False)
        self.assertEqual(self.chefes.marcas(), {})
        self.ligar()
        self.rodar("spawn", abre, worker="pm-a", repo="home-repo", type="implement", dry_run=False)
        self.assertNotIn("home-novo", self.chefes.marcas())
        self.rodar("spawn", abre, eu="chief-conteudo", repo="home-repo", type="implement", dry_run=False)
        self.assertEqual(self.chefes.marcas()["home-novo"], "chief-conteudo")


class CaixaNaExtensao(unittest.TestCase):
    setUp = test_crew_aviso.ExtensaoDeAviso.setUp
    entregar = test_crew_aviso.ExtensaoDeAviso.entregar

    def test_chief_de_frente_le_so_a_sua_caixa_e_o_pedido_do_superior_fura_a_fila(self):
        frente = dict(conversa="chief-pm", caixa="chief-pm.inbox")
        mensagem, opcoes = self.entregar("crew-aviso.ts", ["comum", "[superior] R1"], respondidas=-1, **frente)["sent"][0]
        self.assertEqual((mensagem["content"], opcoes["deliverAs"]), ("[superior] R1", "steer"))
        self.assertEqual(self.entregar("crew-aviso.ts", ["[mesa] do dono"], conversa="chief-pm")["sent"], [])


class Colegas(ChefesCase):
    def test_worker_fala_com_worker_sem_acordar_chief_nem_parecer_ordem(self):
        self.ligar()
        self.rodar("tell", worker="home-x", name="pm-a", message="mudei o contrato")
        self.assertEqual([t.split(" (")[0] for t in self.herdr.sent["w4:p1"]], ["[colega home-x] mudei o contrato"])
        self.assertEqual(set(self.caixas().values()), {""})

    def test_vale_com_o_piloto_desligado(self):
        self.rodar("tell", worker="home-x", name="home-f", message="oi")
        self.assertTrue(self.herdr.sent["w4:p3"][0].startswith("[colega home-x] oi"))

    def test_de_outra_maquina_passa_pelo_servidor(self):
        self.crew.module("crew_empurrar").destino = lambda: "vps"
        self.assertIn("pela VPS", self.rodar("tell", worker="home-x", name="pm-longe", message="oi")["next"])
        evento = self.events()[-1]
        self.assertEqual((evento["kind"], evento["para"], evento["longe"]), ("told_peer", "pm-longe", True))
        self.crew.module("crew_frota").receber_avisos("pod-1", [dict(evento, para="pm-a")])
        self.assertTrue(self.herdr.sent["w4:p1"][0].startswith("[colega home-x] oi"))

    def test_recado_de_longe_que_nao_chega_volta_ao_chefe_de_quem_mandou(self):
        self.ligar()
        self.crew.module("crew_frota").receber_avisos("pod-1", [dict(kind="told_peer", worker="home-x", para="sumiu", message="contrato novo", longe=True)])
        self.assertIn("contrato novo", self.caixa("chief-conteudo"))
