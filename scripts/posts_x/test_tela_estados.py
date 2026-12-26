from datetime import timedelta
from unittest import mock

from scripts.posts_x import app, marcas_do_robo, revisar, robo_pc, test_tela_pagina
from scripts.posts_x.test_tela_pagina import TEXTOS

LARGO = {"viewport": {"width": 1440, "height": 900}}
COMECOS = [
    {"text": "A thread about my home agents.", "sentido": "direto"},
    {"text": "My home agents argued all night.", "sentido": "cena"},
    {"text": "I run eleven agents at home.", "sentido": "número"},
]

ATRASADO = """() => {
  window.atrasados = 0;
  const alvo = document.querySelector('#app');
  const olho = new MutationObserver(() => {
    if (alvo.inert) return;
    olho.disconnect();
    for (const antes of [30, 0]) {
      const toque = new MouseEvent('click', { bubbles: true, cancelable: true });
      Object.defineProperty(toque, 'timeStamp', { value: performance.now() - antes });
      document.querySelector('.mando [data-a="recusar"]').dispatchEvent(toque);
      window.atrasados += 1;
    }
  });
  olho.observe(alvo, { attributes: true, attributeFilter: ['inert'] });
}"""


class Estados(test_tela_pagina.Tela):
    def com_robo(self, falta=""):
        pasta = self.pasta / robo_pc.SIMULADO
        (pasta / "postar.py").write_text("", encoding="utf-8")
        (pasta / "partes.py").write_text('print("selo-do-robo []")\n', encoding="utf-8")
        (pasta / "sonda.txt").write_text(falta, encoding="utf-8")
        self.lembrar("site")

    def com_comecos(self, quantos):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["opcoes"]["textos"] = COMECOS[:quantos]
        revisar.gravar(self.pasta, dados)

    def comentarios(self, numero="a"):
        post = next(p for p in revisar.ler(self.pasta)["posts"] if p["id"] == numero)
        return [(c["alvo"], c["comentario"]) for c in post["comentarios"]]

    def test_vazio_diz_o_que_falta_e_pede_tres_posts(self):
        dados = revisar.ler(self.pasta)
        dados["posts"] = []
        revisar.gravar(self.pasta, dados)
        self.abrir()
        self.ve("h1", "Nada para decidir")
        self.ve(".acabou", "Faltam posts para 7 dias")
        self.cabe("40-vazio")
        self.tocar("novos")
        self.aviso("Pedido feito ao agente")

    def test_saindo_pelo_robo_nao_deixa_repetir(self):
        self.com_robo()
        with mock.patch.object(robo_pc, "lancar", lambda *_: True):
            self.pedir("agora", caminho="site")
            self.abrir()
            self.ve(".ordem", "Saindo agora, pelo Robô")
            self.ve(".recado", robo_pc.LARGUE)
            self.assertEqual(self.pagina.locator('.mando [data-a="marcar"], .mando [data-a="agora"]').count(), 0)
            self.cabe("41-saindo")

    def test_robo_em_duvida_trava_e_manda_conferir(self):
        self.com_robo()
        with mock.patch.object(robo_pc, "lancar", lambda *_: True):
            self.pedir("agora", caminho="site")
        robo_pc._anotar(self.pasta, "a", fase="duvida", motivo="não vi o post no perfil")
        self.abrir()
        self.ve(".ordem", "Não sei se saiu")
        self.ve(".mando .principal", "Abrir o X")
        self.ve(".recado", "não repita")
        self.cabe("42-nao-sei-robo")
        self.abrir_o("b")
        self.ve(".faixa.parada", "Fila travada")
        self.cabe("42-fila-travada")

    def test_api_em_duvida_oferece_conferir(self):
        self.lembrar("api")
        self.x.falhas["post"] = ["cai_depois"]
        self.pedir("agora", caminho="api")
        self.abrir()
        self.ve(".ordem", "Não sei se saiu")
        self.ve(".mando .principal", "Conferir no X")
        self.cabe("43-nao-sei-api")

    def test_falhou_mostra_o_motivo_e_tenta_de_novo(self):
        self.lembrar("api")
        self.x.falhas["post"] = [(403, "not allowed")]
        self.pedir("agora", caminho="api")
        self.abrir()
        self.ve(".recado.ruim", "Não saiu")
        self.ve(".mando .principal", "Tentar de novo")
        self.cabe("44-falhou")

    def test_pc_fora_do_ar_avisa_no_post_marcado(self):
        self.com_robo("o seu PC está bloqueado")
        quando = app.marcar.agora_no_fuso(self.pasta) + timedelta(minutes=10)
        self.pedir("agendar", caminho="site", dia=f"{quando:%Y-%m-%d}", hora=f"{quando:%H:%M}")
        robo_pc._anotar(self.pasta, "a", falta="o seu PC está bloqueado")
        self.abrir()
        self.abrir_o("a")
        self.ve(".ordem", "Marcado para")
        self.ve(".papel", "PC ligado e desbloqueado nessa hora")
        self.ve(".papel", "Agora falta: o seu PC está bloqueado")
        self.cabe("45-pc-fora")

    def test_robo_que_desistiu_volta_para_decidir_com_o_motivo(self):
        self.com_robo()
        with mock.patch.object(robo_pc, "lancar", lambda *_: True):
            self.pedir("agora", caminho="site")
        robo_pc._anotar(self.pasta, "a", fase="nao_saiu", motivo="o PC não ficou parado em 10 minutos")
        self.abrir()
        self.ve(".recado.ruim", "Não saiu, porque o PC não ficou parado")
        self.cabe("46-robo-nao-saiu")

    def test_robo_com_hora_reserva_e_cancela(self):
        self.com_robo()
        self.abrir()
        self.ve(".ordem", "pelo Robô")
        self.tocar("marcar")
        self.aviso("Reservado")
        self.assertEqual(marcas_do_robo.ler(self.pasta)["a"]["fase"], "marcado")
        self.abrir_o("a")
        self.cabe("47-reservado")
        self.tocar("tirar")
        self.aviso("Fora da agenda")
        self.assertEqual(marcas_do_robo.ler(self.pasta), {})

    def dois_toques(self, seletor):
        caixa = self.pagina.locator(seletor).bounding_box()
        x, y = caixa["x"] + caixa["width"] / 2, caixa["y"] + caixa["height"] / 2
        self.pagina.mouse.click(x, y)
        self.pagina.mouse.click(x, y, delay=30)
        self.pagina.wait_for_timeout(150)
        self.pagina.mouse.click(x, y)

    def test_toque_duplo_marca_um_so(self):
        self.lembrar("api")
        self.abrir()
        self.dois_toques('.mando [data-a="marcar"]')
        self.aviso("Marcado: sai")
        self.pagina.wait_for_timeout(700)
        self.assertEqual([self.estado_na_fila(n) for n in "abcd"], ["marcado", None, None, None])

    def test_toque_duplo_em_agora_nao_posta_duas_vezes(self):
        self.lembrar("api")
        self.abrir()
        self.tocar("quando")
        self.tocar("usarAgora")
        self.pagina.wait_for_timeout(500)
        self.dois_toques('.mando [data-a="agora"]')
        self.pagina.wait_for_timeout(7000)
        self.assertLessEqual(len(self.x.no_ar), 1)

    def test_toque_duplo_em_recusar_recusa_um_so(self):
        self.abrir()
        self.dois_toques('.mando [data-a="recusar"]')
        self.aviso("Recusado")
        self.pagina.wait_for_timeout(700)
        self.assertEqual([p["id"] for p in app.dados(self.pasta)["recusados"]], ["a"])

    def test_toque_dado_com_a_tela_presa_nao_vale_no_post_seguinte(self):
        self.abrir()
        self.pagina.evaluate(ATRASADO)
        self.tocar("recusar")
        self.pagina.wait_for_function("window.atrasados === 2")
        self.pagina.wait_for_timeout(700)
        self.assertEqual([p["id"] for p in app.dados(self.pasta)["recusados"]], ["a"])
        self.tocar("recusar")
        self.aviso("Recusado")
        self.pagina.wait_for_timeout(500)
        self.assertEqual([p["id"] for p in app.dados(self.pasta)["recusados"]], ["a", "b"])

    def test_pagina_velha_nao_marca_o_que_ja_foi_recusado(self):
        self.lembrar("api")
        self.abrir()
        self.pedir("recusar")
        self.tocar("marcar")
        self.pagina.wait_for_selector("#aviso:not([hidden])")
        self.assertIsNone(self.estado_na_fila())

    def test_troca_de_comeco_com_dois_e_com_tres(self):
        self.lembrar("api")
        for quantos in (2, 3):
            self.com_comecos(quantos)
            self.abrir()
            self.ve(".ordem", f"começo 1 de {quantos}")
            self.tocar("comecos")
            self.assertEqual(self.pagina.locator(".comecos section").count(), quantos)
            self.foto(f"48-comecos-{quantos}")
            self.tocar("fechar", " >> nth=0")
        self.tocar("comecos")
        self.tocar("usarComeco", '[data-n="2"]')
        self.aviso("Ficou o começo 3")
        self.ve(".papel", COMECOS[2]["text"])
        self.ve(".ordem", "começo 3 de 3")
        self.assertEqual(self.dados()["partes"][0]["texto"], COMECOS[2]["text"])

    def test_notas_se_juntam_e_vao_num_toque(self):
        self.lembrar("api")
        self.abrir()
        self.tocar("anotar", ".linha")
        self.foto("49-anotar")
        self.tocar("notaPronta", ':text-is("Gancho fraco")')
        self.ve(".mando .principal", "Mandar 1 nota e refazer")
        self.assertEqual(self.comentarios(), [])
        self.pagina.locator(".papel .foto").click(position={"x": 30, "y": 20})
        self.pagina.fill("#escrever textarea", "tira esta faixa")
        self.pagina.click("#escrever .principal")
        self.ve(".mando .principal", "Mandar 2 notas e refazer")
        self.cabe("50-duas-notas")
        self.pagina.reload()
        self.ve(".mando .principal", "Mandar 2 notas e refazer")
        self.tocar("mandarNotas")
        self.aviso("2 notas mandadas")
        self.assertEqual(self.comentarios(), [("texto", "Gancho fraco"), ("imagem", "tira esta faixa")])
        self.assertEqual(self.dados()["estado"], "mudando")
        self.abrir_o("a")
        self.ve(".ordem", "Sendo refeito")
        self.cabe("51-sendo-refeito")

    def test_apagar_as_notas_tem_volta(self):
        self.abrir()
        self.tocar("anotar", ".linha")
        self.tocar("notaPronta", ' >> nth=0')
        self.tocar("limparNotas")
        self.aviso("Nota apagada")
        self.tocar("desfazer")
        self.ve(".mando .principal", "Mandar 1 nota e refazer")

    def test_depois_passa_ao_proximo_sem_decidir(self):
        self.abrir()
        self.tocar("depois")
        self.ve(".papel", TEXTOS["b"].split("\n")[0])
        self.assertEqual(len(app.dados(self.pasta)["recusados"]), 0)

    def test_mudar_eu_mesmo_guarda_versao_nova(self):
        self.abrir()
        self.pagina.click('.saidas [data-a="anotar"]')
        self.tocar("editar")
        self.pagina.fill('#folha textarea[data-parte="0"]', "Typed by hand.")
        self.foto("52-mudar-eu-mesmo")
        self.tocar("salvar")
        self.aviso("Versão nova guardada")
        self.ve(".papel", "Typed by hand.")

    def test_lista_traz_de_volta_o_recusado(self):
        self.pedir("recusar")
        self.marcar_para("b", 24)
        self.abrir()
        self.tocar("lista")
        self.ve(".lista", "Recusado 1")
        self.foto("53-lista")
        self.tocar("trazer")
        self.aviso("De volta para decidir")
        self.assertEqual(app.dados(self.pasta)["recusados"], [])


class EstadosNoPC(Estados):
    APARELHO = LARGO
