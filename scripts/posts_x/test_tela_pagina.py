import os
import re
import struct
import threading
import unittest
import zlib
from pathlib import Path

from scripts.posts_x import app, fila, marcar, revisar, robo_pc, toque
from scripts.posts_x.test_caminhos_e_checks import DoApp

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

FURO = '<img src=x onerror="window.furo = 1"><b>oi</b> & "aspas"'
FOTOS = os.environ.get("FOTOS_DA_TELA")
CELULAR = {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True, "device_scale_factor": 2}
PC = {"viewport": {"width": 1366, "height": 768}}
TEXTOS = {
    "b": "Three agents, one repo, zero merge conflicts.\n\nThe trick is boring: each one gets its own folder.",
    "c": "I stopped writing long prompts.\n\nOne goal, one check, one place to write the result.",
    "d": "My cheapest agent does the first pass.\n\nThe expensive one only reads what it flagged.",
}


def desenho(cor, largura=1200, altura=675):
    faixas = [bytes(cor), b"\x11\x11\x11", b"\xff\xff\xff"]
    linhas = b"".join(b"\0" + faixas[(y // 75) % 3] * largura for y in range(altura))

    def bloco(nome, dados):
        return struct.pack(">I", len(dados)) + nome + dados + struct.pack(">I", zlib.crc32(nome + dados))

    cabeca = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", cabeca) + bloco(b"IDAT", zlib.compress(linhas)) + bloco(b"IEND", b"")


@unittest.skipUnless(sync_playwright, "playwright não instalado: roda no CI")
class Tela(DoApp):
    APARELHO = CELULAR

    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.navegador = cls.playwright.webkit.launch()
        cls.addClassCleanup(cls.navegador.close)

    def setUp(self):
        super().setUp()
        (self.pasta / toque.PROVADO).unlink()
        (self.pasta / robo_pc.SIMULADO / "postar.py").unlink()
        self.encher()
        self.servidor = None
        self.ligar()
        self.addCleanup(self.desligar)
        self.contexto = self.navegador.new_context(**self.APARELHO)
        self.addCleanup(self.contexto.close)
        self.erros = []
        self.contexto.on("weberror", lambda erro: self.erros.append(str(erro.error)))
        self.addCleanup(lambda: self.assertEqual(self.erros, []))
        self.pagina = self.contexto.new_page()
        self.pagina.set_default_timeout(8000)

    def encher(self):
        dados = revisar.ler(self.pasta)
        imagem = revisar.guardar_imagem(self.pasta, desenho((255, 214, 10)))
        dados["posts"][0]["versoes"][-1] = {"n": 1, "texto": "A thread about my home agents.", "imagem": imagem, "mudou": "", "checado": True}
        dados["posts"][0]["versoes"][-1]["pt"] = "Uma sequência sobre os meus agentes de casa."
        for numero, frase in TEXTOS.items():
            versao = {"n": 1, "texto": frase, "imagem": imagem if numero != "c" else "", "mudou": "", "checado": True}
            novo = {"id": numero, "titulo": numero, "estado": "para revisar", "versoes": [versao], "comentarios": []}
            dados["posts"].append(novo | {"opcoes": {"textos": [], "imagens": []}})
        revisar.gravar(self.pasta, dados)

    def ligar(self, porta=0):
        self.servidor = app.servidor(self.pasta, porta, Path(app.__file__).with_name("telas"), None)
        self.servidor.caminhos, self.servidor.avisar = self.caminhos(), lambda *_: None
        threading.Thread(target=self.servidor.serve_forever, args=(0.01,), daemon=True).start()
        return self.servidor.server_port

    def desligar(self):
        if self.servidor:
            self.servidor.shutdown()
            self.servidor.server_close()
        self.servidor = None

    def abrir(self):
        self.pagina.goto(f"http://127.0.0.1:{self.servidor.server_port}/app/")
        self.pagina.wait_for_selector(".mesa, .acabou")

    def tocar(self, acao, resto=""):
        self.pagina.click(f'[data-a="{acao}"]{resto}')

    def abrir_o(self, numero):
        self.tocar("lista")
        self.tocar("focar", f'[data-id="{numero}"]')

    def sem_aviso(self):
        self.pagina.evaluate("document.querySelector('#aviso').hidden = true")

    def quantos(self, texto):
        self.ve(".barra button", texto)

    def aviso(self, trecho):
        self.pagina.wait_for_function("t => { const a = document.querySelector('#aviso'); return !a.hidden && a.textContent.includes(t); }", arg=trecho)

    def ve(self, seletor, trecho):
        self.pagina.wait_for_function("([s, t]) => document.querySelector(s)?.textContent.includes(t)", arg=[seletor, trecho])

    def foto(self, nome):
        if FOTOS:
            Path(FOTOS).mkdir(parents=True, exist_ok=True)
            self.pagina.wait_for_timeout(350)
            self.pagina.screenshot(path=f"{FOTOS}/{nome}-{self.APARELHO['viewport']['width']}.png")

    def lembrar(self, caminho):
        self.pedir("caminho", caminho=caminho, lembrar=True)

    def estado_na_fila(self, numero="a"):
        ficha = marcar.agenda_de(fila.ler(self.pasta), numero)
        return ficha and ficha["estado"]

    def medir(self):
        self.pagina.wait_for_function("!document.querySelector('#app').inert")
        return self.pagina.evaluate(
            """async () => {
              await Promise.all(document.getAnimations().filter(a => ['chega', 'sobe'].includes(a.animationName)).map(a => a.finished.catch(() => null)));
              const L = innerWidth, A = innerHeight;
              const noDedo = b => { const r = b.getBoundingClientRect(); return document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)?.closest('button, a') === b; };
              const visiveis = [...document.querySelectorAll('.mesa button, .mesa a, .barra button, .faixa button')].filter(b => b.offsetParent && !b.closest('.papel'));
              return {
                largura: document.documentElement.scrollWidth - L,
                passa: [...document.querySelectorAll('#app *')].filter(e => e.checkVisibility() && !e.closest('summary') && e.getBoundingClientRect().right > L + 1).map(e => e.className || e.tagName),
                fora: visiveis.filter(b => { const r = b.getBoundingClientRect(); return r.left < 0 || r.right > L + 1 || r.bottom > A + 1; }).map(b => b.textContent),
                baixos: visiveis.filter(b => b.getBoundingClientRect().height + (b.closest('.ordem') ? 12 : 0) < 40).map(b => b.textContent),
                tapados: visiveis.filter(b => !b.disabled && !noDedo(b)).map(b => b.textContent),
                cortados: visiveis.filter(b => b.scrollWidth > b.clientWidth + 1).map(b => b.textContent),
              };
            }"""
        )

    def cabe(self, nome):
        self.foto(nome)
        self.assertEqual(self.medir(), {"largura": 0, "passa": [], "fora": [], "baixos": [], "cortados": [], "tapados": []}, nome)


class NoCelular(Tela):
    def test_mudar_o_tamanho_da_tela_nao_faz_a_leitura_pular(self):
        self.abrir()
        self.pagina.set_viewport_size({"width": 390, "height": 480})
        rolar = "() => { const p = document.querySelector('.papel'); p.scrollTop = 1e6; return p.scrollTop; }"
        antes = self.pagina.evaluate(rolar)
        self.assertGreater(antes, 60)
        self.pagina.evaluate("dispatchEvent(new Event('resize'))")
        self.assertEqual(self.pagina.evaluate("document.querySelector('.papel').scrollTop"), antes)

    def test_tudo_cabe_em_cada_estado(self):
        self.abrir()
        self.cabe("1-decidir-sem-caminho")
        self.tocar("caminhos")
        self.foto("2-por-onde")
        self.assertEqual(self.pagina.locator(".caminhos button").evaluate_all("bs => bs.map(b => [b.firstChild.textContent, b.disabled])"), [["API", False], ["Robô", True], ["Agente", True], ["À mão", False]])
        for caminho in ("site", "pc"):
            self.ve(f'[data-caminho="{caminho}"]', "Ainda não ligado")
        self.tocar("fechar")
        self.lembrar("api")
        self.marcar_para("b", 24)
        self.abrir()
        self.cabe("3-decidir-api")
        self.abrir_o("b")
        self.ve(".ordem", "Marcado para amanhã")
        self.cabe("4-marcado")
        self.tocar("quando")
        self.foto("5-outro-dia")
        self.tocar("fechar")
        self.tocar("anotar", ".linha")
        self.foto("6-anotar-na-frase")
        self.ve("#folha", "Isto tira o post da agenda")
        self.tocar("fechar")
        self.tocar("lista")
        self.foto("6-lista")
        self.tocar("parar")
        self.aviso("Parado")
        self.ve(".faixa", "Envio parado")
        self.foto("7-parado")
        self.sem_aviso()
        self.cabe("7-parado-sem-aviso")
        self.assertTrue((self.pasta / "PARAR").exists())

    def test_sem_caminho_pergunta_e_so_marca_depois_da_escolha(self):
        self.abrir()
        self.tocar("marcar")
        self.ve("#folha", "Por onde sai")
        self.assertIsNone(self.estado_na_fila())
        self.pagina.check("#sempre")
        self.tocar("escolherCaminho", '[data-caminho="api"]')
        self.aviso("Marcado: sai")
        self.pagina.click('.barra [data-a="lista"]', trial=True)
        self.foto("17-marcado-com-desfazer")
        self.assertEqual((self.estado_na_fila(), app.dados(self.pasta)["caminho_padrao"]), ("marcado", "api"))
        self.tocar("desfazer")
        self.aviso("Desfeito")
        self.assertIsNone(self.estado_na_fila())

    def test_postar_agora_conta_deixa_desistir_sai_uma_vez_e_confere(self):
        self.lembrar("api")
        self.abrir()
        self.tocar("quando")
        self.tocar("usarAgora")
        self.ve(".ordem", "Sai agora pela API")
        self.ve(".mando .principal", "Postar agora")
        self.assertEqual(self.x.no_ar, [])
        self.tocar("agora")
        self.ve("#folha", "Vai ao ar no X, pela API")
        self.foto("8-contagem")
        self.tocar("fechar")
        self.pagina.wait_for_timeout(5500)
        self.assertEqual(self.x.no_ar, [])
        self.tocar("agora")
        self.pagina.wait_for_selector("#folha >> text=No ar", timeout=15000)
        self.assertEqual(len(self.x.no_ar), 1)
        self.foto("9-no-ar")
        self.tocar("fechar")
        self.abrir_o("a")
        self.ve(".ordem", "Saiu hoje")
        self.cabe("9-saiu")
        self.tocar("conferir")
        self.aviso("Saiu, conferido")
        self.abrir_o("a")
        self.ve(".papel", "Saiu, conferido")
        self.foto("10-conferido")

    def test_horario_ocupado_o_botao_diz_agendar_e_nada_sai_na_hora(self):
        self.lembrar("api")
        self.pedir("agora", id="d", caminho="api")
        self.abrir()
        self.tocar("quando")
        self.assertEqual(self.pagina.locator('[data-a="usarAgora"]').count(), 0)
        self.assertRegex(self.pagina.text_content("#folha .principal"), r"O quanto antes: .+, \d\d:\d\d")
        self.foto("11-ocupado")
        self.pagina.click("#folha .principal")
        self.tocar("marcar")
        self.aviso("Marcado: sai")
        self.assertEqual((self.estado_na_fila(), len(self.x.no_ar)), ("marcado", 1))

    def test_texto_trocado_enquanto_ele_lia_nao_sai_com_o_toque_velho(self):
        self.lembrar("api")
        self.abrir()
        self.versao(texto="Another text that he never read.")
        self.tocar("marcar")
        self.aviso("o post mudou depois que a tela abriu")
        self.assertIsNone(self.estado_na_fila())
        self.ve(".papel", "Another text that he never read.")

    def test_sem_internet_abre_guarda_a_mudanca_e_manda_ao_voltar(self):
        self.lembrar("api")
        self.abrir()
        self.pagina.evaluate("navigator.serviceWorker.ready.then(() => null)")
        self.abrir()
        porta = self.servidor.server_port
        self.desligar()
        self.pagina.reload()
        self.ve(".papel", "A thread about my home agents.")
        self.ve(".faixa", "Sem internet")
        self.tocar("lista")
        self.assertTrue(self.pagina.is_disabled('[data-a="parar"]'))
        self.tocar("fechar")
        self.tocar("quando")
        self.assertTrue(self.pagina.is_disabled('[data-a="usarAgora"]'))
        self.tocar("fechar")
        self.cabe("12-sem-internet")
        self.tocar("marcar")
        self.aviso("Guardado aqui")
        self.ve(".faixa", "1 mudança guardada")
        self.assertIsNone(self.estado_na_fila())
        self.ligar(porta)
        self.pagina.reload()
        self.aviso("Confirmado pelo servidor")
        self.assertEqual(self.estado_na_fila(), "marcado")

    def test_guardado_sem_internet_nao_vale_se_o_post_mudou(self):
        self.lembrar("api")
        self.abrir()
        porta = self.servidor.server_port
        self.desligar()
        self.tocar("marcar")
        self.aviso("Guardado aqui")
        self.versao(texto="Another text that he never read.")
        self.ligar(porta)
        self.pagina.evaluate("dispatchEvent(new Event('online'))")
        self.aviso("Não consegui marcar")
        self.assertIsNone(self.estado_na_fila())

    def test_a_mao_abre_o_x_com_o_texto_e_segura_os_outros_caminhos(self):
        self.lembrar("mao")
        self.abrir()
        self.cabe("13-escolheu-a-mao")
        self.tocar("mao")
        self.ve("#folha", "Postar pelo X")
        self.foto("14-passos-a-mao")
        self.assertIn("text=A%20thread%20about", self.pagina.get_attribute(".passos a", "href"))
        self.recusa("", "agora", caminho="api")
        self.tocar("fechar")
        self.ve("h1", "Você está postando")
        self.cabe("15-voce-esta-postando")
        self.tocar("liberar")
        self.aviso("voltou para decidir")
        self.assertFalse(self.dados()["postando"])

    def test_check_que_falhou_aparece_e_trava_o_botao(self):
        self.lembrar("api")
        self.versao(texto="too long " * 40)
        self.abrir()
        self.pagina.wait_for_selector(".recado.barra")
        self.assertTrue(self.pagina.is_disabled('.mando [data-a="marcar"]'))
        self.cabe("16-check-falhou")

    def test_quase_igual_pede_outro_sim(self):
        self.lembrar("api")
        self.versao(texto=TEXTOS["b"].replace("boring", "simple"))
        self.marcar_para("b", 30)
        self.abrir()
        self.tocar("marcar")
        self.ve("#folha", "Já tem um quase igual")
        self.assertIsNone(self.estado_na_fila())
        self.tocar("ciente")
        self.aviso("Marcado: sai")
        self.assertEqual(self.estado_na_fila(), "marcado")

    def test_recusar_e_desfazer(self):
        self.abrir()
        self.tocar("recusar")
        self.aviso("Recusado")
        self.assertEqual([p["id"] for p in app.dados(self.pasta)["recusados"]], ["a"])
        self.tocar("desfazer")
        self.quantos("Faltam 4")
        self.assertEqual(app.dados(self.pasta)["recusados"], [])

    def test_pedir_mudanca_manda_ao_agente_e_tira_da_agenda(self):
        self.marcar_para("a", 24)
        self.abrir()
        self.abrir_o("a")
        self.pagina.click('.saidas [data-a="anotar"]')
        self.ve("#folha", "Isto tira o post da agenda")
        self.tocar("notaPronta", ':text-is("Mais curto")')
        self.assertEqual(self.estado_na_fila(), "marcado")
        self.pagina.click("#escrever .principal")
        self.aviso("Nota mandada ao agente. Saiu da agenda, perdeu")
        self.assertEqual((self.estado_na_fila(), self.dados()["estado"]), (None, "mudando"))

    def test_texto_com_html_aparece_como_texto(self):
        self.versao(texto=FURO, pt="uma tradução", mudou="mais curto. Em português: uma tradução")
        self.abrir()
        self.assertNotIn("tradução", self.pagina.text_content(".papel"))
        self.assertEqual(self.pagina.text_content(".papel .texto").strip(), FURO)
        self.assertIsNone(self.pagina.evaluate("window.furo ?? null"))

    def test_o_topo_e_o_mando_cabem_no_celular_estreito(self):
        self.lembrar("api")
        self.abrir()
        for largura in (390, 360, 320):
            self.pagina.set_viewport_size({"width": largura, "height": 844})
            self.cabe(f"19-estreito-{largura}")

    def test_versao_nova_diz_o_que_mudou_e_mostra_como_era(self):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["estado"] = "para revisar"
        dados["posts"][0]["versoes"].append({"n": 2, "texto": "A shorter thread.", "imagem": "", "mudou": "Mais curto" + " e mais direto" * 30})
        revisar.gravar(self.pasta, dados)
        self.abrir()
        self.quantos("Faltam 4")
        self.abrir_o("a")
        self.ve(".recado", "Mudou: Mais curto")
        self.ve(".papel", "Texto antigo, ainda sem revisão")
        altura = "document.querySelector('.recado').getBoundingClientRect().height"
        self.assertLessEqual(self.pagina.evaluate(altura), 44)
        self.cabe("18-versao-nova")
        self.pagina.click(".recado summary")
        self.assertGreater(self.pagina.evaluate(altura), 100)
        self.tocar("antes")
        self.ve("#folha", "A thread about my home agents.")

    def test_o_aprovado_abre_primeiro_mesmo_sem_revisao_do_texto(self):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["versoes"][-1]["checado"] = False
        revisar.gravar(self.pasta, dados)
        self.abrir()
        self.assertEqual(self.pagina.get_attribute(".papel", "data-rola"), "a")

    def test_texto_sem_revisao_fica_por_ultimo(self):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["estado"] = "para revisar"
        dados["posts"][0]["versoes"][-1]["checado"] = False
        revisar.gravar(self.pasta, dados)
        self.abrir()
        self.assertEqual(self.pagina.get_attribute(".papel", "data-rola"), "b")
        self.ve(".ordem .pede", "onde? Escolha")
        self.abrir_o("a")
        self.ve(".papel", "Texto antigo, ainda sem revisão")

    def test_o_que_ele_ja_aprovou_nao_aparece_como_novidade(self):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["estado"] = "aprovado"
        dados["posts"][0]["versoes"][-1]["mudou"] = "Mais curto"
        revisar.gravar(self.pasta, dados)
        self.abrir()
        self.ve(".papel", "Você já aprovou")
        self.assertNotIn("Mudou", self.pagina.text_content(".recado"))

    def test_arrastar_troca_de_post(self):
        self.abrir()
        self.pagina.evaluate(
            """() => {
              const papel = document.querySelector('.papel');
              const manda = (tipo, x, onde) => {
                const e = new Event(tipo, { bubbles: true });
                e[onde] = [{ clientX: x, clientY: 300 }];
                papel.dispatchEvent(e);
              };
              manda('touchstart', 300, 'touches');
              manda('touchend', 100, 'changedTouches');
            }"""
        )
        self.ve(".papel", "Three agents")


class NoPC(Tela):
    APARELHO = PC

    def test_tudo_cabe_em_cada_estado(self):
        self.abrir()
        self.cabe("1-decidir-sem-caminho")
        self.tocar("caminhos")
        self.foto("2-por-onde")
        self.tocar("fechar")
        self.lembrar("api")
        self.marcar_para("b", 24)
        self.abrir()
        self.cabe("3-decidir-api")
        self.abrir_o("b")
        self.cabe("4-marcado")
        self.lembrar("mao")
        self.abrir()
        self.tocar("mao")
        self.ve("#folha", "Postar pelo X")
        self.foto("14-passos-a-mao")

    def test_marcar_e_desfazer_com_um_toque(self):
        self.lembrar("api")
        self.abrir()
        antes = re.search(r"\d\d:\d\d", self.pagina.text_content('.mando [data-a="marcar"]')).group()
        self.tocar("marcar")
        self.aviso(antes)
        self.pagina.click('.barra [data-a="lista"]', trial=True)
        self.foto("17-marcado-com-desfazer")
        self.assertEqual(self.estado_na_fila(), "marcado")
        self.tocar("desfazer")
        self.aviso("Desfeito")
        self.assertIsNone(self.estado_na_fila())
