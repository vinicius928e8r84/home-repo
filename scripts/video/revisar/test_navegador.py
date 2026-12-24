import contextlib
import functools
import http.server
import io
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from scripts.video.revisar import feedback, isolado, uso

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

LARGURA, ALTURA, FPS, SEGUNDOS = 320, 180, 30, 4


def video_sintetico(destino):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={LARGURA}x{ALTURA}:rate={FPS}:duration={SEGUNDOS}", "-c:v", "libvpx", "-b:v", "200k", str(destino)]
    return subprocess.run(cmd, check=False).returncode == 0


class Quieto(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *argumentos):
        return None

    def send_head(self):
        pedido = self.headers.get("Range")
        caminho = Path(self.translate_path(self.path))
        if not pedido or not caminho.is_file():
            return super().send_head()
        tamanho = caminho.stat().st_size
        inicio, _, fim = pedido.replace("bytes=", "").partition("-")
        de = int(inicio or 0)
        ate = int(fim) if fim else tamanho - 1
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(str(caminho)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {de}-{ate}/{tamanho}")
        self.send_header("Content-Length", str(ate - de + 1))
        self.end_headers()
        with open(caminho, "rb") as arquivo:
            arquivo.seek(de)
            return io.BytesIO(arquivo.read(ate - de + 1))

    def copyfile(self, origem, destino):
        destino.write(origem.read())


def servir(pasta):
    manipulador = functools.partial(Quieto, directory=str(pasta))
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), manipulador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor


def gerar_pagina(pasta):
    novo, antes = Path(pasta) / "parte-1-v2.webm", Path(pasta) / "parte-1-v1.webm"
    if not video_sintetico(novo):
        return None
    shutil.copyfile(novo, antes)
    (Path(pasta) / "ouvido.json").write_text('[{"w": "hello", "s": 0.5, "e": 1.0}]', encoding="utf-8")
    saida = Path(pasta) / "site"
    with contextlib.redirect_stdout(io.StringIO()):
        codigo = uso.main([str(novo), "--antes", str(antes), "--palavras", str(Path(pasta) / "ouvido.json"), "--pasta", str(saida), "--sem-abrir"])
    return saida if codigo == 0 else None



