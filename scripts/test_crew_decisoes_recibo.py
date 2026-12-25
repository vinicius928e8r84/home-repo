import http.client
import json
import os
import threading
import types
import unittest
from unittest import mock

from scripts.test_crew_decisoes import CASA, DecisoesCase, ha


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
        ident = self.perguntar(tipo="gasto", efeito="Gasta US$ 5.", opcoes=[dict(nome="Sim", aprova=True), dict(nome="Não", nada=True)])
        self.responder(ident, opcao="Não")
        self.recusa("falta confirmar", ident, versao=self.crew.decisions()[ident]["answered_at"], opcao="Sim", trocar=True)


class Notas(DecisoesCase):
    def setUp(self):
        super().setUp()
        self.notas = self.crew.module("crew_notas")

    def anotar(self, ident, evento="a" * 32, **campos):
        return self.notas.anotar(dict(dict(id=ident, evento=evento, texto="mais claro", elemento="opção", opcao="Sim", trecho="", x=0.5, y=2), **campos))

    def quieto(self):
        for evento, n in self.notas.ler().items():
            if n["entrega"] == "pendente":
                self.notas.gravar(dict(evento=evento, mexida_at=ha(21)))
        self.d.rodada()

    def do_dono(self, ident):
        return [n["texto"] for n in self.d.lista()["faltam"][0]["notas"]]

    def test_grava_onde_foi_e_nao_responde(self):
        ident = self.perguntar()
        self.anotar(ident)
        self.anotar(ident)
        self.assertEqual(self.crew.decisions()[ident]["status"], "open")
        [nota] = self.d.lista()["faltam"][0]["notas"]
        self.assertEqual((nota["texto"], nota["opcao"], nota["x"], nota["y"]), ("mais claro", "Sim", 0.5, 1))
        self.d.rodada()
        self.assertEqual(self.levados, [])
        self.quieto()
        self.anotar(ident)
        self.quieto()
        self.assertEqual(len(self.levados), 1)
        self.assertIn("não é resposta nem aprovação", self.levados[0][1])
        self.assertEqual(sum("mais claro" in a for a in self.told_chief()), 1)

    def test_varias_notas_seguidas_viram_um_aviso_so(self):
        ident = self.perguntar()
        for i, texto in enumerate(("fundo claro", "letra maior", "tira a seta")):
            self.anotar(ident, evento=str(i) * 32, texto=texto)
        self.quieto()
        self.assertEqual((len(self.levados), len(self.told_chief())), (1, 1))
        self.assertIn("3 notas", self.levados[0][1])
        self.assertIn("3. em opção, opção Sim: tira a seta", self.levados[0][1])

    def test_mudar_a_nota_vale_a_ultima_e_quem_leu_fica_sabendo(self):
        ident = self.perguntar()
        self.anotar(ident)
        self.anotar(ident, texto="mais escuro")
        self.assertEqual(self.do_dono(ident), ["mais escuro"])
        self.quieto()
        self.assertNotIn("MUDOU", self.levados[0][1])
        self.notas.gravar(dict(evento="a" * 32, chief_leu_at=ha(1)))
        volta = self.anotar(ident, texto="azul")
        self.assertEqual([p["nome"] for p in volta["nota"]["passos"]], ["Salva"])
        self.quieto()
        self.assertIn("MUDOU a nota «mais escuro» para: azul", self.levados[1][1])

    def test_mudar_durante_a_entrega_nao_se_perde(self):
        ident = self.perguntar()
        self.anotar(ident)
        self.crew.module("crew_conversa").entregar = lambda d, texto: (self.levados.append(texto), len(self.levados) == 1 and self.anotar(ident, texto="azul"))[0]
        self.quieto()
        self.quieto()
        self.assertIn("para: azul", self.levados[1])

    def test_o_recibo_do_lote_vale_para_todas_as_notas(self):
        ident = self.perguntar()
        self.anotar(ident)
        self.anotar(ident, evento="b" * 32, texto="outra")
        self.quieto()
        [(lote, eventos)] = self.notas.esperando().items()
        self.assertIn(self.crew.module("crew_recibo").marca(lote), self.told_chief()[-1])
        self.crew.module("crew_recibo").ler = lambda esperados: dict.fromkeys(esperados, ha(1))
        self.d.rodada()
        self.assertEqual((len(eventos), self.notas.esperando()), (2, {}))
        self.assertTrue(all(n["passos"][-1]["nome"] == "Chief leu" for n in self.d.lista()["faltam"][0]["notas"]))

    def test_apagada_some_e_o_chief_sabe_so_se_ja_tinha_ido(self):
        ident = self.perguntar()
        self.anotar(ident)
        self.notas.apagar(dict(evento="a" * 32))
        self.quieto()
        self.assertEqual(self.told_chief(), [])
        self.anotar(ident, evento="b" * 32)
        self.quieto()
        for _ in range(2):
            self.notas.apagar(dict(evento="b" * 32))
            self.quieto()
        self.assertEqual(self.do_dono(ident), [])
        self.assertEqual(sum("APAGOU" in a for a in self.told_chief()), 1)
        with self.assertRaisesRegex(self.crew.Fail, "apagada"):
            self.anotar(ident, evento="b" * 32, texto="volta")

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

    def test_meio_emoji_e_defeito_no_servidor_tem_resposta(self):
        ident = self.perguntar()
        nota = dict(id=ident, evento="a" * 32, texto="oi", trecho="corte \ud83d")
        self.assertEqual(self.chamar("/api/anotar", nota)[0], 200)
        with mock.patch.object(self.crew.module("crew_notas"), "guardar", side_effect=RuntimeError("defeito")), mock.patch("sys.stderr"):
            self.assertEqual(self.chamar("/api/anotar", dict(nota, evento="b" * 32))[0], 500)

    def test_sem_conferir_quem_envia_nada_que_aprova_vale(self):
        gasto = self.perguntar(tipo="gasto", efeito="Gasta US$ 5.", opcoes=[dict(nome="Sim", aprova=True), dict(nome="Não", nada=True)])
        solta = self.ask("Pago?", para="dono")["id"]
        for ident, opcao in ((gasto, "Sim"), (solta, "Fazer o recomendado")):
            pedido = dict(id=ident, versao=self.crew.decisions()[ident]["at"], opcao=opcao, confirmado=True)
            self.assertEqual(self.chamar("/api/responder", pedido)[0], 409)
            self.assertEqual(self.crew.decisions()[ident]["status"], "open")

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
