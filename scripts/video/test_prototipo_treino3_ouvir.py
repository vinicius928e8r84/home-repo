import importlib.util
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

if not importlib.util.find_spec("PIL"):
    raise unittest.SkipTest("sem PIL, o treino não é montado")

from scripts.video import audio, transcricao
from scripts.video.prototipo_treino3 import montar, ouvir, servidor

WEB = montar.AQUI / "web"
FRASES = {"c9-p1-f1": ["Okay,", "back", "in", "VS", "Code."], "c9-p1-f2": ["Run", "the", "codebase", "design", "skill."]}
CENA = "c9-p1-f1:0-5,c9-p1-f2:0-5"


def ditas(texto, incertas=()):
    return [{"palavra": p, "certeza": 0.3 if p in incertas else 0.9, "inicio": n, "fim": n + 0.5} for n, p in enumerate(texto.split())]


def estados(resultado):
    return [p["estado"] for p in resultado["palavras"]]


class Esperadas(unittest.TestCase):
    def test_a_cena_inteira_vem_na_ordem_com_a_frase_e_o_lugar_de_cada_palavra(self):
        pedidas = ouvir.esperadas(FRASES, CENA)
        self.assertEqual([p["t"] for p in pedidas], FRASES["c9-p1-f1"] + FRASES["c9-p1-f2"])
        self.assertEqual(pedidas[5], {"frase": "c9-p1-f2", "i": 0, "t": "Run"})

    def test_um_grupo_de_palavras_pede_so_o_trecho(self):
        self.assertEqual([p["t"] for p in ouvir.esperadas(FRASES, "c9-p1-f2:2-5")], ["codebase", "design", "skill."])

    def test_trecho_que_nao_existe_e_recusado(self):
        for partes in ("", "c9-p9-f1:0-2", "c9-p1-f1:3-9", "c9-p1-f1:2-2", "c9-p1-f1"):
            with self.assertRaises(ouvir.PedidoInvalido, msg=partes):
                ouvir.esperadas(FRASES, partes)

    def test_as_frases_saem_dos_dados_da_pagina(self):
        dados = {"cenas": [{"pontos": [{"frases": [{"id": "f1", "itens": [{"t": "Run"}, {"pausa": "curta"}, {"t": "it."}]}]}]}]}
        self.assertEqual(ouvir.frases_por_id(dados), {"f1": ["Run", "it."]})


