import importlib.util
import asyncio
import contextlib
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

if not importlib.util.find_spec("PIL"):
    raise unittest.SkipTest("sem PIL, o treino não é montado")

from scripts.video.prototipo_kit import marcas
from scripts.video.prototipo_kit import montar as kit
from scripts.video.prototipo_treino3 import erros, escada, ligado, montar, voz
from scripts.video.test_prototipo_kit import cena_do_kit, cena_modelo, tentativa

WEB = montar.AQUI / "web"


def itens(*linhas):
    return escada.em_fila([marcas.linha(texto) for texto in linhas])


def tempos(texto, vaos=None, passo=0.3):
    saida, t = [], 0.1
    for n, palavra in enumerate(texto.split()):
        t += (vaos or {}).get(n, 0.01)
        saida.append({"t": palavra.strip(".,?"), "ini": round(t, 3), "fim": round(t + passo, 3)})
        t += passo
    return saida


class Falante:
    def __init__(self, falhas=0, sem_marcas=False):
        self.falhas, self.sem_marcas, self.pedidos = falhas, sem_marcas, []

    def __call__(self, texto):
        self.pedidos.append(texto)
        return self

    async def stream(self):
        if self.falhas >= len(self.pedidos):
            raise ConnectionError("o serviço fechou a conexão")
        yield {"type": "audio", "data": b"som"}
        if not self.sem_marcas:
            for n, palavra in enumerate(self.pedidos[-1].split()):
                yield {"type": "WordBoundary", "text": palavra.strip(".,"), "offset": n * 4_000_000 + 1_000_000, "duration": 3_000_000}


