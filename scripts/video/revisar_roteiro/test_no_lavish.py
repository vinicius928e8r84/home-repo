import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.revisar_roteiro import comparar, entregue, gerar, guarda
from scripts.video.revisar_roteiro.exemplo import V1, V2

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

LAVISH = ["npx", "-y", "lavish-axi"]
ESPERA_S = 90
PC = {"viewport": {"width": 1280, "height": 800}}
TELAS = (PC, {"viewport": {"width": 1920, "height": 1080}}, {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True})
ARRASTAR = """([i, de, j, ate]) => {
  const u = [...document.querySelectorAll('.fala .un[lang=en]')];
  u[i].scrollIntoView({ block: 'center' });
  const faixa = document.createRange();
  faixa.setStart(u[i].firstChild, de);
  faixa.setEnd(u[j].firstChild, ate);
  getSelection().removeAllRanges();
  getSelection().addRange(faixa);
}"""


def porta_livre():
    with socket.socket() as soquete:
        soquete.bind(("127.0.0.1", 0))
        return soquete.getsockname()[1]


@unittest.skipUnless(sync_playwright and shutil.which("npx"), "playwright ou npx ausente: use o venv do vídeo")
class NoLavish(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        porta, self.porta_da_guarda = porta_livre(), porta_livre()
        self.env = {**os.environ, "LAVISH_AXI_PORT": str(porta), "LAVISH_AXI_STATE_DIR": str(self.pasta / "estado"), "LAVISH_AXI_NO_OPEN": "1", "LAVISH_AXI_TELEMETRY": "0",
                    "ROTEIRO_GUARDA_PORTA": str(self.porta_da_guarda)}
        troca = mock.patch.dict(os.environ, self.env)
        troca.start()
        self.addCleanup(troca.stop)
        self.roteiro = self.pasta / "chaleira.md"
        self.roteiro.write_text(V1, encoding="utf-8")
        self.html = self.gerar()
        self.ligar_a_guarda()
        feito = subprocess.run([*LAVISH, str(self.html)], env=self.env, capture_output=True, text=True, timeout=ESPERA_S, check=False)
        self.addCleanup(subprocess.run, [*LAVISH, "stop"], env=self.env, capture_output=True, timeout=ESPERA_S, check=False)
        achou = re.search(r"/session/([0-9a-f]+)", feito.stdout)
        if not achou:
            self.skipTest(f"o lavish-axi não abriu: {feito.stderr[-300:]}")
        self.url = f"http://127.0.0.1:{porta}/session/{achou.group(1)}"
        tocador = sync_playwright().start()
        self.addCleanup(tocador.stop)
        self.navegador = tocador.chromium.launch(args=["--no-sandbox"])
        self.addCleanup(self.navegador.close)

    def gerar(self, **outros):
        return gerar.escrever(self.pasta / "pagina", gerar.montar(self.roteiro, **outros))

    def ligar_a_guarda(self):
        self.guarda = guarda.servidor("127.0.0.1", self.porta_da_guarda, self.pasta / "guarda")
        threading.Thread(target=self.guarda.serve_forever, daemon=True).start()
        self.addCleanup(self.desligar_a_guarda)

    def desligar_a_guarda(self):
        if self.guarda:
            self.guarda.shutdown()
            self.guarda.server_close()
            self.guarda = None

    def abrir(self, tela=PC):
        pagina = self.navegador.new_context(**tela).new_page()
        pagina.set_default_timeout(15000)
        pagina.goto(self.url)
        return pagina, self.quadro(pagina)

    def quadro(self, pagina):
        for _ in range(60):
            for quadro in pagina.frames:
                if "/artifact/" in quadro.url and quadro.evaluate("Boolean(window.R && R.guarda && R.temLavish())"):
                    return quadro
            pagina.wait_for_timeout(250)
        self.fail("a página não apareceu dentro do Lavish")

    def anotar(self, quadro, tipo, texto="", onde=(0, 8, 1, 11)):
        quadro.evaluate(ARRASTAR, list(onde))
        quadro.click(f"[data-tipo={tipo}]")
        if texto:
            quadro.fill("#escrito", texto)
            quadro.press("#escrito", "Enter")

    def salvo(self, quadro):
        quadro.wait_for_function("document.getElementById('salvo').textContent === 'Salvo'")

    def test_nota_atravessa_frases_sobrevive_a_recarregar_e_a_fechar_em_cada_tela(self):
        for i, tela in enumerate(TELAS):
            with self.subTest(tela=tela["viewport"]):
                pagina, quadro = self.abrir(tela)
                self.anotar(quadro, "diria", f"minha frase {i}")
                self.salvo(quadro)
                self.assertLessEqual(quadro.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
                pagina.reload()
                quadro = self.quadro(pagina)
                quadro.wait_for_function(f"R.notas.todas().length === {i + 1}")
                pagina.context.close()
                pagina, quadro = self.abrir(tela)
                quadro.wait_for_function(f"R.notas.todas().length === {i + 1}")
                ultima = quadro.evaluate("R.notas.todas().at(-1)")
                self.assertEqual([p["texto"] for p in ultima["pedacos"]], ["this kettle.", "It whistles"])
                pagina.context.close()

    def test_o_envio_chega_inteiro_e_vira_arquivo_para_o_escritor(self):
        _, quadro = self.abrir()
        for i in range(40):
            self.anotar(quadro, "nota", f"comentário {i} " + "ç" * 400)
        quadro.click("#cena-the-timer .aprovar")
        quadro.click("#enviar")
        quadro.wait_for_function("document.getElementById('enviar').textContent === 'Enviado'")
        texto = self.esperar_no_lavish()
        alvo = entregue.guardar(self.roteiro, [texto], {})[0]
        dados = json.loads(alvo.read_text(encoding="utf-8"))
        self.assertEqual((dados["total"], dados["aprovadas"]), (40, ["the-timer"]))
        self.assertEqual(dados["notas"][39]["texto"], "comentário 39 " + "ç" * 400)
        self.assertEqual(dados["notas"][0]["frases"], ["Look at this kettle.", "It whistles when the water is ready."])

    def test_depois_do_poll_as_notas_saem_da_saida_dele(self):
        _, quadro = self.abrir()
        self.anotar(quadro, "nota", 'com "aspas", vírgula e \\barra')
        quadro.click("#enviar")
        self.esperar_no_lavish()
        saida = subprocess.run([*LAVISH, "poll", str(self.html)], env=self.env, capture_output=True, text=True, timeout=ESPERA_S, check=False).stdout
        with self.assertRaisesRegex(entregue.ErroDeRoteiro, "não tem notas"):
            entregue.do_lavish(self.html)
        dados = json.loads(entregue.guardar(self.roteiro, entregue.do_texto(saida), {})[0].read_text(encoding="utf-8"))
        self.assertTrue(self.roteiro.with_name("notas-chaleira.md").read_text(encoding="utf-8").startswith("# Notas do dono"))
        self.assertEqual(dados["notas"][0]["texto"], 'com "aspas", vírgula e \\barra')

    def esperar_no_lavish(self):
        for _ in range(40):
            try:
                return entregue.do_lavish(self.html)[-1]
            except entregue.ErroDeRoteiro as erro:
                ultimo = erro
                time.sleep(0.25)
        raise ultimo

    def test_sem_o_guarda_notas_a_pagina_avisa_e_recarregar_ainda_traz_a_nota(self):
        self.desligar_a_guarda()
        pagina, quadro = self.abrir()
        self.anotar(quadro, "cortar")
        quadro.wait_for_function("document.getElementById('salvo').textContent === 'Envie antes de fechar esta aba'")
        pagina.wait_for_timeout(2500)
        pagina.reload()
        self.quadro(pagina).wait_for_function("R.notas.todas().length === 1")

    def test_trecho_que_mudou_no_mesmo_arquivo_avisa_e_vai_no_envio(self):
        pagina, quadro = self.abrir()
        self.anotar(quadro, "ia", onde=(1, 0, 1, 11))
        self.salvo(quadro)
        logo = "(() => { document.querySelector('#cena-the-kettle .aprovar').click(); return document.getElementById('salvo').textContent; })()"
        self.assertEqual(quadro.evaluate(logo), "Salvando")
        self.salvo(quadro)
        pagina.context.close()
        self.roteiro.write_text(V2, encoding="utf-8")
        self.gerar()
        _, quadro = self.abrir()
        quadro.wait_for_selector("#notas .alerta")
        self.assertTrue(quadro.is_visible("#cena-the-kettle .alerta"))
        enviada = quadro.evaluate("R.envio.montar().pacote")
        self.assertEqual((enviada["aprovadas"], enviada["notas"][0]["trecho_mudou"], enviada["notas"][0]["trecho"]), ([], True, "It whistles"))

    def test_a_nota_nao_gruda_em_outra_frase_com_a_mesma_palavra(self):
        pagina, quadro = self.abrir()
        self.anotar(quadro, "nota", "esta chaleira", onde=(0, 13, 0, 19))
        self.salvo(quadro)
        antes = quadro.evaluate("R.notas.ancora(R.notas.todas()[0])[0].texto")
        pagina.context.close()
        self.roteiro.write_text(V1.replace("Look at this kettle.", "Look at this.").replace("I never burn my tea anymore.", "Hug my other kettle."), encoding="utf-8")
        self.gerar()
        _, quadro = self.abrir()
        quadro.wait_for_function("R.notas.todas().length === 1")
        nota = quadro.evaluate("R.envio.montar().pacote.notas[0]")
        self.assertEqual((antes, nota["trecho_mudou"], nota["frases"]), ("kettle", True, ["Look at this kettle."]))
        self.assertIn("A frase mudou", quadro.inner_text("#notas .alerta"))

    def test_a_nota_segue_a_frase_que_so_mudou_de_lugar(self):
        pagina, quadro = self.abrir()
        self.anotar(quadro, "nota", "segue", onde=(0, 13, 0, 19))
        self.salvo(quadro)
        pagina.context.close()
        self.roteiro.write_text(V1.replace("- Look at this kettle.", "- One kettle more.\n  *Mais uma.*\n- Look at this kettle."), encoding="utf-8")
        self.gerar()
        _, quadro = self.abrir()
        quadro.wait_for_function("R.notas.todas().length === 1")
        nota = quadro.evaluate("R.envio.montar().pacote.notas[0]")
        self.assertEqual((nota["trecho_mudou"], nota["frases"]), (False, ["Look at this kettle."]))

    def test_com_o_guarda_notas_fora_do_ar_a_abertura_avisa_e_depois_traz_as_notas(self):
        pagina, quadro = self.abrir()
        self.anotar(quadro, "nota", "já salva")
        self.salvo(quadro)
        pagina.context.close()
        self.desligar_a_guarda()
        _, quadro = self.abrir()
        quadro.wait_for_function("document.getElementById('salvo').textContent.includes('não abriram')")
        self.ligar_a_guarda()
        quadro.wait_for_function("R.notas.todas().length === 1 && !document.getElementById('salvo').textContent")

    def test_o_envio_leva_as_notas_do_outro_aparelho(self):
        _, no_pc = self.abrir()
        _, no_celular = self.abrir(TELAS[2])
        self.anotar(no_pc, "nota", "do pc")
        self.salvo(no_pc)
        self.anotar(no_celular, "nota", "do celular")
        self.salvo(no_celular)
        no_pc.evaluate("document.getElementById('enviar').click()")
        no_pc.wait_for_function("document.getElementById('enviar').textContent === 'Enviado'")
        chegou = entregue.pacote_do_texto(self.esperar_no_lavish())
        self.assertEqual(sorted(n["texto"] for n in chegou["notas"]), ["do celular", "do pc"])

    def test_a_nota_que_ficou_fora_do_envio_do_outro_aparelho_continua_por_enviar(self):
        _, quadro = self.abrir()
        self.anotar(quadro, "nota", "sem rede")
        quadro.evaluate("R.notas.juntar({ notas: {}, cenas: {}, enviado: Date.now() + 1000 })")
        self.assertTrue(quadro.evaluate("R.notas.pendente()"))

    def test_com_o_lavish_fora_do_ar_nao_diz_enviado_e_a_segunda_tentativa_chega(self):
        pagina, quadro = self.abrir()
        self.anotar(quadro, "nota", "não me perca")
        self.salvo(quadro)
        pagina.route("**/prompts", lambda rota: rota.abort())
        quadro.click("#enviar")
        pagina.wait_for_timeout(3000)
        self.assertNotIn("Enviado", quadro.inner_text("#enviar") + quadro.inner_text("#recado"))
        quadro.wait_for_selector("#saida:not([hidden])", timeout=30000)
        self.assertIn("não me perca", quadro.input_value("#texto-saida"))
        self.assertEqual(quadro.inner_text("#enviar"), "Enviar")
        pagina.unroute("**/prompts")
        quadro.evaluate("document.getElementById('enviar').click()")
        quadro.wait_for_function("document.getElementById('enviar').textContent === 'Enviado'")
        self.assertIn("não me perca", self.esperar_no_lavish())
        self.assertFalse(quadro.is_visible("#saida"))

    def comecar_a_escrever(self, quadro, tipo, texto):
        quadro.evaluate(ARRASTAR, [0, 8, 1, 11])
        quadro.click(f"[data-tipo={tipo}]")
        quadro.press("#escrito", "ControlOrMeta+a")
        quadro.locator("#escrito").press_sequentially(texto)

    def test_o_texto_na_caixa_nao_some_ao_mudar_de_lugar(self):
        _, quadro = self.abrir()
        saidas = {
            "outra frase": lambda: quadro.click(".fala .un[lang=en] >> nth=3"),
            "outro tipo que escreve": lambda: quadro.click("[data-tipo=diria]"),
            "outro tipo": lambda: quadro.click("[data-tipo=cortar]"),
            "o mesmo tipo": lambda: quadro.click("[data-tipo=nota]"),
            "mais uma frase": lambda: quadro.click("#mais"),
            "anotar a cena": lambda: quadro.evaluate("R.escolha.cena(R.dados.cenas[1])"),
            "esc": lambda: quadro.press("#escrito", "Escape"),
            "lista": lambda: quadro.click("#notas textarea >> nth=0"),
        }
        for saida, sair in saidas.items():
            with self.subTest(saida=saida):
                self.comecar_a_escrever(quadro, "nota", f"texto {saida}")
                sair()
                achadas = quadro.evaluate("t => R.notas.todas().filter((n) => n.texto === t).map((n) => [n.tipo, n.pedacos.map((p) => p.texto).join(' ')])", f"texto {saida}")
                self.assertEqual(achadas, [["nota", "this kettle. It whistles"]])
                quadro.evaluate("R.escolha.fechar()")

    def test_o_texto_na_caixa_volta_ao_recarregar_e_ao_fechar_na_mesma_hora(self):
        pagina, quadro = self.abrir()
        self.comecar_a_escrever(quadro, "nota", "pela metade")
        pagina.reload()
        quadro = self.quadro(pagina)
        quadro.wait_for_function("R.notas.todas().some((n) => n.texto === 'pela metade')")
        self.assertEqual(quadro.input_value("#notas textarea"), "pela metade")
        self.comecar_a_escrever(quadro, "diria", "do meu jeito")
        pagina.close(run_before_unload=True)
        _, quadro = self.abrir()
        quadro.wait_for_function("R.notas.todas().some((n) => n.texto === 'do meu jeito')")
        self.assertEqual(quadro.evaluate("R.notas.todas().length"), 2)

    def test_caixa_vazia_ou_igual_ao_roteiro_nao_vira_nota(self):
        _, quadro = self.abrir()
        self.comecar_a_escrever(quadro, "nota", "x")
        quadro.press("#escrito", "Backspace")
        quadro.press("#escrito", "Enter")
        quadro.evaluate(ARRASTAR, [0, 8, 1, 11])
        quadro.click("[data-tipo=diria]")
        quadro.press("#escrito", "Enter")
        self.assertEqual(quadro.evaluate("R.notas.todas().length"), 0)

    def test_teclado_editar_apagar_desfazer_e_ir_ao_trecho(self):
        _, quadro = self.abrir()
        quadro.click("#progresso")
        quadro.locator("body").press("ArrowDown")
        quadro.locator("body").press("Shift+ArrowDown")
        quadro.locator("body").press("1")
        self.assertEqual(quadro.evaluate("R.notas.todas()[0].pedacos.length"), 2)
        quadro.fill("#notas textarea", "robô")
        self.assertEqual(quadro.evaluate("R.notas.todas()[0].texto"), "robô")
        quadro.click("#notas .apagar")
        self.assertEqual(quadro.evaluate("R.notas.todas().length"), 0)
        quadro.click("#desfazer")
        quadro.evaluate("scrollTo(0, 9999)")
        quadro.click("#notas .trecho")
        self.assertTrue(quadro.evaluate("(() => { const c = R.unidade('the-kettle/2.en').getBoundingClientRect(); return c.top > 0 && c.bottom < innerHeight; })()"))
        quadro.locator("body").press("p")
        self.assertFalse(quadro.is_visible(".fala [lang=pt-BR]"))

    def test_toque_no_celular_escolhe_a_frase_e_o_menu_nao_a_cobre(self):
        _, quadro = self.abrir(TELAS[2])
        quadro.tap(".fala .un[lang=en] >> nth=2")
        quadro.wait_for_selector("#menu:not([hidden])")
        quadro.tap("#mais")
        self.assertEqual(quadro.evaluate("R.escolha.atual().pedacos.length"), 2)
        self.assertTrue(quadro.evaluate("R.faixaDe(R.escolha.atual().pedacos.at(-1)).getBoundingClientRect().bottom <= document.getElementById('menu').getBoundingClientRect().top"))
        quadro.tap("[data-tipo=nao-entendi]")
        self.assertEqual(quadro.inner_text("#abrir-painel"), "1 nota")

    def test_a_rodada_seguinte_mostra_a_resposta_e_recolhe_o_que_nao_mudou(self):
        antes = self.pasta / "v1.md"
        antes.write_text(V1, encoding="utf-8")
        self.roteiro.write_text(V2, encoding="utf-8")
        notas, feitos = self.pasta / "notas.json", self.pasta / "feitos.json"
        nota = {"n": 1, "tipo": "ia", "cena": "the-kettle", "titulo": "The kettle", "trecho": "It whistles", "texto": "", "pedacos": [{"texto": "It whistles"}]}
        notas.write_text(json.dumps({"notas": [nota], "aprovadas": ["the-timer"]}), encoding="utf-8")
        feitos.write_text(json.dumps({"1": "Troquei a frase."}), encoding="utf-8")
        self.gerar(antes=antes, resposta=(notas, feitos))
        pagina, quadro = self.abrir()
        self.assertIn("Troquei a frase.", quadro.inner_text("#cena-the-kettle .pedidos"))
        self.assertEqual(quadro.inner_text("#cena-the-kettle .velha"), "It whistles when the water is ready.")
        self.assertFalse(quadro.is_visible("#cena-the-timer .corpo"))
        self.assertIn("Aprovada", quadro.inner_text("#cena-the-timer .aprovar"))
        self.assertEqual(comparar.limpo(quadro.inner_text("#progresso"))[:12], "1 de 3 cenas")
        self.assertFalse(quadro.is_visible(".antes p"))
        pagina.wait_for_selector("text=Checking layout", state="hidden")
        pagina.wait_for_timeout(1500)
        sessoes = json.loads((self.pasta / "estado" / "state.json").read_text(encoding="utf-8"))["sessions"].values()
        self.assertEqual([aviso["selector"] for sessao in sessoes for aviso in sessao.get("layout_warnings") or []], [])


if __name__ == "__main__":
    unittest.main()
