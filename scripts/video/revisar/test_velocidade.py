import unittest

from scripts.video.revisar.test_navegador import ComNavegador


class VelocidadeNaPagina(ComNavegador):
    def ritmo(self, video="video-new"):
        return self.pagina.evaluate(f"(() => {{ const v = document.getElementById('{video}'); return [v.playbackRate, v.preservesPitch]; }})()")

    def test_as_cinco_velocidades_pelo_botao_e_pelas_teclas(self):
        self.assertEqual(self.pagina.inner_text("#velocidade"), "1x")
        self.pagina.click("#velocidade")
        self.assertEqual(self.pagina.locator("#velocidades button").all_inner_texts(), ["1x", "1.25x", "1.5x", "1.75x", "2x"])
        self.pagina.click("[data-velocidade='2']")
        self.assertFalse(self.pagina.locator("#velocidades").is_visible())
        self.assertEqual((self.pagina.inner_text("#velocidade"), self.ritmo()), ("2x", [2, True]))
        self.pagina.keyboard.press(">")
        self.assertEqual(self.ritmo(), [2, True])
        self.pagina.keyboard.press("<")
        self.assertEqual((self.pagina.inner_text("#velocidade"), self.ritmo()), ("1.75x", [1.75, True]))

    def test_a_velocidade_fica_ao_pausar_pular_trocar_de_versao_clicar_na_nota_e_recarregar(self):
        self.digitar_nota("no comeco")
        self.pagina.keyboard.press("Enter")
        for _ in range(4):
            self.pagina.keyboard.press(">")
        self.pagina.keyboard.press("Space")
        inicio = self.pagina.evaluate("[performance.now() / 1000, R.player.agora()]")
        self.pagina.wait_for_timeout(1000)
        fim = self.pagina.evaluate("[performance.now() / 1000, R.player.agora()]")
        self.assertGreater((fim[1] - inicio[1]) / (fim[0] - inicio[0]), 1.6)
        self.pagina.keyboard.press("n")
        self.assertAlmostEqual(self.pagina.evaluate("R.editor.rascunho().t"), self.pagina.evaluate("document.getElementById('video-new').currentTime"), places=2)
        self.pagina.keyboard.press("Escape")
        self.pagina.keyboard.press("ArrowLeft")
        self.pagina.click("#lista .nota")
        self.assertEqual((self.ritmo(), self.ritmo("video-old")), ([2, True], [2, True]))
        self.pagina.reload()
        self.pagina.wait_for_function("document.getElementById('video-new').readyState >= 2")
        self.assertEqual((self.pagina.inner_text("#velocidade"), self.ritmo()), ("2x", [2, True]))
        self.assertEqual(len(self.guardadas()), 1)

    def test_no_celular_a_velocidade_e_a_tela_cheia_cabem_e_funcionam(self):
        contexto = self.navegador.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True)
        self.addCleanup(contexto.close)
        pagina = contexto.new_page()
        pagina.set_default_timeout(4000)
        pagina.goto(self.url)
        for alvo in ("#velocidade", "[data-velocidade='1.5']", "#tela-cheia"):
            pagina.tap(alvo)
        pagina.wait_for_function("document.fullscreenElement !== null && document.querySelector('.app.grande')")
        self.assertEqual(pagina.inner_text("#velocidade"), "1.5x")
        self.assertEqual(pagina.evaluate("document.getElementById('tela').offsetWidth"), pagina.evaluate("innerWidth"))
        for alvo in ("#velocidade", "#tela-cheia", "#nova"):
            caixa = pagina.locator(alvo).bounding_box()
            self.assertLessEqual(caixa["x"] + caixa["width"], 390)


if __name__ == "__main__":
    unittest.main()
