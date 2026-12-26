import unittest

from scripts.posts_x import test_tela_pagina


class SemInternet(test_tela_pagina.Tela):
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
        self.pagina.evaluate("navigator.serviceWorker.ready.then(() => null)")
        porta = self.servidor.server_port
        self.desligar()
        self.tocar("marcar")
        self.aviso("Guardado aqui")
        self.versao(texto="Another text that he never read.")
        self.ligar(porta)
        self.pagina.evaluate("dispatchEvent(new Event('online'))")
        self.aviso("Não consegui marcar")
        self.assertIsNone(self.estado_na_fila())

    def test_internet_que_volta_no_meio_da_tentativa_manda_o_guardado(self):
        self.lembrar("api")
        self.abrir()
        self.pagina.evaluate(
            """() => {
              const [rede, vezes] = [window.fetch, { n: 0 }];
              window.fetch = (url, opcoes) => {
                if (url !== 'agendar') return rede(url, opcoes);
                vezes.n += 1;
                if (vezes.n === 1) return Promise.reject(new TypeError('sem rede'));
                if (vezes.n > 2) return rede(url, opcoes);
                return new Promise((_, falhar) => { window.cair = () => falhar(new TypeError('sem rede')); });
              };
            }"""
        )
        self.tocar("marcar")
        self.pagina.wait_for_function("Boolean(window.cair)")
        self.pagina.evaluate("() => { dispatchEvent(new Event('online')); window.cair(); }")
        self.pagina.wait_for_function("JSON.parse(localStorage.getItem('um-por-vez:fila')).length === 0")
        self.assertEqual(self.estado_na_fila(), "marcado")


if __name__ == "__main__":
    unittest.main()