def onda_de_teste(origem, destino, ritmo=1.0, rodar=None):
    with wave.open(str(destino), "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(voz.TAXA_HZ)
        arquivo.writeframes(b"\0\0" * int(voz.TAXA_HZ * 4 / ritmo))
    return destino


class Escada(unittest.TestCase):
    def test_ligacao_nunca_e_cortada_e_a_pausa_fecha_o_grupo(self):
        fila = itens("So_<w>I'm *back", "_in VS *Code, /", "on my *real r^epo. ↘ //")
        palavras = marcas.palavras(fila)
        grupos = [" ".join(palavras[de:ate]) for de, ate in escada.grupos(fila)]
        self.assertEqual(grupos, ["So I'm", "back in VS Code,", "on my real repo."])

    def test_grupo_tem_tres_palavras_e_a_que_sobra_entra_no_anterior(self):
        self.assertEqual(escada.grupos(itens("one two three four five six seven")), [[0, 3], [3, 7]])
        self.assertEqual(escada.grupos(itens("one two three four / five")), [[0, 4], [4, 5]])

    def test_quebra_de_linha_sem_ligacao_fecha_o_grupo(self):
        self.assertEqual(escada.grupos(itens("one two", "three four five")), [[0, 2], [2, 5]])
        self.assertEqual(escada.grupos(itens("one two", "_three four five")), [[0, 3], [3, 5]])

    def test_grupos_do_bloco_d_cobrem_todas_as_palavras_em_ordem(self):
        base = kit.ler_kit(kit.AQUI / "bloco_d.json")
        tamanhos = set()
        for frase in (f for c in base["cenas"] for p in c["pontos"] for f in p["frases"]):
            fila = itens(*frase["linhas"])
            grupos = escada.grupos(fila)
            self.assertEqual([g[0] for g in grupos], [0, *[g[1] for g in grupos[:-1]]], frase["id"])
            self.assertEqual(grupos[-1][1], len(marcas.palavras(fila)), frase["id"])
            tamanhos.update(ate - de for de, ate in grupos)
        self.assertLessEqual(max(tamanhos), 5)

    def test_fatia_corta_no_meio_das_palavras_coladas_e_da_folga_as_soltas(self):
        marcados = [{"ini": 0.1, "fim": 0.4}, {"ini": 0.42, "fim": 0.7}, {"ini": 1.0, "fim": 1.3}]
        self.assertEqual(escada.fatias(marcados, 1.32), [[0.06, 0.41], [0.41, 0.77], [0.96, 1.32]])

    def test_pausa_do_fim_vem_da_marca_depois_da_ultima_palavra(self):
        self.assertEqual(escada.pausa_do_fim(itens("one / two. ↘ //")), 0.6)
        self.assertEqual(escada.pausa_do_fim(itens("one // two. ↘ /")), 0.3)
        self.assertEqual(escada.pausa_do_fim(itens("one // two")), 0.3)


class Ligado(unittest.TestCase):
    def test_voz_que_diz_outra_palavra_e_recusada(self):
        with self.assertRaisesRegex(ligado.VozDesalinhada, "going"):
            ligado.casar(itens("I'm g^onna *pick"), tempos("I'm going to pick"))

    def test_fronteira_diz_o_tipo_e_o_vao(self):
        bordas = ligado.fronteiras(itens("del^e[t]e_or *deepen, / ~and *go"), tempos("delete or deepen and go", {1: 0.15, 3: 0.4}))
        self.assertEqual([(b["tipo"], b["par"], b["vao_s"]) for b in bordas], [("elo", "delete or", 0.15), ("nada", "or deepen", 0.01), ("pausa", "deepen and", 0.4), ("nada", "and go", 0.01)])
        self.assertEqual([b["par"] for b in ligado.soltos(bordas)], ["delete or"])

    def test_ligacao_dita_colada_nao_e_solta(self):
        self.assertEqual(ligado.soltos(ligado.fronteiras(itens("*back_in"), tempos("back in"))), [])

    def test_t_rapido_no_fim_da_palavra_e_medido_pela_voz_que_nao_para(self):
        fila, marcados = itens("ge[t]_^every *time"), tempos("get every time")
        quadros = [round(n * 0.01, 2) for n in range(120)]
        vozeado = {"tom_t": quadros, "tom_hz": [110.0] * 120}
        parado = {"tom_t": quadros, "tom_hz": [0.0 if 0.36 <= t <= 0.45 else 110.0 for t in quadros]}
        self.assertEqual(ligado.flaps(fila, marcados, vozeado), [{"i": 0, "par": "get every", "sem_voz_s": 0.0, "flap": True}])
        self.assertEqual(ligado.flaps(fila, marcados, parado)[0]["flap"], False)

    def test_resumo_conta_as_ligadas_e_lista_as_soltas(self):
        bordas = ligado.fronteiras(itens("del^e[t]e_or *deepen, / *back_in"), tempos("delete or deepen back in", {1: 0.15, 3: 0.4}))
        resumo = ligado.resumo([{"id": "c9-p1-f1", "fronteiras": bordas}])
        self.assertEqual((resumo["elos"], resumo["ligados"], resumo["pausas"], resumo["pausas_com_silencio"]), (2, 1, 1, 1))
        self.assertEqual(resumo["soltos"], [{"i": 0, "tipo": "elo", "par": "delete or", "vao_s": 0.15, "frase": "c9-p1-f1"}])


class Erros(unittest.TestCase):
    def test_palavra_errada_sem_dica_para_a_montagem(self):
        registro = [tentativa("c9-p1-f2", [("down", "trocada", "on")])]
        with self.assertRaisesRegex(erros.SemDica, "down"):
            erros.erros_da_cena(cena_modelo(), registro, {}, frozenset({"down"}))
        achado = erros.erros_da_cena(cena_modelo(), registro, {"down": {"respell": "DOWN", "tip": "clear d"}}, frozenset({"down"}))
        self.assertEqual(achado, [{"forma": "down", "palavra": "down", "respell": "DOWN", "tip": "clear d", "prova": "practice of Dec 16: heard as “on” in 1 of 1"}])

    def test_so_palavra_dificil_ganha_dica(self):
        registro = [tentativa("c9-p1-f2", [("down", "trocada", "on")])]
        self.assertEqual(erros.erros_da_cena(cena_modelo(), registro, {}, frozenset({"callers"})), [])

    def test_onde_acha_a_palavra_com_pontuacao(self):
        self.assertEqual(erros.onde(["my", "real", "repo."], [{"forma": "down"}, {"forma": "repo"}]), {"2": 1})


class Voz(unittest.TestCase):
    def test_garantir_pede_uma_vez_e_depois_usa_o_guardado(self):
        with tempfile.TemporaryDirectory() as pasta:
            base, falante = Path(pasta) / "c9-p1-f1", Falante()
            primeira = asyncio.run(voz.garantir("So I'm back.", base, falante))
            self.assertEqual(primeira, [{"t": "So", "ini": 0.1, "fim": 0.4}, {"t": "I'm", "ini": 0.5, "fim": 0.8}, {"t": "back", "ini": 0.9, "fim": 1.2}])
            self.assertEqual(asyncio.run(voz.garantir("So I'm back.", base, None)), primeira)
            self.assertEqual(len(falante.pedidos), 1)
            asyncio.run(voz.garantir("So I am back.", base, falante))
            self.assertEqual(len(falante.pedidos), 2)
            asyncio.run(voz.garantir("So I am back.", base, falante, "en-US-ChristopherNeural"))
            self.assertEqual(len(falante.pedidos), 3)
            self.assertEqual(json.loads(base.with_suffix(".json").read_text("utf-8"))["voz"], "en-US-ChristopherNeural")

    def test_sem_rede_e_sem_guardado_diz_qual_frase_falta(self):
        with tempfile.TemporaryDirectory() as pasta, self.assertRaisesRegex(voz.ErroDeVoz, "c9-p1-f1"):
            asyncio.run(voz.garantir("So I'm back.", Path(pasta) / "c9-p1-f1", None))

    def test_servico_que_cai_e_tentado_de_novo_e_o_que_nunca_volta_e_erro(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino, falante = Path(pasta) / "a.mp3", Falante(falhas=2)
            self.assertEqual(len(asyncio.run(voz.sintetizar("So I'm back.", destino, falante, 0))), 3)
            self.assertEqual(len(falante.pedidos), 3)
            with self.assertRaisesRegex(voz.ErroDeVoz, "fechou a conexão"):
                asyncio.run(voz.sintetizar("So I'm back.", destino, Falante(falhas=99), 0))
            with self.assertRaisesRegex(voz.ErroDeVoz, "sem o tempo das palavras"):
                asyncio.run(voz.sintetizar("So I'm back.", destino, Falante(sem_marcas=True), 0))

    def test_onda_roda_leve_e_a_lenta_estica_sem_refazer_a_voz(self):
        comando = voz.comando_de_onda(Path("a.mp3"), Path("a-lenta.wav"), voz.LENTA)
        self.assertEqual(comando[:3], ["nice", "-n", "19"])
        self.assertEqual(comando[comando.index("-threads") + 1], "1")
        self.assertIn("atempo=0.8", comando)
        self.assertNotIn("-filter:a", voz.comando_de_onda(Path("a.mp3"), Path("a.wav"), 1.0))

    def test_ffmpeg_que_falha_vira_erro_com_o_motivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            origem = Path(pasta) / "a.mp3"
            origem.write_bytes(b"x")
            falha = lambda *a, **k: SimpleNamespace(returncode=1, stderr="aviso\nInvalid data found")
            with self.assertRaisesRegex(voz.ErroDeVoz, "Invalid data found"):
                voz.onda(origem, Path(pasta) / "a.wav", rodar=falha)


class Montagem(unittest.TestCase):
    BASE = {"bloco": "D", "classes": [{"n": 2, "nome": "Linking", "como": "arc", "exemplo": "back_in"}], "dicas": {"down": {"respell": "DOWN", "tip": "clear d"}}}
    PROPRIO = {"prototipo": "p", "faixa": "https://faixa/", "curvas": "http://curvas/", "dicas": {"repo": {"respell": "REE-poh", "tip": "long ee"}}}
    REGISTRO = [tentativa("c9-p1-f2", [("down", "trocada", "on")]), tentativa("c9-p1-f1", [("repo.", "fraca", "")])]

    def sons(self, cena, vaos=None):
        saida = {}
        for frase in (f for p in cena["pontos"] for f in p["frases"]):
            saida[frase["id"]] = {"marcas": tempos(marcas.simples(frase["linhas"]), (vaos or {}).get(frase["id"])), "duracao": 4.0}
        return saida

    def test_treino_junta_o_texto_do_kit_a_voz_e_os_erros(self):
        cena = cena_do_kit()
        pronto = montar.treino(montar.Fontes({**self.BASE, "cenas": [cena]}, self.PROPRIO, {"cenas": [cena_modelo()]}, self.REGISTRO, frozenset({"down", "repo"})), self.sons(cena, {"c9-p1-f1": {2: 0.2}}))
        feita = pronto["cenas"][0]
        self.assertEqual((feita["cena"], feita["titulo"], feita["palavras"]), (9, "Run the skill", 14))
        falado = sum(f["fatias"][-1][1] - f["fatias"][0][0] for f in feita["pontos"][0]["frases"])
        self.assertEqual(feita["segundos"], round(falado + 0.9, 1))
        self.assertEqual(feita["cobrir"], kit.cobrir_da_cena(cena))
        self.assertEqual([e["palavra"] for e in feita["erros"]], ["down", "repo"])
        primeira, segunda = feita["pontos"][0]["frases"]
        self.assertEqual((primeira["audio"], primeira["lenta"]), ("voz/c9-p1-f1.wav", "voz/c9-p1-f1-lenta.wav"))
        self.assertEqual(primeira["grupos"], [[0, 4], [4, 8]])
        self.assertEqual((primeira["erros"], segunda["erros"]), ({"7": 1}, {"3": 0}))
        self.assertEqual((primeira["soltos"], primeira["pausa"], segunda["pausa"]), ([1], 0.6, 0.3))
        self.assertEqual(len(primeira["fatias"]), 8)
        self.assertNotIn("peca", json.dumps(segunda["itens"]))
        self.assertEqual((pronto["medida"]["elos"], pronto["medida"]["ligados"]), (1, 0))
        self.assertEqual(pronto["voz"], {"nome": voz.VOZ, "velocidade": "+0%", "lenta": 0.8})

    def test_ponto_que_so_existe_no_kit_usa_o_titulo_e_a_ideia_do_kit(self):
        cena = cena_do_kit()
        novo = {"id": "c9-p2", "titulo": "Give the prompt, out loud", "ideia": "Say it.", "frases": [{"id": "c9-p2-d1", "linhas": ["*Slash c^odebase des^ign. ↘ //"]}]}
        cena["pontos"].append(novo)
        cena["cobrir"].append({"id": "c9-k4", "ponto": "c9-p2", "texto": "Prompt: slash codebase design"})
        pronto = montar.treino(montar.Fontes({**self.BASE, "cenas": [cena]}, self.PROPRIO, {"cenas": [cena_modelo()]}, self.REGISTRO, frozenset({"down", "repo"})), self.sons(cena))
        self.assertEqual([p["titulo"] for p in pronto["cenas"][0]["pontos"]], ["Onde você está", "Give the prompt, out loud"])
        cena["pontos"][1] = {**novo, "titulo": ""}
        with self.assertRaisesRegex(montar.TreinoInvalido, "c9-p2"):
            montar.treino(montar.Fontes({**self.BASE, "cenas": [cena]}, self.PROPRIO, {"cenas": [cena_modelo()]}, self.REGISTRO, frozenset({"down", "repo"})), self.sons(cena))

    def test_voz_que_nao_diz_o_texto_do_kit_para_a_montagem(self):
        cena = cena_do_kit()
        sons = self.sons(cena)
        sons["c9-p1-f2"]["marcas"] = tempos("I am going to go down to Claude.")
        with self.assertRaisesRegex(montar.TreinoInvalido, "c9-p1-f2"):
            montar.treino(montar.Fontes({**self.BASE, "cenas": [cena]}, self.PROPRIO, {"cenas": [cena_modelo()]}, self.REGISTRO, frozenset({"down", "repo"})), sons)

    def pastas(self, raiz):
        historico = raiz / "antigo"
        (historico / "fontes").mkdir(parents=True)
        for nome in kit.FONTES:
            (historico / "fontes" / nome).write_bytes(b"f")
        (historico / "dados.json").write_text(json.dumps({"cenas": [cena_modelo()]}), "utf-8")
        (historico / "tentativas.jsonl").write_text("\n".join(json.dumps(t) for t in self.REGISTRO) + "\n", "utf-8")
        (raiz / "kit.json").write_text(json.dumps({**self.BASE, "dicas": {**self.BASE["dicas"], "repo": {"respell": "REE-poh", "tip": "long ee"}}, "cenas": [cena_do_kit()]}), "utf-8")
        return historico

    def test_montar_escreve_a_pagina_com_as_marcas_e_a_lista_do_kit(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(voz, "onda", onda_de_teste):
            raiz = Path(pasta)
            historico, falante = self.pastas(raiz), Falante()
            (raiz / "saida" / "voz").mkdir(parents=True)
            (raiz / "saida" / "voz" / "c9-p9-f9.wav").write_bytes(b"velho")
            pronto = montar.montar(montar.Montagem(raiz / "saida", raiz / "dados", historico, raiz / "kit.json", falante, medir_t=False))
            self.assertEqual(falante.pedidos, ["Okay, so I'm back on my real repo.", "I'm gonna go down to Claude."])
            nomes = sorted(p.name for p in (raiz / "saida" / "voz").iterdir())
            self.assertEqual(nomes, ["c9-p1-f1-lenta.wav", "c9-p1-f1.wav", "c9-p1-f2-lenta.wav", "c9-p1-f2.wav"])
            for nome in ("marcas.js", "cobrir.js", "base.css"):
                self.assertEqual((raiz / "saida" / nome).read_bytes(), (kit.AQUI / "web" / nome).read_bytes(), nome)
            texto = (raiz / "saida" / "dados.js").read_text("utf-8")
            self.assertEqual(json.loads(texto[len("window.TREINO = ") : -2]), pronto)
            self.assertEqual(pronto["cenas"][0]["pontos"][0]["frases"][0]["duracao"], 4.0)
            self.assertEqual(json.loads((raiz / "saida" / "medida.json").read_text("utf-8")), pronto["medida"])
            montar.montar(montar.Montagem(raiz / "saida", raiz / "dados", historico, raiz / "kit.json", None, medir_t=False))
            self.assertTrue((raiz / "dados" / "voz" / voz.VOZ / "c9-p1-f1.mp3").is_file())
            with self.assertRaisesRegex(voz.ErroDeVoz, "en-US-ChristopherNeural de c9-p1-f1"):
                montar.montar(montar.Montagem(raiz / "saida", raiz / "dados", historico, raiz / "kit.json", None, medir_t=False, nome="en-US-ChristopherNeural"))
            outra = montar.montar(montar.Montagem(raiz / "outra", raiz / "dados", historico, raiz / "kit.json", falante, medir_t=False, nome="en-US-ChristopherNeural"))
            self.assertEqual(outra["voz"]["nome"], "en-US-ChristopherNeural")

    def test_montagem_que_falha_sai_com_1_e_diz_o_motivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            falhas = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(falhas):
                codigo = montar.main(["--saida", pasta, "--pasta", pasta, "--historico", str(Path(pasta) / "nada"), "--sem-rede"])
        self.assertEqual(codigo, 1)
        self.assertIn("treino não montado:", falhas.getvalue())


class Pagina(unittest.TestCase):
    def test_as_marcas_e_a_lista_sao_as_do_kit_e_nao_uma_copia(self):
        self.assertEqual(sorted(p.name for p in WEB.iterdir()), ["gravar.js", "index.html", "legenda.js", "som.js", "treino.css", "treino.js"])
        pagina = (WEB / "index.html").read_text("utf-8")
        for nome in ("marcas.js", "cobrir.js", "base.css", "dados.js"):
            self.assertIn(nome, pagina)
        codigo = (WEB / "treino.js").read_text("utf-8")
        self.assertIn("M.linha(f.itens)", codigo)
        self.assertIn("Cobrir.ver(document, c.cobrir)", codigo)
        self.assertIn("Cobrir.marcar(document, c.cobrir)", codigo)

    def test_a_escada_tem_os_cinco_degraus_e_as_duas_velocidades(self):
        codigo = (WEB / "treino.js").read_text("utf-8")
        for nome in ("Word groups", "Sentence", "Paragraph", "Whole scene", "Say it freely"):
            self.assertIn(f'nome: "{nome}"', codigo)
        pagina = (WEB / "index.html").read_text("utf-8")
        for pedaco in ('data-vel="0.8"', 'data-vel="1"', 'data-laco="nao"', 'data-laco="junto"', 'data-laco="eco"', 'id="prosodia"', '<html lang="en">'):
            self.assertIn(pedaco, pagina)

    def test_marcas_de_prosodia_so_aparecem_com_o_botao(self):
        estilo = (WEB / "treino.css").read_text("utf-8")
        self.assertIn(".texto .ton::after, .texto .trava::after, .texto .seta, .texto .pausa { display: none; }", estilo)
        self.assertIn(".prosodia .texto .seta", estilo)

    def test_a_pagina_nao_tem_texto_em_portugues(self):
        visivel = (WEB / "index.html").read_text("utf-8") + " ".join(
            trecho for nome in ("treino.js", "gravar.js") for trecho in (WEB / nome).read_text("utf-8").split('"')[1::2] if " " in trecho
        )
        for palavra in (" você ", " não ", " cena ", " frase ", " palavra ", " ouvir ", " tocar ", " grave "):
            self.assertNotIn(palavra, visivel.lower(), palavra)


class BlocoD(unittest.TestCase):
    def test_toda_palavra_errada_do_bloco_tem_dica_escrita(self):
        base = kit.ler_kit(kit.AQUI / "bloco_d.json")
        proprio = json.loads((montar.AQUI / "treino.json").read_text("utf-8"))
        for chave, dica in {**base.get("dicas", {}), **proprio["dicas"]}.items():
            self.assertTrue(dica["respell"] and dica["tip"], chave)
        self.assertEqual([c["cena"] for c in base["cenas"]], [9, 10, 11, 12])

    def test_toda_palavra_da_lista_de_dificeis_tem_dica(self):
        proprio = json.loads((montar.AQUI / "treino.json").read_text("utf-8"))
        for palavra in ("callers", "seam"):
            self.assertTrue(proprio["dicas"][palavra]["respell"], palavra)


if __name__ == "__main__":
    unittest.main()