class Comparar(unittest.TestCase):
    def setUp(self):
        self.pedidas = ouvir.esperadas(FRASES, CENA)

    def test_take_limpo_marca_tudo_como_claro(self):
        resultado = ouvir.comparar(self.pedidas, ditas("Okay, back in VS Code. Run the codebase design skill."))
        self.assertEqual(resultado["conta"], {"total": 10, "clara": 10, "fraca": 0, "trocada": 0, "faltou": 0})

    def test_palavra_pulada_falta_e_o_resto_segue_alinhado(self):
        resultado = ouvir.comparar(self.pedidas, ditas("Okay back in Code run the codebase skill"))
        self.assertEqual([p["t"] for p in resultado["palavras"] if p["estado"] == "faltou"], ["VS", "design"])
        self.assertEqual(resultado["conta"]["clara"], 8)

    def test_frase_inteira_pulada_falta_inteira(self):
        resultado = ouvir.comparar(self.pedidas, ditas("Okay back in VS Code"))
        self.assertEqual(estados(resultado), ["clara"] * 5 + ["faltou"] * 5)

    def test_palavra_ouvida_como_outra_guarda_o_que_foi_ouvido(self):
        resultado = ouvir.comparar(self.pedidas, ditas("Okay, back in VS Code. Run the codebase design skull."))
        self.assertEqual(resultado["palavras"][-1], {"frase": "c9-p1-f2", "i": 4, "t": "skill.", "estado": "trocada", "dito": "skull"})

    def test_palavra_com_pouca_certeza_sai_fraca(self):
        resultado = ouvir.comparar(self.pedidas, ditas("Okay back in VS Code run the codebase design skill", incertas=("design",)))
        self.assertEqual([p["t"] for p in resultado["palavras"] if p["estado"] == "fraca"], ["design"])

    def test_grafia_partida_e_numero_em_algarismo_nao_viram_erro(self):
        pedidas = [{"frase": "f", "i": n, "t": t} for n, t in enumerate(["Okay,", "step", "two", "codebase"])]
        resultado = ouvir.comparar(pedidas, ditas("OK step 2 code base"))
        self.assertEqual(estados(resultado), ["clara"] * 4)

    def test_forma_falada_e_forma_escrita_valem_as_duas(self):
        pares = (("wanna", "want to"), ("gonna", "going to"), ("gotta", "got to"), ("lemme", "let me"), ("kinda", "kind of"), ("sorta", "sort of"), ("gimme", "give me"), ("dunno", "don't know"), ("outta", "out of"), ("lotta", "lot of"), ("'cause", "because"))
        for falada, escrita in pares:
            for no_texto, dita in ((falada, escrita), (escrita, falada), (falada, falada)):
                pedidas = [{"frase": "f", "i": n, "t": t} for n, t in enumerate(f"And I {no_texto} improve".split())]
                resultado = ouvir.comparar(pedidas, ditas(f"And I {dita} improve"))
                self.assertEqual(set(estados(resultado)), {"clara"}, (no_texto, dita))
                self.assertEqual(resultado["a_mais"], [], (no_texto, dita))

    def test_forma_falada_dita_pela_metade_guarda_o_que_foi_ouvido(self):
        pedidas = [{"frase": "f", "i": n, "t": t} for n, t in enumerate("And I wanna improve".split())]
        resultado = ouvir.comparar(pedidas, ditas("And I want improve"))
        self.assertEqual(resultado["palavras"][2], {"frase": "f", "i": 2, "t": "wanna", "estado": "trocada", "dito": "want"})
        self.assertEqual(ouvir.comparar(pedidas, ditas("And I improve"))["palavras"][2]["estado"], "faltou")

    def test_palavra_a_mais_nao_derruba_as_vizinhas(self):
        resultado = ouvir.comparar(self.pedidas, ditas("Okay um back in VS Code run the codebase design skill"))
        self.assertEqual((resultado["a_mais"], resultado["conta"]["clara"]), (["um"], 10))

    def test_trecho_dito_com_outras_palavras_falta_e_o_dito_vai_para_as_extras(self):
        resultado = ouvir.comparar(self.pedidas, ditas("Okay we are here again now please run the codebase design skill"))
        self.assertEqual(estados(resultado)[:5], ["clara"] + ["faltou"] * 4)
        self.assertEqual(resultado["a_mais"], ["we", "are", "here", "again", "now", "please"])


