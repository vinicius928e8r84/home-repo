from scripts.posts_x import revisar, test_tela_pagina, toque

TELAS = ((1366, 768), (1440, 900), (1920, 1080))
CURTO = "Short one."
COMPRIDO = "\n\n".join(f"Line {n} of a long post about my agents." for n in range(1, 7))
CAIXAS = """() => [...document.querySelectorAll('.mando button')].map(b => {
  const r = b.getBoundingClientRect();
  return [b.dataset.a ?? b.className, r.x, r.y, r.width, r.height].map(v => (typeof v === 'number' ? Math.round(v) : v));
})"""
IMAGEM = """() => {
  const i = document.querySelector('.papel img').getBoundingClientRect(), p = document.querySelector('.papel').getBoundingClientRect();
  return { inteira: i.top >= p.top && i.bottom <= p.bottom + 1, altura: Math.round(i.height) };
}"""


class PainelNoPC(test_tela_pagina.Tela):
    APARELHO = test_tela_pagina.PC

    def formatos(self):
        dados = revisar.ler(self.pasta)
        imagem = dados["posts"][0]["versoes"][-1]["imagem"]
        casos = {"curto-sem": (CURTO, ""), "curto-com": (CURTO + " Pic.", imagem), "longo-sem": (COMPRIDO, ""), "longo-com": (COMPRIDO + " Pic.", imagem)}
        dados["posts"] = dados["posts"][:1]
        for numero, (texto, dela) in casos.items():
            versao = {"n": 1, "texto": texto, "imagem": dela, "mudou": "mais curto", "checado": True}
            novo = {"id": numero, "titulo": numero, "estado": "para revisar", "versoes": [versao], "comentarios": []}
            dados["posts"].append(novo | {"opcoes": {"textos": [], "imagens": []}})
        dados["posts"].pop(0)
        revisar.gravar(self.pasta, dados)
        return list(casos)

    def test_botoes_no_mesmo_lugar_e_tamanho_em_qualquer_post(self):
        self.lembrar("api")
        formatos = self.formatos()
        self.abrir()
        for largura, altura in TELAS:
            self.pagina.set_viewport_size({"width": largura, "height": altura})
            medidas = {}
            for numero in formatos:
                self.abrir_o(numero)
                self.pagina.wait_for_timeout(300)
                self.cabe(f"30-{numero}-{largura}")
                medidas[numero] = self.pagina.evaluate(CAIXAS)
            self.assertEqual(len(medidas["curto-sem"]), 6)
            for numero in formatos:
                self.assertEqual(medidas[numero], medidas["curto-sem"], (largura, numero))

    def test_imagem_inteira_a_vista_sem_rolar(self):
        self.formatos()
        self.abrir()
        for largura, altura in TELAS:
            self.pagina.set_viewport_size({"width": largura, "height": altura})
            for numero in ("curto-com", "longo-com"):
                self.abrir_o(numero)
                self.pagina.wait_for_timeout(300)
                medida = self.pagina.evaluate(IMAGEM)
                self.assertTrue(medida["inteira"] and medida["altura"] >= 199, (largura, numero, medida))

    def test_setas_do_teclado_trocam_de_post_e_nao_atrapalham_a_escrita(self):
        self.formatos()
        self.abrir()
        self.ve(".papel", CURTO)
        self.pagina.keyboard.press("ArrowRight")
        self.ve(".papel", CURTO + " Pic.")
        self.pagina.keyboard.press("ArrowLeft")
        self.pagina.wait_for_function("!document.querySelector('.papel').textContent.includes('Pic.')")
        self.pagina.click('.saidas [data-a="anotar"]')
        self.pagina.click("#escrever textarea")
        self.pagina.keyboard.press("ArrowRight")
        self.assertNotIn("Pic.", self.pagina.text_content(".papel"))

    def test_link_com_ids_mostra_so_esses_ate_ver_todos(self):
        self.formatos()
        self.pagina.goto(f"http://127.0.0.1:{self.servidor.server_port}/app/?so=longo-sem,curto-com")
        self.ve(".faixa", "2 para decidir")
        self.quantos("Faltam 2")
        self.cabe("31-so-deste-link")
        self.tocar("verTodos")
        self.quantos("Faltam 4")
        self.assertNotIn("so=", self.pagina.url)

    def test_o_toque_diz_que_envia_so_este_post(self):
        self.lembrar("api")
        self.abrir()
        self.tocar("quando")
        self.ve("#folha", toque.SO_ESTE)
        self.tocar("usarAgora")
        self.tocar("agora")
        self.ve(".contagem", toque.SO_ESTE)
        self.foto("32-contagem")
        self.tocar("fechar")
        self.assertEqual(self.enviados(), [])

    def test_fila_mostra_todos_e_marca_o_aberto(self):
        self.formatos()
        self.abrir()
        self.abrir_o("longo-sem")
        self.tocar("lista")
        self.assertEqual(self.pagina.locator('.lista [data-a="focar"]').count(), 4)
        self.ve('.lista [aria-current="true"]', "Line 1")
