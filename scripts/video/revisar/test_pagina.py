import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video import cli
from scripts.video.revisar import gerar, isolado, uso

PAGINA = gerar.PAGINA
SONDA = {"fps": 30.0, "largura": 1920, "altura": 1080, "duracao": 413.7, "quadros": 12411}
PALAVRAS = '[{"w": "hello", "s": 1, "e": 1.5}, {"w": "</script>", "s": 2, "e": 2.5}]'
NOTAS = "## Fixes\n\n1. 0:18 subtitle too wide.\n\n## Taste\n\n2. The purple flags.\n"


def preparar(pasta):
    video = Path(pasta) / "parte-1-v5.mp4"
    antes = Path(pasta) / "parte-1-v4.mp4"
    video.write_bytes(b"novo")
    antes.write_bytes(b"velho")
    (Path(pasta) / "ouvido.json").write_text(PALAVRAS, encoding="utf-8")
    (Path(pasta) / "notas.md").write_text(NOTAS, encoding="utf-8")
    for nome, corte in (("parte-1-v4", "00:10.00 – 07:03.70"), ("parte-1-v5", "00:20.00 – 07:13.70")):
        (Path(pasta) / f"{nome}-lista-de-cortes.md").write_text(f"| 1 | 1 | `/o/a.mp4` | {corte} | 00:00.00 | mapa | 100% | `.` | oi |\n", encoding="utf-8")
    return video, antes


def rodar(argv):
    saida, erro = io.StringIO(), io.StringIO()
    with mock.patch("scripts.video.revisar.entrada.sondar", return_value=dict(SONDA)), contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
        codigo = uso.main(argv)
    return codigo, saida.getvalue(), erro.getvalue()


def dados_da(html):
    return json.loads(re.search(r'<script type="application/json" id="dados">(.*?)</script>', html, re.S).group(1))


