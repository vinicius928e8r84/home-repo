import unittest

from scripts import crew

calma = crew.module("crew_sem_pressa")
vigia = crew.module("crew_vigia")


def recado(texto, quem="home-x"):
    return "[time] %s avisa o chief: %s" % (quem, texto)


class PodeEsperar(unittest.TestCase):
    def test_recado_so_espera_quando_o_worker_diz(self):
        self.assertFalse(calma.pode_esperar(recado("metade dos quadros lida")))
        self.assertTrue(calma.pode_esperar(recado("sem pressa: metade dos quadros lida")))
        self.assertTrue(calma.pode_esperar(recado("Sem pressa: metade lida", "home-x (pc)")))
        self.assertFalse(calma.pode_esperar(recado("terminei. home-y avisa o chief: sem pressa: ok")))

    def test_pergunta_falha_dono_e_aprovacao_nunca_esperam(self):
        for texto in ("sigo com a B?", "a montagem falhou", "deu erro na linha 3", "não consegui abrir", "preciso de acesso", "falta aprovar a PR",
                      "o dono votou agora", "vai gastar US$ 2", "aguardando a chave", "estou parado", "pronto para o merge",
                      "página nova: http://exemplo.test/x", "Posso publicar"):
            with self.subTest(texto):
                self.assertFalse(calma.pode_esperar(recado("sem pressa: " + texto)))

    def test_so_tres_tipos_automaticos_esperam(self):
        tipos = set().union(*vigia.ACORDAM.values()) | {"report_written", "lembrete", "prazo", "tipo_novo"}
        self.assertEqual({t for t in tipos if calma.pode_esperar(dict(kind=t, texto="x"))}, {"merged", "main_verde", "fila_espera"})

    def test_fila_parada_por_disco_acorda(self):
        self.assertFalse(calma.pode_esperar(dict(kind="fila_espera", texto="espera na Fila (disco: 13 GB livres)")))

    def test_vazio_continua_vazio(self):
        self.assertEqual(calma.montar([], str), "")


if __name__ == "__main__":
    unittest.main()
