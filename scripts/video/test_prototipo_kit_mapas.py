import contextlib
import importlib.util
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

if not importlib.util.find_spec("PIL"):
    raise unittest.SkipTest("sem PIL, o kit não é montado")

from PIL import Image

from scripts.video.prototipo_kit import montar
from scripts.video.test_prototipo_kit import cena_do_kit, cena_modelo, tentativa

DO_KIT = "https://mapa.do-kit.invalid/tldraw/"
DO_AMBIENTE = "http://203.0.113.7:8091/mapas-todas/tldraw/"
COMPLETO = "?tudo=1&foco=1"
PECAS = {9: "Uma", 10: "Outra"}


def setUpModule():
    unittest.enterModuleContext(mock.patch.object(montar.pessoal, "dado", return_value="vps.tail000000.ts.net"))


def da_cena(modelo, numero):
    texto = json.dumps(modelo).replace("c9-", f"c{numero}-")
    return {**json.loads(texto), "cena": numero}


def camadas(pasta, numero):
    passos = []
    for n, borda in enumerate(((10, 10, 50, 20), (64, 36, 128, 72))):
        arquivo = f"img/c{numero}-{n}.png"
        camada = Image.new("RGBA", (256, 144), (0, 0, 0, 0))
        camada.paste((255, 255, 255, 255), borda)
        camada.save(pasta / arquivo)
        passos.append({"arquivo": arquivo, "nome": "Título" if n == 0 else PECAS[numero], "deixa": "to Claude."})
    return passos


def preparar(raiz):
    treino, mapa = raiz / "treino", raiz / "mapa"
    (treino / "voz").mkdir(parents=True)
    (treino / "fontes").mkdir()
    (mapa / "img").mkdir(parents=True)
    for nome in montar.FONTES:
        (treino / "fontes" / nome).write_bytes(b"f")
    cenas = [da_cena(cena_modelo(), n) for n in PECAS]
    for n in PECAS:
        for ident in (f"c{n}-p1-f1", f"c{n}-p1-f2"):
            (treino / "voz" / f"{ident}.mp3").write_bytes(b"som")
        passos = camadas(mapa, n)
        (mapa / f"p2-c{n}.html").write_text("<script>\nconst CENA = " + json.dumps({"chave": f"p2-c{n}", "passos": passos}) + ";\n</script>", "utf-8")
    (treino / "dados.json").write_text(json.dumps({"voz": "v", "cenas": cenas}), "utf-8")
    (treino / "tentativas.jsonl").write_text(json.dumps(tentativa("c9-p1-f2", [("down", "trocada", "on")])) + "\n", "utf-8")
    base = {"bloco": "D", "treino": "https://treino/", "mapas": DO_KIT, "ritmo_ppm": 160, "focos": [], "classes": [], "cenas": [da_cena(cena_do_kit(figura="mapa"), n) for n in PECAS]}
    (raiz / "kit.json").write_text(json.dumps(base), "utf-8")
    return ["--saida", str(raiz / "saida"), "--treino", str(treino), "--mapa", str(mapa), "--kit", str(raiz / "kit.json"), "--quadros", str(raiz / "sem-quadros")]


def tamanho(caminho):
    with Image.open(caminho) as imagem:
        return imagem.size


def montado(ambiente):
    with tempfile.TemporaryDirectory() as pasta:
        raiz = Path(pasta)
        args = preparar(raiz)
        with mock.patch.dict(os.environ):
            os.environ.pop("KIT_MAPAS", None)
            if ambiente is not None:
                os.environ["KIT_MAPAS"] = ambiente
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                codigo = montar.main(args)
        texto = (raiz / "saida" / "dados.js").read_text("utf-8")
        tamanhos = {n: tamanho(raiz / "saida" / "mapa" / f"cena-{n}.png") for n in PECAS}
    return codigo, json.loads(texto[len("window.KIT = ") : -2]), tamanhos


class MapasDoKit(unittest.TestCase):
    def test_o_link_do_mapa_e_o_da_variavel_e_nao_o_do_arquivo(self):
        codigo, dados, _ = montado(DO_AMBIENTE)
        self.assertEqual(codigo, 0)
        self.assertEqual(dados["mapas"], DO_AMBIENTE + COMPLETO)
        self.assertNotIn("192.0.2.10", json.dumps(dados))

    def test_sem_a_variavel_ou_com_ela_vazia_vale_o_link_do_arquivo(self):
        for ambiente in (None, ""):
            with self.subTest(ambiente=ambiente):
                self.assertEqual(montado(ambiente)[1]["mapas"], DO_KIT + COMPLETO)

    def test_o_link_do_mapa_abre_o_mapa_completo_venha_de_onde_vier(self):
        for ambiente in (DO_AMBIENTE, DO_AMBIENTE + "?tudo=0", DO_AMBIENTE + "?foco=1&tudo=1", DO_AMBIENTE + "?x=2"):
            with self.subTest(ambiente=ambiente):
                consulta = parse_qs(urlsplit(montado(ambiente)[1]["mapas"]).query)
                self.assertEqual((consulta["tudo"], consulta["foco"]), (["1"], ["1"]))
        self.assertEqual(montado(DO_AMBIENTE + "?x=2")[1]["mapas"], DO_AMBIENTE + "?x=2&tudo=1&foco=1")
        self.assertEqual(montado(DO_AMBIENTE + COMPLETO)[1]["mapas"], DO_AMBIENTE + COMPLETO)

    def test_cada_cena_leva_a_pagina_a_imagem_e_as_pecas_do_proprio_mapa(self):
        _, dados, tamanhos = montado(DO_AMBIENTE)
        achado = {c["cena"]: c["mapa"] for c in dados["cenas"]}
        self.assertEqual(sorted(achado), [9, 10])
        for n, mapa in achado.items():
            self.assertEqual((mapa["pagina"], mapa["imagem"], [p["nome"] for p in mapa["pecas"]]), (f"p2-c{n}.html", f"mapa/cena-{n}.png", [PECAS[n]]))
            self.assertEqual(tamanhos[n], montar.TELA)

    def test_a_direcao_de_gravacao_nao_manda_apertar_seta_no_mapa(self):
        base = montar.ler_kit(montar.AQUI / "bloco_d.json")
        self.assertEqual([t for t, _ in base["mapa_teclas"]][0], "Alt+→")
        for n in (11, 12):
            texto = (montar.AQUI / f"cena_{n}.json").read_text("utf-8")
            self.assertIsNone(re.search(r"←|→ on|comes? in|Take the pieces|step 0|\"avanca\"", texto), n)
        tela = (montar.AQUI / "web" / "kit.js").read_text("utf-8")
        self.assertNotIn("one per", tela)
        self.assertNotIn("comes in on", tela)
        self.assertNotIn("item.peca", (montar.AQUI / "web" / "marcas.js").read_text("utf-8"))

    def test_o_kit_de_verdade_aponta_para_o_mapa_e_so_as_cenas_do_mapa_o_usam(self):
        base = montar.ler_kit(montar.AQUI / "bloco_d.json")
        self.assertRegex(base["mapas"], r"^https?://[^/\s]+/mapas-todas/tldraw/\?tudo=1&foco=1$")
        self.assertEqual([c["cena"] for c in base["cenas"] if c["figura"] == "mapa"], [11, 12])


if __name__ == "__main__":
    unittest.main()