class Gerar(unittest.TestCase):
    def setUp(self):
        self.isolamento = isolado.Isolamento().iniciar()
        self.addCleanup(self.conferir_o_isolamento)

    def conferir_o_isolamento(self):
        self.assertEqual(self.isolamento.encerrar(), [])

    def test_escreve_a_pagina_com_o_video_ao_lado_e_as_notas_no_lugar(self):
        with tempfile.TemporaryDirectory() as pasta:
            video, antes = preparar(pasta)
            saida = Path(pasta) / "pagina"
            codigo, texto, _ = rodar([str(video), "--antes", str(antes), "--notas", str(Path(pasta) / "notas.md"), "--palavras", str(Path(pasta) / "ouvido.json"), "--pasta", str(saida), "--sem-abrir"])
            self.assertEqual(codigo, 0)
            html = (saida / "index.html").read_text(encoding="utf-8")
            self.assertEqual((saida / "video.mp4").read_bytes(), b"novo")
            self.assertEqual((saida / "antes.mp4").read_bytes(), b"velho")
            self.assertTrue(os.path.samefile(saida / "video.mp4", video))
        dados = dados_da(html)
        self.assertEqual(dados["video"]["src"], "video.mp4")
        self.assertEqual(dados["antes"], {"src": "antes.mp4", "arquivo": "parte-1-v4.mp4"})
        self.assertEqual([(n["t"], n["kind"]) for n in dados["notas"]], [(8, "fix"), (None, "taste")])
        self.assertEqual([(n["de"], n["video"]) for n in dados["notas"]], [("v4", "new"), ("v4", "new")])
        self.assertEqual([(n["antes"], n["t"]) for n in dados["notas"]][0], (18, 8))
        self.assertIsNone(dados["conferir"])
        self.assertIn("conferir: nenhum relatório", texto)
        self.assertNotIn("</script>\"", html)
        self.assertIn("2 notas de partida, 1 sem hora", texto)

    def test_a_previa_acha_as_legendas_da_versao_e_nao_a_transcricao_do_final(self):
        with tempfile.TemporaryDirectory() as pasta:
            trabalho = Path(pasta) / "trabalho" / "parte-1-v5"
            trabalho.mkdir(parents=True)
            (trabalho / "legendas.ass").write_text("x", encoding="utf-8")
            (trabalho / "ouvido.json").write_text("[]", encoding="utf-8")
            args = SimpleNamespace(video=str(Path(pasta) / "parte-1-v5-rascunho.mp4"), legendas=None, palavras=None)
            self.assertEqual(uso.legendas_de(args), str(trabalho / "legendas.ass"))
            self.assertIsNone(uso.palavras_de(args))

    def conferido(self, pasta, video, itens, nome="conferir.json"):
        caminho = Path(pasta) / "trabalho" / video.stem / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps({"video": str(video), "itens": itens}), encoding="utf-8")
        return caminho

    def test_as_falhas_do_conferir_achado_na_pasta_de_trabalho_vao_aos_dados(self):
        itens = [{"grupo": "som", "nome": "pico", "estado": "ok", "texto": "ok"},
                 {"grupo": "regras", "nome": "regra 5", "estado": "falha", "texto": "peça curta", "detalhes": ["1,47 s"]},
                 {"grupo": "fala", "nome": "lento", "estado": "aviso", "texto": "quase"}]
        with tempfile.TemporaryDirectory() as pasta:
            video, _ = preparar(pasta)
            self.conferido(pasta, video, itens)
            self.conferido(pasta, video, [{"grupo": "estilo", "nome": "emblema", "estado": "falha", "texto": "sem traço"}], "conferir-estilo.json")
            codigo, texto, _ = rodar([str(video), "--palavras", str(Path(pasta) / "ouvido.json"), "--pasta", str(Path(pasta) / "pg"), "--sem-abrir"])
            html = (Path(pasta) / "pg" / "index.html").read_text(encoding="utf-8")
            dados = dados_da(html)
            pagina = list(Path(pasta, "pg").iterdir())
        self.assertEqual(codigo, 0)
        self.assertNotIn('id="conferir"', html)
        self.assertNotIn('id="curta"', html)
        self.assertNotIn("__CURTA__", html)
        self.assertNotIn("conferir.js", [a.name for a in pagina])
        self.assertIn("  - regras · regra 5: peça curta", texto)
        self.assertIn("  - estilo · emblema: sem traço", texto)
        self.assertEqual(dados["conferir"]["medidos"], 4)
        self.assertEqual(dados["conferir"]["arquivos"], ["conferir-estilo.json", "conferir.json"])
        self.assertEqual([(f["nome"], f["detalhes"]) for f in dados["conferir"]["falhas"]], [("emblema", []), ("regra 5", ["1,47 s"])])
        self.assertIn("conferir: 2 reprovadas de 4", texto)

    def test_medidas_fecham_a_nota_herdada_e_o_resumo_conta_as_abertas(self):
        with tempfile.TemporaryDirectory() as pasta:
            video, antes = preparar(pasta)
            medidas = Path(pasta) / "medidas.json"
            medidas.write_text(json.dumps([{"tipo": "visual", "t": 8, "consertada": True, "medida": "legenda a 12 px do dono"}]), encoding="utf-8")
            argv = [str(video), "--antes", str(antes), "--notas", str(Path(pasta) / "notas.md"), "--palavras", str(Path(pasta) / "ouvido.json"), "--pasta", str(Path(pasta) / "pg"), "--sem-abrir"]
            codigo, texto, _ = rodar(argv + ["--medidas", str(medidas)])
            dados = dados_da((Path(pasta) / "pg" / "index.html").read_text(encoding="utf-8"))
            sem = rodar(argv)[1]
        self.assertEqual(codigo, 0)
        self.assertEqual([(n["tipo"], n["origem"], n["medida"]) for n in dados["notas"]], [("visual", "herdada de v4", "legenda a 12 px do dono"), ("gosto", "herdada de v4", None)])
        self.assertIn("1 abertas no topo (0 folga, 0 aceleracao, 0 visual, 1 gosto; 0 novas), 1 consertadas (medido)", texto)
        self.assertIn("2 abertas no topo", sem)

    def test_o_rascunho_mostra_a_conferencia_curta_e_diz_quando_ela_nao_rodou(self):
        itens = [{"grupo": "som", "nome": "pico", "estado": "ok", "texto": "ok"}, {"grupo": "som", "nome": "emendas", "estado": "sem medida", "texto": "sem lista"},
                 {"grupo": "piscada", "nome": "nenhuma tela pisca", "estado": "aviso", "texto": "1 aviso(s)", "detalhes": ["13:09.53: <a tela muda>"]}]
        with tempfile.TemporaryDirectory() as pasta:
            final, _ = preparar(pasta)
            video = final.rename(final.with_name(final.stem + "-rascunho.mp4"))
            args = [str(video), "--palavras", str(Path(pasta) / "ouvido.json"), "--pasta", str(Path(pasta) / "pg"), "--sem-abrir"]
            self.assertEqual(rodar(args)[0], 0)
            sem = (Path(pasta) / "pg" / "index.html").read_text(encoding="utf-8")
            self.conferido(pasta, video, itens)
            self.assertEqual(rodar(args)[0], 0)
            com = (Path(pasta) / "pg" / "index.html").read_text(encoding="utf-8")
        self.assertIn("This draft was not checked.", sem)
        self.assertIn("1 to look at, 1 not measured.", com)
        self.assertIn("<li>nenhuma tela pisca: 13:09.53: &lt;a tela muda&gt;</li>", com)

    def test_conferir_de_outro_video_recusa(self):
        with tempfile.TemporaryDirectory() as pasta:
            video, antes = preparar(pasta)
            errado = self.conferido(pasta, antes, [])
            codigo, _, erro = rodar([str(video), "--conferir", str(errado), "--palavras", str(Path(pasta) / "ouvido.json"), "--pasta", str(Path(pasta) / "pg"), "--sem-abrir"])
        self.assertEqual(codigo, 2)
        self.assertIn("parte-1-v4.mp4, não de parte-1-v5.mp4", erro)

    def test_conferir_mais_velho_que_o_video_recusa(self):
        with tempfile.TemporaryDirectory() as pasta:
            video, _ = preparar(pasta)
            velho = self.conferido(pasta, video, [])
            os.utime(velho, ns=(video.stat().st_mtime_ns - 10**9, video.stat().st_mtime_ns - 10**9))
            codigo, _, erro = rodar([str(video), "--conferir", str(velho), "--palavras", str(Path(pasta) / "ouvido.json"), "--pasta", str(Path(pasta) / "pg"), "--sem-abrir"])
            os.utime(velho, ns=(video.stat().st_mtime_ns, video.stat().st_mtime_ns))
            de_novo, _, _ = rodar([str(video), "--conferir", str(velho), "--palavras", str(Path(pasta) / "ouvido.json"), "--pasta", str(Path(pasta) / "pg"), "--sem-abrir"])
        self.assertEqual(codigo, 2)
        self.assertIn("mais velho que parte-1-v5.mp4", erro)
        self.assertEqual(de_novo, 0)

    def test_json_que_nao_e_do_conferir_recusa(self):
        with tempfile.TemporaryDirectory() as pasta:
            video, _ = preparar(pasta)
            caminho = Path(pasta) / "x.json"
            caminho.write_text(json.dumps({"video": str(video)}), encoding="utf-8")
            codigo, _, erro = rodar([str(video), "--conferir", str(caminho), "--palavras", str(Path(pasta) / "ouvido.json"), "--pasta", str(Path(pasta) / "pg"), "--sem-abrir"])
        self.assertEqual(codigo, 2)
        self.assertIn("falta a lista de itens", erro)

    def test_notas_sem_versao_anterior_nao_sao_herdadas(self):
        with tempfile.TemporaryDirectory() as pasta:
            video, _ = preparar(pasta)
            rodar([str(video), "--notas", str(Path(pasta) / "notas.md"), "--palavras", str(Path(pasta) / "ouvido.json"), "--pasta", str(Path(pasta) / "pg"), "--sem-abrir"])
            dados = dados_da((Path(pasta) / "pg" / "index.html").read_text(encoding="utf-8"))
        self.assertEqual([(n["de"], n["video"]) for n in dados["notas"]], [(None, "new"), (None, "new")])

    def test_a_pagina_segue_o_contrato_de_voto_com_um_item(self):
        dados = gerar.montar_dados({"arquivo": "a.mp4", **SONDA}, None, {"cenas": [], "palavras": []})
        html = gerar.pagina(dados)
        itens = re.search(r"data-voto-itens=\"([^\"]+)\"", html).group(1).replace("&quot;", '"')
        self.assertEqual(json.loads(itens), ["Video review of a.mp4"])
        self.assertEqual(html.count("data-voto-opcao="), 1)
        self.assertEqual(html.count("data-voto-resumo"), 1)

    def test_a_mesma_entrada_da_a_mesma_chave_e_notas_novas_outra(self):
        um = gerar.chave("v", [{"t": 1}])
        self.assertEqual(um, gerar.chave("v", [{"t": 1}]))
        self.assertNotEqual(um, gerar.chave("v", [{"t": 2}]))

    def test_sem_palavras_nem_legendas_explica_o_que_falta(self):
        with tempfile.TemporaryDirectory() as pasta:
            video, _ = preparar(pasta)
            codigo, _, erro = rodar([str(video), "--sem-abrir"])
        self.assertEqual(codigo, 2)
        self.assertIn("--palavras", erro)

    def test_arquivo_que_nao_existe_sai_com_dois(self):
        codigo, _, erro = rodar(["/nao/existe.mp4", "--sem-abrir"])
        self.assertEqual((codigo, "não existe" in erro), (2, True))

    def test_abre_no_servidor_do_chief(self):
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0)) as chamada, mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(uso.abrir("x/index.html"), 0)
        args, kwargs = chamada.call_args
        self.assertEqual(args[0][:3], ["npx", "-y", "lavish-axi"])
        self.assertEqual(kwargs["env"]["LAVISH_AXI_PORT"], "4388")
        self.assertEqual(kwargs["env"]["LAVISH_AXI_STATE_DIR"], os.path.expanduser("~/home-repo/state/crew/_mesa/lavish"))

    def test_o_cli_do_video_chama_o_revisar(self):
        with mock.patch("os.nice"), mock.patch.object(uso, "main", return_value=0) as principal:
            self.assertEqual(cli.main(["revisar", "v.mp4", "--sem-abrir"]), 0)
        principal.assert_called_once_with(["v.mp4", "--sem-abrir"])


class Pecas(unittest.TestCase):
    def test_cada_script_e_folha_de_estilo_da_pagina_existe(self):
        html = (PAGINA / gerar.MODELO).read_text(encoding="utf-8")
        locais = re.findall(r'(?:src|href)="([^":]+\.(?:js|css))"', html)
        self.assertGreater(len(locais), 5)
        for nome in locais:
            self.assertTrue((PAGINA / nome).is_file(), nome)

    def test_cada_id_que_o_codigo_pede_existe_no_html(self):
        html = (PAGINA / gerar.MODELO).read_text(encoding="utf-8")
        ids = set(re.findall(r'id="([^"]+)"', html))
        pedidos = set()
        for js in PAGINA.glob("*.js"):
            texto = js.read_text(encoding="utf-8")
            pedidos |= set(re.findall(r"R\.el\('([a-z-]+)'\)", texto))
            pedidos |= {"anexo-" + i for i in re.findall(r"mostrarAnexo\('([a-z]+)'", texto)}
            pedidos |= {"limpar-" + i for i in re.findall(r"mostrarAnexo\('([a-z]+)'", texto)}
        self.assertFalse(pedidos - ids, sorted(pedidos - ids))


if __name__ == "__main__":
    unittest.main()