class Fila(unittest.TestCase):
    def pedido(self, pasta):
        return {"id": "t1", "quando": "2026-12-17T18:00:00+0100", "gravacao": pasta / "t1.webm", "passo": "cena", "partes": CENA, "esperadas": ouvir.esperadas(FRASES, CENA)}

    def test_take_ouvido_fica_pronto_e_vai_para_o_registro(self):
        with tempfile.TemporaryDirectory() as nome:
            pasta = Path(nome)
            fila = ouvir.Fila(pasta / "tentativas.jsonl", carregar=lambda threads: "motor", ouvir_uma=lambda motor, pedido: ouvir.comparar(pedido["esperadas"], ditas("Okay back")))
            fila.aquecer()
            fila.pedir(self.pedido(pasta))
            self.assertEqual(fila.estado("t1")["estado"], "na fila")
            fila.atender(fila.pedidos.get())
            estado = fila.estado("t1")
            linha = json.loads((pasta / "tentativas.jsonl").read_text("utf-8"))
        self.assertEqual((estado["estado"], estado["resultado"]["conta"]["faltou"]), ("pronto", 8))
        self.assertEqual((linha["id"], linha["passo"], linha["partes"], linha["arquivo"]), ("t1", "cena", CENA, "t1.webm"))
        self.assertIn("costuma_s", estado)
        self.assertIsNone(fila.estado("outro"))

    def test_mutante_whisper_carregado_antes_da_primeira_tomada_reprova(self):
        carregados = []
        with tempfile.TemporaryDirectory() as nome:
            pasta = Path(nome)
            fila = ouvir.Fila(pasta / "t.jsonl", carregar=lambda threads: carregados.append(threads) or "motor", ouvir_uma=lambda motor, pedido: ouvir.comparar(pedido["esperadas"], ditas("Okay back")))
            self.assertEqual((carregados, fila.motor), ([], None))
            fila.atender(self.pedido(pasta))
            fila.atender(self.pedido(pasta))
            self.assertEqual(len(carregados), 1)
            fila.soltar()
            self.assertIsNone(fila.motor)
            fila.atender(self.pedido(pasta))
            self.assertEqual(len(carregados), 2)

    def test_modelo_que_nao_carrega_e_gravacao_ruim_viram_erro_dito(self):
        def sem_modelo(threads):
            raise transcricao.ErroDeTranscricao("o modelo não está no cache local")

        def sem_audio(motor, pedido):
            raise audio.ErroDeAudio("não consegui extrair a faixa de áudio")

        with tempfile.TemporaryDirectory() as nome:
            pasta = Path(nome)
            for fila in (ouvir.Fila(pasta / "t.jsonl", carregar=sem_modelo), ouvir.Fila(pasta / "t.jsonl", carregar=lambda threads: "motor", ouvir_uma=sem_audio)):
                fila.aquecer()
                fila.atender(self.pedido(pasta))
                self.assertEqual(fila.estado("t1")["estado"], "erro")
                self.assertTrue(fila.estado("t1")["erro"])
            self.assertFalse((pasta / "t.jsonl").exists())

    def test_ouvir_extrai_a_voz_leve_e_compara_com_o_pedido(self):
        with tempfile.TemporaryDirectory() as nome, mock.patch.object(audio, "extrair", side_effect=lambda origem, destino, faixa: destino) as extrair, mock.patch.object(transcricao, "transcrever", return_value=ditas("Okay back in VS Code")) as transcrever:
            resultado = ouvir.ouvir("motor", self.pedido(Path(nome)))
        self.assertEqual((extrair.call_args.args[0], extrair.call_args.args[2]), (str(Path(nome) / "t1.webm"), 0))
        self.assertEqual(transcrever.call_args.args[0], "motor")
        self.assertEqual((resultado["conta"]["clara"], resultado["conta"]["faltou"]), (5, 5))


class FilaFalsa:
    def __init__(self):
        self.pedidos = []

    def pedir(self, pedido):
        self.pedidos.append(pedido)

    def estado(self, identidade):
        return {"estado": "pronto", "resultado": {"id": identidade}} if any(p["id"] == identidade for p in self.pedidos) else None


