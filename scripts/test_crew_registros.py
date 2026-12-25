import contextlib
import io
import json
import os
import subprocess
import sys
import types
import unittest
from unittest import mock

from scripts.test_crew import CrewCase, minutes_ago
from scripts.test_crew_fila import SEM_MEMORIA, FilaCase
from scripts.test_crew_frota import Repasse
from scripts.test_crew_maquinas import Receptor, evento
from scripts.test_crew_meta_ilegivel import DiscoCheio

CORTADA = '{"kind": "turn_ended", "worker": "t-j'
FILA_CORTADA = '{"tarefas": [{"name": "t-antiga", "tipo": "impl'


class Queda(BaseException):
    pass


def cair(*_a, **_k):
    raise Queda


class RegistroColadoNaLinhaCortada(CrewCase):
    def cortar(self, caminho):
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "a", encoding="utf-8") as f:
            f.write(CORTADA)

    def inteiros(self, caminho):
        with contextlib.redirect_stderr(io.StringIO()):
            return self.crew.jsonl_entries(caminho, self.crew.jsonl_lines(caminho))

    def test_o_registro_seguinte_a_uma_linha_cortada_e_lido(self):
        dono, mesa = self.crew.module("crew_dono"), self.crew.module("crew_mesa")
        metricas, ciclo = self.crew.module("crew_metricas"), self.crew.module("crew_ciclo")
        gravadores = [(self.crew.EVENTS, lambda e: self.crew.emit("merged", "t-job", **e)), (self.crew.DECISIONS, self.crew.log_decision),
                      (dono.arquivo(), dono.gravar), (mesa.diario(), mesa.gravar_entrada), (metricas.arquivo(), metricas.gravar), (ciclo.arquivo(), ciclo.gravar)]
        for caminho, gravar in gravadores:
            with self.subTest(os.path.basename(caminho)):
                self.assertTrue(os.path.abspath(caminho).startswith(os.path.abspath(self.tmp)))
                self.cortar(caminho)
                gravar(dict(id="A1", texto="não"))
                gravar(dict(id="A2", texto="sim"))
                lidos, ruins = self.inteiros(caminho)
                self.assertEqual(([e["id"] for e in lidos], ruins), (["A1", "A2"], 1))

    def test_o_evento_depois_do_corte_chega_ao_vigia_que_ja_contou_a_linha_cortada(self):
        self.crew.emit("spawned", "t-job")
        self.cortar(self.crew.EVENTS)
        vistos = len(self.crew.read_events())
        self.crew.emit("stopped", "t-job", cause="disco")
        self.assertEqual([e["kind"] for e in self.crew.read_events()[vistos:]], ["stopped"])


    def test_a_pergunta_do_ask_py_depois_de_uma_linha_cortada_e_lida(self):
        perguntas = os.path.join(self.tmp, "asks.jsonl")
        self.cortar(perguntas)
        argv = [sys.executable, "-c", self.crew.module("crew_remote").ASK_SCRIPT, "qual?", "--recommend", "não"]
        for _ in range(2):
            subprocess.run(argv, env=dict(os.environ, CREW_STATE_FILE=os.path.join(self.tmp, "state.json"), TIME_STATE_FILE=""), check=True, capture_output=True)
        lidas, ruins = self.inteiros(perguntas)
        self.assertEqual(([e["recommend"] for e in lidas], ruins), (["não", "não"], 1))