@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "playwright ou ffmpeg ausente: use o venv do vídeo")
class ComNavegador(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.isolamento = isolado.Isolamento().iniciar()
        cls.pasta = tempfile.TemporaryDirectory()
        cls.site = gerar_pagina(cls.pasta.name)
        if cls.site is None:
            cls.pasta.cleanup()
            cls.isolamento.encerrar()
            raise unittest.SkipTest("o ffmpeg não gerou o vídeo de teste")
        cls.servidor = servir(cls.site)
        cls.url = f"http://127.0.0.1:{cls.servidor.server_address[1]}/index.html"
        cls.playwright = sync_playwright().start()
        try:
            cls.navegador = cls.playwright.chromium.launch(args=["--no-sandbox"])
        except Exception as erro:
            cls.playwright.stop()
            cls.servidor.shutdown()
            cls.pasta.cleanup()
            cls.isolamento.encerrar()
            raise unittest.SkipTest(f"sem navegador: {erro}") from erro

    @classmethod
    def tearDownClass(cls):
        cls.navegador.close()
        cls.playwright.stop()
        cls.servidor.shutdown()
        cls.servidor.server_close()
        cls.pasta.cleanup()
        assert cls.isolamento.encerrar() == []

    def setUp(self):
        self.contexto = self.navegador.new_context(viewport={"width": 1400, "height": 900})
        self.addCleanup(self.contexto.close)
        self.pagina = self.contexto.new_page()
        self.pagina.set_default_timeout(4000)
        self.pagina.add_init_script("window.pedidos = []; window.lavish = {queuePrompt(texto, opcoes) { window.pedidos.push({texto, opcoes}); }, sendQueuedPrompts() {}}")
        self.pagina.goto(self.url)
        self.pagina.wait_for_function("document.getElementById('video-new').readyState >= 2 && document.getElementById('video-old').readyState >= 2")

    def ir_ao_quadro(self, quadro):
        self.pagina.evaluate(f"R.player.ir(({quadro} + 0.5) / {FPS})")
        self.pagina.wait_for_function(f"R.quadroDe(R.player.agora()) === {quadro}")

    def arrastar(self, de, ate):
        caixa = self.pagina.locator("#camada").bounding_box()
        pontos = [(caixa["x"] + caixa["width"] * f[0], caixa["y"] + caixa["height"] * f[1]) for f in (de, ate)]
        self.pagina.mouse.move(*pontos[0])
        self.pagina.mouse.down()
        self.pagina.mouse.move((pontos[0][0] + pontos[1][0]) / 2, (pontos[0][1] + pontos[1][1]) / 2)
        self.pagina.mouse.move(*pontos[1])
        self.pagina.mouse.up()

    def escrever_nota(self, texto, tipo="fix"):
        self.pagina.fill("#editor-texto", texto)
        self.pagina.check(f"input[name=tipo][value={tipo}]", force=True)
        self.pagina.press("#editor-texto", "Enter")

    def guardadas(self):
        return json.loads(self.pagina.evaluate("localStorage.getItem(R.dados.chave)"))["notas"]

    def digitar_nota(self, texto):
        self.pagina.keyboard.press("n")
        self.pagina.type("#editor-texto", texto)


class PaginaNoNavegador(ComNavegador):
    def test_nota_com_caixa_quadro_tipo_e_envio(self):
        self.ir_ao_quadro(45)
        self.arrastar((0.25, 0.25), (0.75, 0.5))
        self.assertIn("box at 25%, 25%", self.pagina.inner_text("#anexo-caixa"))
        self.escrever_nota("o rosto some", "taste")
        nota = self.guardadas()[0]
        self.assertEqual(nota["kind"], "taste")
        self.assertEqual(nota["box"], [0.25, 0.25, 0.5, 0.25])
        self.assertAlmostEqual(nota["t"], 45.5 / FPS, places=2)
        self.pagina.click("#enviar")
        texto = self.pagina.input_value("#texto-saida")
        enviado = json.loads(texto.split("```json\n")[1].split("\n```")[0])["notes"][0]
        self.assertEqual((enviado["frame"], enviado["kind"]), (45, "taste"))
        self.assertEqual(enviado["box"], {"x": 0.25, "y": 0.25, "w": 0.5, "h": 0.25})
        self.assertIn("(frame 45)", texto)
        self.assertIn("TASTE", texto)

    def test_quadro_a_quadro_bate_com_o_numero_da_nota(self):
        self.ir_ao_quadro(10)
        self.pagina.keyboard.press(".")
        self.pagina.wait_for_function("R.quadroDe(R.player.agora()) === 11")
        self.pagina.keyboard.press("n")
        self.assertIn("frame 11", self.pagina.inner_text("#editor-titulo"))

    def test_as_notas_voltam_depois_de_recarregar(self):
        self.pagina.keyboard.press("n")
        self.escrever_nota("fica depois do reload")
        self.pagina.reload()
        self.pagina.wait_for_function("R.notas.todas().length === 1")
        self.assertEqual(self.pagina.evaluate("R.notas.todas()[0].text"), "fica depois do reload")

    def test_a_virgula_volta_um_quadro(self):
        self.ir_ao_quadro(20)
        self.pagina.keyboard.press(",")
        self.pagina.wait_for_function("R.quadroDe(R.player.agora()) === 19")

    def test_nota_feita_na_versao_antiga_sai_no_envio_com_o_nome_da_antiga(self):
        self.pagina.keyboard.press("o")
        self.pagina.wait_for_function("R.player.versao() === 'old'")
        self.digitar_nota("so na antiga")
        self.pagina.keyboard.press("Enter")
        self.pagina.click("#enviar")
        pacote = json.loads(self.pagina.input_value("#texto-saida").split("```json\n")[1].split("\n```")[0])
        self.assertEqual(pacote["notes"][0]["video"], "parte-1-v1.webm")
        self.assertEqual(pacote["video"], "parte-1-v2.webm")

    def test_a_tecla_n_abre_a_nota(self):
        self.assertTrue(self.pagina.locator("#editor").is_hidden())
        self.pagina.keyboard.press("n")
        self.assertTrue(self.pagina.locator("#editor").is_visible())

    def test_trocar_para_a_versao_antiga_nao_volta_ao_zero(self):
        self.ir_ao_quadro(60)
        self.pagina.keyboard.press("o")
        self.pagina.wait_for_function("R.player.versao() === 'old'")
        self.pagina.wait_for_timeout(300)
        self.assertEqual(self.pagina.evaluate("R.quadroDe(R.player.agora())"), 60)
        self.pagina.keyboard.press("o")
        self.pagina.wait_for_function("R.player.versao() === 'new'")
        self.assertEqual(self.pagina.evaluate("R.quadroDe(R.player.agora())"), 60)

    def test_o_arrasto_sem_nota_aberta_abre_a_nota_com_a_caixa(self):
        self.arrastar((0.1, 0.1), (0.4, 0.6))
        self.assertTrue(self.pagina.locator("#editor").is_visible())
        self.assertEqual(self.pagina.evaluate("R.editor.rascunho().box"), [0.1, 0.1, 0.3, 0.5])

    def pendentes(self):
        return self.pagina.inner_text("#nao-enviadas") if self.pagina.locator("#nao-enviadas").is_visible() else ""

    def test_cada_tecla_digitada_ja_guarda_a_nota_e_o_selo_conta(self):
        self.assertEqual(self.pendentes(), "")
        self.digitar_nota("ab")
        self.assertEqual([n["text"] for n in self.guardadas()], ["ab"])
        self.assertEqual(self.pendentes(), "1 note not sent")
        self.pagina.type("#editor-texto", "c")
        self.assertEqual([n["text"] for n in self.guardadas()], ["abc"])
        self.assertTrue(self.pagina.locator("#editor").is_visible())

    def test_nota_digitada_sem_enter_volta_depois_de_recarregar_com_o_selo(self):
        self.digitar_nota("sem enter")
        self.pagina.reload()
        self.pagina.wait_for_function("R.notas.todas().length === 1")
        self.assertEqual(self.pagina.evaluate("R.notas.todas()[0].text"), "sem enter")
        self.assertEqual(self.pendentes(), "1 note not sent")

    def test_mudar_o_tipo_e_a_caixa_depois_de_digitar_tambem_guarda(self):
        self.digitar_nota("com tipo")
        self.pagina.check("input[name=tipo][value=praise]", force=True)
        self.assertEqual(self.guardadas()[0]["kind"], "praise")
        self.arrastar((0.2, 0.2), (0.6, 0.6))
        self.assertEqual(self.guardadas()[0]["box"], [0.2, 0.2, 0.4, 0.4])
        self.assertEqual(len(self.guardadas()), 1)

    def test_mover_a_nota_para_o_tempo_de_agora_tambem_guarda(self):
        self.ir_ao_quadro(30)
        self.digitar_nota("vai andar")
        self.ir_ao_quadro(60)
        self.pagina.click("#mover")
        self.assertAlmostEqual(self.guardadas()[0]["t"], 60.5 / FPS, places=2)

    def test_apagar_o_texto_nao_apaga_a_nota_ja_guardada(self):
        self.digitar_nota("fica")
        self.pagina.fill("#editor-texto", "")
        self.assertEqual([n["text"] for n in self.guardadas()], ["fica"])

    def test_nota_vazia_nao_e_guardada(self):
        self.pagina.keyboard.press("n")
        self.pagina.fill("#editor-texto", "   ")
        self.assertEqual(self.pagina.evaluate("localStorage.getItem(R.dados.chave)"), None)
        self.assertEqual(self.pendentes(), "")

    def test_o_selo_conta_no_singular_e_no_plural(self):
        self.digitar_nota("um")
        self.assertEqual(self.pendentes(), "1 note not sent")
        self.pagina.keyboard.press("Enter")
        self.digitar_nota("dois")
        self.assertEqual(self.pendentes(), "2 notes not sent")

    def test_o_envio_zera_o_selo_e_a_nota_nova_o_rearma(self):
        self.digitar_nota("primeira")
        self.pagina.keyboard.press("Enter")
        self.pagina.click("#enviar")
        self.assertEqual(self.pendentes(), "")
        self.digitar_nota("depois do envio")
        self.assertEqual(self.pendentes(), "2 notes not sent")

    def test_o_envio_continua_enviado_depois_de_recarregar(self):
        self.digitar_nota("enviada")
        self.pagina.keyboard.press("Enter")
        self.pagina.click("#enviar")
        self.pagina.reload()
        self.pagina.wait_for_function("R.notas.todas().length === 1")
        self.assertEqual(self.pendentes(), "")

    def test_envio_sem_lavish_nao_conta_como_enviado(self):
        self.pagina.evaluate("delete window.lavish")
        self.digitar_nota("so copiada")
        self.pagina.keyboard.press("Enter")
        self.pagina.click("#enviar")
        self.assertIn("Lavish is not connected", self.pagina.inner_text("#estado-envio"))
        self.assertEqual(self.pendentes(), "1 note not sent")

    def test_o_pedido_ao_agente_leva_a_etiqueta_e_o_passo_de_guardar(self):
        self.digitar_nota("para o agente")
        self.pagina.keyboard.press("Enter")
        self.pagina.click("#enviar")
        pedido = self.pagina.evaluate("window.pedidos[0]")
        self.assertEqual(pedido["opcoes"]["tag"], feedback.ETIQUETA)
        self.assertIn("python -m scripts.video revisar parte-1-v2.webm --guardar", pedido["texto"])

    def test_a_pagina_do_dono_nao_tem_caixa_do_conferir(self):
        self.assertEqual(self.pagina.locator("#conferir").count(), 0)
        self.assertNotIn("Automatic check", self.pagina.inner_text("body"))

    def carregar(self, notas):
        self.pagina.evaluate("(notas) => notas.forEach((n) => R.notas.por({end: null, box: null, words: null, kind: 'fix', video: 'new', ...n}))", notas)

    def test_nota_herdada_so_conta_depois_de_marcada_ainda_errada(self):
        self.carregar([{"t": 2, "antes": 1.5, "text": "velha", "de": "v1"}, {"t": 3, "antes": 2.5, "text": "outra", "de": "v1"}, {"t": 1, "text": "nova"}])
        self.assertIn("from v1 — still wrong? Click to compare", self.pagina.locator(".nota.herdada").first.inner_text())
        self.assertEqual(self.pagina.inner_text("#enviar"), "Send 1 notes")
        self.pagina.click(".nota.herdada >> nth=0")
        self.assertTrue(self.pagina.locator("#comparar").is_visible())
        self.assertIn("OLD v1 · 0:01.50", self.pagina.inner_text("#cmp-old-nome"))
        self.assertIn("NEW · 0:02.00", self.pagina.inner_text("#cmp-new-nome"))
        self.pagina.click("#cmp-errado")
        self.assertIn("OLD v1 · 0:02.50", self.pagina.inner_text("#cmp-old-nome"))
        self.pagina.click("#cmp-feito")
        self.assertFalse(self.pagina.locator("#comparar").is_visible())
        self.assertEqual(self.pagina.inner_text("#enviar"), "Send 2 notes")
        self.pagina.click("#enviar")
        texto = self.pagina.input_value("#texto-saida")
        self.assertIn("carried from v1 (was 0:01.50 there), kept as still wrong", texto)
        self.assertNotIn("outra", texto)

    def test_o_trecho_de_3_s_volta_ao_comeco_e_so_um_lado_tem_som(self):
        self.carregar([{"t": 2, "antes": 1.5, "text": "velha", "de": "v1"}])
        self.pagina.click(".nota.herdada")
        self.pagina.wait_for_function("document.getElementById('cmp-new').currentTime > 1.2")
        self.assertEqual(self.pagina.evaluate("['cmp-old', 'cmp-new'].map((id) => document.getElementById(id).muted)"), [True, False])
        self.pagina.click("#cmp-old")
        self.assertEqual(self.pagina.evaluate("['cmp-old', 'cmp-new'].map((id) => document.getElementById(id).muted)"), [False, True])
        self.pagina.wait_for_timeout(3800)
        self.assertTrue(self.pagina.evaluate("(() => { const v = document.getElementById('cmp-new'); return !v.paused && !v.ended && v.currentTime < 3.6; })()"))

    def test_nota_da_ia_so_conta_confirmada_e_apagada_some(self):
        self.carregar([{"t": 1, "text": "a", "ia": True, "id": "ia01"}, {"t": 2, "text": "b", "ia": True, "id": "ia02"}])
        self.assertIn("IA · confirm or delete", self.pagina.locator(".nota.ia").first.inner_text())
        self.assertEqual(self.pagina.inner_text("#enviar"), "Send notes")
        self.pagina.click(".nota.ia >> nth=0 >> .ia-confirmar")
        self.pagina.click(".nota.ia >> nth=1 >> .ia-apagar")
        self.assertEqual(self.pagina.locator(".nota.ia").count(), 1)
        self.pagina.click("#enviar")
        self.assertIn("IA note, confirmed by the owner", self.pagina.input_value("#texto-saida"))

    def test_nota_sem_lugar_fica_em_lista_a_parte_e_entra_pelo_botao(self):
        html = self.pagina.evaluate("R.dados.sem_lugar = [{t: 17.91, de: 'v6', kind: 'fix', text: 'cortada'}]; R.levadas.ligar(); document.getElementById('sem-lugar').innerText")
        self.assertIn("Could not place (1)", html)
        self.pagina.click("#sem-lugar button")
        self.assertEqual(self.pagina.evaluate("R.notas.contam().map((n) => n.text)"), ["cortada"])

    def test_nota_herdada_medida_como_consertada_vai_para_a_caixa_fechada_e_nao_conta(self):
        base = {"t": 1, "de": "v6", "kind": "fix", "tipo": "folga", "origem": "herdada de v6"}
        self.carregar([{**base, "id": "a", "text": "corte a", "medida": "pausa 0,11 s"}, {**base, "id": "b", "text": "corte b"}, {**base, "id": "c", "text": "corte c", "medida": "x", "veredito": "errado"}])
        self.assertEqual(self.pagina.locator("#lista .nota").evaluate_all("(ns) => ns.map((n) => n.dataset.id)"), ["b", "c"])
        self.assertFalse(self.pagina.evaluate("document.getElementById('consertadas').open"))
        self.assertIn("Fixed (measured) · 1", self.pagina.inner_text("#consertadas summary"))
        self.assertEqual(self.pagina.evaluate("R.notas.contam().map((n) => n.id)"), ["c"])
        self.pagina.click("#consertadas summary")
        self.assertIn("fixed, measured: pausa 0,11 s", self.pagina.inner_text("#consertadas"))
        self.assertIn("folga · herdada de v6", self.pagina.inner_text("#lista .nota >> nth=0"))

    def test_tela_cheia_pelo_botao_e_pela_tecla_f_mantem_a_caixa_de_nota(self):
        self.pagina.click("#tela-cheia")
        self.pagina.wait_for_function("document.fullscreenElement && document.fullscreenElement.classList.contains('app')")
        self.pagina.keyboard.press("n")
        self.assertTrue(self.pagina.locator("#editor").is_visible())
        self.pagina.press("#editor-texto", "Escape")
        self.arrastar((0.2, 0.2), (0.6, 0.6))
        self.assertIn("box at 20%, 20%", self.pagina.inner_text("#anexo-caixa"))
        self.pagina.press("#editor-texto", "Escape")
        self.pagina.keyboard.press("f")
        self.pagina.wait_for_function("!document.fullscreenElement")

    def test_a_pagina_nao_tenta_mais_o_aviso_de_fechar_a_aba(self):
        self.digitar_nota("sem dialogo")
        self.assertFalse(self.pagina.evaluate("(() => { const e = new Event('beforeunload', {cancelable: true}); window.dispatchEvent(e); return e.defaultPrevented; })()"))
        self.assertIn("saved as you type", self.pagina.inner_text("#aviso-fechar"))


if __name__ == "__main__":
    unittest.main()