class Servidor(unittest.TestCase):
    def setUp(self):
        self.temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporaria.cleanup)
        raiz = Path(self.temporaria.name)
        self.saida, self.pasta = raiz / "saida", raiz / "dados"
        (self.saida / "voz").mkdir(parents=True)
        (self.saida / "index.html").write_text("<html lang=\"en\"></html>", "utf-8")
        (self.saida / "voz" / "a.wav").write_bytes(b"RIFF")
        frases = [{"id": i, "itens": [{"t": t} for t in palavras]} for i, palavras in FRASES.items()]
        (self.saida / "dados.js").write_text("window.TREINO = " + json.dumps({"cenas": [{"pontos": [{"frases": frases}]}]}) + ";\n", "utf-8")
        self.fila = FilaFalsa()
        self.servidor = servidor.criar(0, self.saida, self.pasta, self.fila)
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.servidor.server_address[1]}"

    def pedir(self, rota, corpo=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(self.base + rota, data=corpo, method="POST" if corpo is not None else "GET"), timeout=5) as resposta:
                return resposta.status, resposta.headers, resposta.read()
        except urllib.error.HTTPError as erro:
            return erro.code, erro.headers, erro.read()

    def test_a_pagina_sai_sem_cache_e_a_voz_com(self):
        codigo, cabecalhos, corpo = self.pedir("/")
        self.assertEqual((codigo, cabecalhos["Cache-Control"], corpo), (200, "no-store", b"<html lang=\"en\"></html>"))
        codigo, cabecalhos, _ = self.pedir("/voz/a.wav")
        self.assertEqual((codigo, cabecalhos["Cache-Control"]), (200, None))

    def test_take_da_cena_inteira_e_guardado_e_vai_para_a_fila(self):
        codigo, _, corpo = self.pedir("/api/tentativa?passo=cena&partes=" + CENA, b"x" * 3000)
        identidade = json.loads(corpo)["id"]
        self.assertEqual(codigo, 202)
        pedido = self.fila.pedidos[0]
        self.assertEqual((pedido["id"], pedido["passo"], pedido["partes"], len(pedido["esperadas"])), (identidade, "cena", CENA, 10))
        self.assertEqual(pedido["gravacao"].read_bytes(), b"x" * 3000)
        self.assertEqual(pedido["gravacao"].parent, self.pasta / "gravacoes")
        self.assertIn("-c9-p1-f1-cena", identidade)
        codigo, _, corpo = self.pedir("/api/tentativa?id=" + identidade)
        self.assertEqual((codigo, json.loads(corpo)["estado"]), (200, "pronto"))

    def test_dois_takes_no_mesmo_segundo_nao_se_pisam(self):
        ids = {json.loads(self.pedir("/api/tentativa?passo=frase&partes=c9-p1-f1:0-5", b"x" * 3000)[2])["id"] for _ in range(3)}
        self.assertEqual(len(ids), 3)

    def test_pedido_ruim_e_recusado_sem_guardar_nada(self):
        casos = (
            ("/api/tentativa?passo=cena&partes=c9-p7-f1:0-2", b"x" * 3000, 400),
            ("/api/tentativa?passo=livre&partes=" + CENA, b"x" * 3000, 400),
            ("/api/tentativa?passo=cena&partes=" + CENA, b"x" * 10, 400),
            ("/api/outra", b"x" * 3000, 404),
            ("/api/tentativa?id=nada", None, 404),
        )
        for rota, corpo, esperado in casos:
            codigo, _, resposta = self.pedir(rota, corpo)
            self.assertEqual(codigo, esperado, rota)
            self.assertTrue(json.loads(resposta)["erro"], rota)
        self.assertEqual(self.fila.pedidos, [])
        self.assertFalse((self.pasta / "gravacoes").exists())


class Pagina(unittest.TestCase):
    def test_a_pagina_grava_qualquer_degrau_com_som_e_pinta_o_que_faltou(self):
        pagina = (WEB / "index.html").read_text("utf-8")
        for pedaco in ('id="gravar"', 'id="take"', '<script src="gravar.js">'):
            self.assertIn(pedaco, pagina)
        codigo = (WEB / "treino.js").read_text("utf-8")
        self.assertIn('t.f.id + ":" + t.de + "-" + t.ate', codigo)
        self.assertIn('G.pintar(palavras, $("take"), chave())', codigo)
        gravar = (WEB / "gravar.js").read_text("utf-8")
        estilo = (WEB / "treino.css").read_text("utf-8")
        for estado in ("faltou", "trocada", "fraca"):
            self.assertIn(f".texto .p.ouvi-{estado}", estilo)
        self.assertIn('"ouvi-" + p.estado', gravar)
        self.assertIn(servidor.ROTA, gravar)


if __name__ == "__main__":
    unittest.main()