class LinhaCortadaNoMeioDeUmaLetra(CrewCase):
    def cortar_no_acento(self, caminho):
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "ab") as f:
            f.write('{"question": "nã'.encode("utf-8")[:-1])

    def test_o_vigia_le_os_eventos(self):
        self.cortar_no_acento(self.crew.EVENTS)
        self.crew.emit("stopped", "t-job", cause="disco")
        self.assertEqual([e["kind"] for e in self.crew.read_events() if e], ["stopped"])

    def test_as_decisoes_sao_lidas(self):
        self.cortar_no_acento(self.crew.DECISIONS)
        self.crew.log_decision(dict(id="A1", status="open"))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(list(self.crew.decisions()), ["A1"])

    def test_a_busca_na_outra_maquina_traz_as_perguntas(self):
        pasta = os.path.join(self.tmp, "remoto")
        self.cortar_no_acento(os.path.join(pasta, "asks.jsonl"))
        with open(os.path.join(pasta, "asks.jsonl"), "ab") as f:
            f.write(b'\n{"question": "qual?"}\n')
        script = self.crew.module("crew_remote").PULL_SCRIPT
        saida = subprocess.run([sys.executable, "-c", script, os.path.join(self.tmp, "pi-agent"), pasta, self.tmp, minutes_ago(1)],
                               capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertIn('{"question": "qual?"}', json.loads(saida.stdout)[pasta]["asks"])


class EventoDaMaquinaColado(Receptor):
    def test_o_evento_da_maquina_depois_de_uma_linha_cortada_e_lido(self):
        os.makedirs(self.state, exist_ok=True)
        with open(self.crew.EVENTS, "a", encoding="utf-8") as f:
            f.write(CORTADA)
        self.empurrar([evento("stopped", cause="disco")])
        self.assertEqual([e and e["kind"] for e in self.crew.read_events()], [None, "stopped"])


class EventsComDiscoCheio(CrewCase):
    def events_agora(self):
        return [e["worker"] for e in self.crew.cmd_events(types.SimpleNamespace(all=False))["events"]]

    def test_disco_cheio_nao_faz_o_historico_voltar(self):
        for nome in ("a", "b", "c"):
            self.crew.emit("merged", nome)
        self.assertEqual(self.events_agora(), ["a", "b", "c"])
        self.crew.emit("merged", "d")
        abrir = lambda caminho, modo="r", **k: DiscoCheio(open(caminho, modo, **k)) if "w" in modo else open(caminho, modo, **k)
        with mock.patch.object(self.crew, "open", abrir, create=True), self.assertRaises(OSError):
            self.events_agora()
        self.assertEqual(self.events_agora(), ["d"])
        self.assertEqual(self.events_agora(), [])

    def test_o_cursor_de_hoje_continua_valendo(self):
        for nome in ("a", "b"):
            self.crew.emit("merged", nome)
        with open(self.crew.CURSOR, "w") as f:
            f.write("1")
        self.assertEqual(self.events_agora(), ["b"])


class FilaIlegivel(FilaCase):
    def setUp(self):
        super().setUp()
        self.caminho = os.path.join(self.state, "_fila.json")
        with open(self.caminho, "w", encoding="utf-8") as f:
            f.write(FILA_CORTADA)

    def bruto(self):
        with open(self.caminho, encoding="utf-8") as f:
            return f.read()

    def test_nada_e_gravado_por_cima_e_o_erro_diz_o_arquivo(self):
        self.recursos(folga=False, motivo=SEM_MEMORIA)
        for tentar in (self.spawn, self.fila, self.crew.module("crew_fila").rodada):
            with self.assertRaises(self.crew.Fail) as erro:
                tentar()
            self.assertIn("_fila.json ilegível", erro.exception.error)
        self.assertEqual(self.bruto(), FILA_CORTADA)

    def test_json_que_nao_e_uma_fila_tambem_e_ilegivel(self):
        self.recursos(folga=False, motivo=SEM_MEMORIA)
        for torto in ("", "null", "[]"):
            with open(self.caminho, "w", encoding="utf-8") as f:
                f.write(torto)
            with self.assertRaises(self.crew.Fail):
                self.spawn()
            self.assertEqual(self.bruto(), torto)

    def test_o_vigia_segue_e_a_mesa_mostra_o_arquivo(self):
        self.crew.emit("fila_espera", "t-antiga", motivo=SEM_MEMORIA, minutos=20)
        with open(self.crew.NOTIFIED, "w") as f:
            f.write("0")
        self.watch()
        self.assertIn("t-antiga: espera na Fila", " ".join(self.told_chief()))
        mesa = io.StringIO()
        with contextlib.redirect_stdout(mesa):
            self.crew.cmd_mesa(types.SimpleNamespace(json=False))
        self.assertIn("_fila.json ilegível", mesa.getvalue())
        self.assertEqual(self.bruto(), FILA_CORTADA)

    def test_o_pacote_da_maquina_leva_o_defeito_e_os_workers(self):
        self.add_worker("t-job")
        pacote = self.crew.module("crew_empurrar").pacote({})
        self.assertEqual((pacote["abertos"], pacote["fila"]), (["t-job"], []))
        self.assertIn("_fila.json ilegível", pacote["workers"]["fila"]["ilegivel"])

    def test_fila_de_hoje_e_fila_que_nao_existe_continuam_funcionando(self):
        self.recursos(folga=False, motivo=SEM_MEMORIA)
        os.remove(self.caminho)
        self.assertEqual(self.crew.ilegiveis(), [])
        self.spawn()
        self.spawn("outra")
        self.assertEqual(self.nomes_na_fila(), ["t-job", "t-outra"])


class QuedaAntesDeMarcarComoVisto(Receptor):
    def cair_ao_gravar(self, nome):
        gravar = self.crew.write_text

        def gravar_ou_cair(caminho, texto):
            if os.path.basename(caminho) == nome:
                raise Queda
            gravar(caminho, texto)
        return mock.patch.object(self.crew, "write_text", gravar_ou_cair)

    def tipos(self, *tipos):
        return [e["kind"] for e in self.events() if e["kind"] in tipos]

    def pergunta(self, texto="qual banco?", quando=5):
        return json.dumps(dict(at=minutes_ago(quando), question=texto, recommend="sqlite", para="chief")) + "\n"

    def test_o_vigia_nao_repete_o_que_ja_gravou_do_worker(self):
        meta = self.add_worker(turns=3)
        with open(meta["report"], "w", encoding="utf-8") as f:
            f.write("**Resultado**: feito")
        for _ in range(2):
            with self.cair_ao_gravar("watch.json"), self.assertRaises(Queda):
                self.watch()
        self.watch(rounds=2)
        self.assertEqual(self.tipos("turn_ended", "report_written"), ["turn_ended", "report_written"])

    def test_o_mesmo_fato_que_acontece_de_novo_e_gravado_de_novo(self):
        meta = self.add_worker()
        for estado in ("gone", "idle", "gone"):
            with open(meta["state_file"], "w", encoding="utf-8") as f:
                json.dump(dict(state=estado, turns=1), f)
            self.watch()
        self.assertEqual(self.tipos("gone"), ["gone", "gone"])

    def test_parada_repetida_depois_da_retomada_e_gravada_de_novo(self):
        meta = self.add_worker()

        def parou_com(turnos):
            with open(meta["state_file"], "w", encoding="utf-8") as f:
                json.dump(dict(state="gone", turns=turnos), f)
        parou_com(9)
        with self.cair_ao_gravar("watch.json"), self.assertRaises(Queda):
            self.watch()
        self.crew.emit("resumed", "t-job", causa="disco")
        parou_com(2)
        self.watch()
        self.assertEqual(self.tipos("turn_ended", "gone"), ["turn_ended", "gone", "turn_ended", "gone"])

    def test_worker_novo_com_o_nome_de_um_antigo_grava_os_seus(self):
        self.crew.emit("turn_ended", "t-job", turns=1)
        self.crew.emit("closed", "t-job")
        self.crew.emit("spawned", "t-job")
        self.add_worker(turns=1)
        self.watch()
        self.assertEqual(self.tipos("turn_ended"), ["turn_ended", "turn_ended"])

    def test_watch_json_de_hoje_continua_valendo(self):
        self.add_worker(turns=2)
        with open(os.path.join(self.state, "t-job", "watch.json"), "w", encoding="utf-8") as f:
            json.dump(dict(state="working", turns=2), f)
        self.watch()
        self.assertEqual(self.tipos("turn_ended"), [])

    def test_a_pergunta_do_worker_remoto_entra_uma_vez_e_o_chief_fica_sabendo(self):
        remoto, meta = self.crew.module("crew_remote"), self.add_worker()
        texto = self.pergunta()
        with mock.patch.object(self.crew, "emit", cair), self.assertRaises(Queda):
            remoto.register_asks(meta, texto)
        for _ in range(2):
            with self.cair_ao_gravar("asks.seen"), self.assertRaises(Queda):
                remoto.register_asks(meta, texto)
        remoto.register_asks(meta, texto + self.pergunta(quando=1))
        self.assertEqual(sorted(self.crew.decisions()), ["P1", "P2"])
        self.assertEqual([e["id"] for e in self.events() if e["kind"] == "question_for_chief"], ["P1", "P2"])

    def test_o_evento_da_maquina_entra_uma_vez(self):
        eventos = [evento("stopped", cause="disco"), evento("turn_ended", turns=2)]
        with mock.patch.object(self.maquinas, "gravar_ficha", cair), self.assertRaises(Queda):
            self.empurrar(eventos)
        self.empurrar(eventos + [evento("turn_ended", turns=3)])
        self.assertEqual([(e["kind"], e["posicao"]) for e in self.da_maquina()], [("stopped", 0), ("turn_ended", 1), ("turn_ended", 2)])

    def test_maquina_muda_e_maquina_de_volta_entram_uma_vez(self):
        self.empurrar([evento("turn_ended", turns=1)])
        self.clock.now += 3600
        with mock.patch.object(self.maquinas, "gravar_ficha", cair), self.assertRaises(Queda):
            self.maquinas.rodada()
        self.maquinas.rodada()
        with mock.patch.object(self.maquinas, "gravar_ficha", cair), self.assertRaises(Queda):
            self.empurrar(desde=1)
        self.empurrar(desde=1)
        self.clock.now += 3600
        self.maquinas.rodada()
        self.assertEqual(self.tipos("maquina_muda", "maquina_voltou"), ["maquina_muda", "maquina_voltou", "maquina_muda"])

    def test_ficha_de_hoje_continua_valendo(self):
        self.empurrar([evento("turn_ended", turns=1)])
        ficha = self.maquinas.ficha_de("pc")
        ficha.pop("eventos", None)
        with open(os.path.join(self.maquinas.pasta("pc"), "ficha.json"), "w", encoding="utf-8") as f:
            json.dump(ficha, f)
        resposta = self.empurrar([evento("turn_ended", turns=1), evento("stopped", cause="disco")])
        self.assertEqual((resposta["cursor"], [e["kind"] for e in self.da_maquina()]), (2, ["turn_ended", "stopped"]))

    def test_o_pedido_da_maquina_entra_uma_vez(self):
        pedidos = [dict(id="P1", at=minutes_ago(5), worker="pc-job", repo="Test", question="qual banco?", para="chief", status="open")]
        with self.cair_ao_gravar("pedidos.json"), self.assertRaises(Queda):
            self.empurrar(pedidos=pedidos)
        self.empurrar(pedidos=pedidos)
        self.assertEqual([d["question"] for d in self.crew.decisions().values()], ["[pc] qual banco?"])
        self.assertEqual(self.crew.module("crew_frota").pedidos_de("pc"), {"P1": "P1"})


class RespostaCujoRetornoSePerde(Repasse):
    retorno_chega = False

    def setUp(self):
        super().setUp()
        self.add_worker("pc-job")
        self.local = self.crew.module("crew_conversa").register("pc-job", "home", dict(question="qual banco?", recommend="sqlite"), "chief")["id"]
        self.watch()
        with self.na_vps():
            [self.id] = self.crew.decisions()

    def entregar_e_perder_o_retorno(self, comando, input=None, **_):
        lido = self.analisar(json.loads(input)["argv"])
        fora_da_vps = {nome: getattr(self.crew, nome) for nome in ("STATE", "EVENTS", "DECISIONS")}
        self.crew.STATE, self.crew.EVENTS, self.crew.DECISIONS = (os.path.join(self.state, n) for n in ("", "events.jsonl", "decisions.jsonl"))
        try:
            self.crew.module("crew_conversa").answer(lido)
        except self.crew.Fail as e:
            return subprocess.CompletedProcess(comando, 0, json.dumps(dict(ok=False, step=e.step, error=e.error)), "")
        finally:
            for nome, valor in fora_da_vps.items():
                setattr(self.crew, nome, valor)
        if self.retorno_chega:
            return subprocess.CompletedProcess(comando, 0, json.dumps(dict(ok=True)), "")
        raise subprocess.TimeoutExpired(comando, 300)

    def responder(self, texto):
        a = types.SimpleNamespace(cmd="answer", id=self.id, answer=texto, fn=None)
        with self.na_vps(), mock.patch.object(self.frota.subprocess, "run", self.entregar_e_perder_o_retorno):
            return self.frota.roteador(a)(a)

    def na_lista(self):
        with self.na_vps():
            decisao = self.crew.decisions()[self.id]
        return decisao["status"], decisao.get("answer")

    def test_o_proximo_pacote_do_pc_fecha_a_decisao_uma_vez(self):
        with self.assertRaises(self.crew.Fail):
            self.responder("postgres")
        self.assertEqual(self.na_lista(), ("open", None))
        self.watch(rounds=2)
        self.assertEqual(self.na_lista(), ("answered", "postgres"))
        self.assertEqual([e["answer"] for e in self.eventos_na_vps("decision_answered")], ["postgres"])

    def test_resposta_cujo_retorno_chega_e_gravada_uma_vez(self):
        self.retorno_chega = True
        self.assertTrue(self.responder("postgres")["ok"])
        self.watch(rounds=2)
        self.assertEqual(self.na_lista(), ("answered", "postgres"))
        self.assertEqual(len(self.eventos_na_vps("decision_answered")), 1)

    def test_responder_de_novo_fecha_a_que_ja_estava_presa(self):
        with self.assertRaises(self.crew.Fail):
            self.responder("postgres")
        self.retorno_chega = True
        self.assertTrue(self.responder("postgres")["ok"])
        self.assertEqual(self.na_lista(), ("answered", "postgres"))
        self.watch()
        self.assertEqual(len(self.eventos_na_vps("decision_answered")), 1)

    def responder_com_o_pacote_no_meio(self, texto):
        perder = self.entregar_e_perder_o_retorno
        def com_o_pacote(comando, **kwargs):
            try:
                return perder(comando, **kwargs)
            finally:
                chegou = dict(kind="decision_answered", id=self.local, answer=texto)
                self.crew.module("crew_resposta").fechar_respondidas("pc", [chegou], [])
        with mock.patch.object(self, "entregar_e_perder_o_retorno", com_o_pacote):
            return self.responder(texto)

    def test_pacote_do_pc_durante_o_envio_fecha_mesmo_sem_retorno(self):
        with self.assertRaises(self.crew.Fail):
            self.responder_com_o_pacote_no_meio("postgres")
        self.assertEqual(self.na_lista(), ("answered", "postgres"))
        self.assertEqual(len(self.eventos_na_vps("decision_answered")), 1)

    def test_pacote_do_pc_durante_o_envio_com_retorno_avisa_uma_vez(self):
        self.retorno_chega = True
        self.assertTrue(self.responder_com_o_pacote_no_meio("postgres")["ok"])
        self.assertEqual(self.na_lista(), ("answered", "postgres"))
        self.assertEqual(len(self.eventos_na_vps("decision_answered")), 1)

    def test_retorno_perdido_duas_vezes_o_pacote_do_pc_fecha(self):
        for _ in range(2):
            with self.assertRaises(self.crew.Fail):
                self.responder("postgres")
        self.watch(rounds=2)
        self.assertEqual(self.na_lista(), ("answered", "postgres"))
        self.assertEqual(len(self.eventos_na_vps("decision_answered")), 1)

    def test_resposta_diferente_nao_apaga_a_que_o_pc_ja_recebeu(self):
        with self.assertRaises(self.crew.Fail):
            self.responder("postgres")
        with self.assertRaises(self.crew.Fail) as erro:
            self.responder("mysql")
        self.assertIn("postgres", erro.exception.error)
        self.assertEqual(self.na_lista(), ("answered", "postgres"))

    def test_sem_a_resposta_no_pc_a_decisao_segue_aberta(self):
        def sem_rede(comando, **_):
            raise subprocess.TimeoutExpired(comando, 300)
        a = types.SimpleNamespace(cmd="answer", id=self.id, answer="postgres", fn=None)
        with self.na_vps(), mock.patch.object(self.frota.subprocess, "run", sem_rede), self.assertRaises(self.crew.Fail):
            self.frota.roteador(a)(a)
        self.watch()
        self.assertEqual(self.na_lista(), ("open", None))


if __name__ == "__main__":
    unittest.main()
