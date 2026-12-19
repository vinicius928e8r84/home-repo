import os

from scripts.test_crew_uma_revisao import Base, argumentos

ROTAS = ("fazer", "trava", "nota", "prototipo", "grill", "wayfinder")


def refusa(caso, modulo, tipo="implement", **campos):
    with caso.assertRaises(caso.crew.Fail) as caught:
        modulo.conferir(argumentos(**campos), "t-job", tipo)
    return str(caught.exception)


def cenario_exige_a_triagem(caso, modulo):
    texto = refusa(caso, modulo)
    for rota in ROTAS:
        caso.assertIn(rota, texto)
    refusa(caso, modulo, "prototype")
    refusa(caso, modulo, "research", etapa="fix")
    caso.assertIsNone(modulo.conferir(argumentos(), "t-job", "research"))


def cenario_rota_invalida(caso, modulo):
    for texto in ("talvez: sei lá", "fazer", "fazer:", "fazer:   ", ": porque"):
        refusa(caso, modulo, triagem=texto)
    caso.assertIsNone(modulo.conferir(argumentos(triagem="Protótipo: é gosto do dono"), "t-job", "implement"))


def cenario_nao_nao_abre(caso, modulo):
    parada = modulo.conferir(argumentos(triagem="nao: overengineering para um caso só"), "t-job", "implement")
    caso.assertFalse(parada["aberto"])
    caso.assertIsNone(modulo.conferir(argumentos(triagem="fazer: vale para todos os vídeos"), "t-job", "implement"))


def cenario_guarda_no_livro(caso, modulo):
    modulo.conferir(argumentos(triagem="trava: o código pega e o alarme falso é raro"), "t-job", "implement")
    caso.assertEqual(modulo.crew.module("crew_uma_revisao").ler_livro()["tarefa:t-job"]["triagem"]["rota"], "trava")


MUTANTES = {
    "sem_triagem": ("    if not exige(a, tipo):\n        return None", "    if True:\n        return None", cenario_exige_a_triagem),
    "fix_por_etapa_sem_triagem": ('or getattr(a, "etapa", None) == "fix"', "or False", cenario_exige_a_triagem),
    "rota_qualquer": ('if rota not in (*ROTAS, "nao"):', "if False:", cenario_rota_invalida),
    "nao_abre_worker": ('    if rota == "nao":', "    if False:", cenario_nao_nao_abre),
    "nao_guarda": ("    if not dry:\n        registrar(nome, rota, motivo)", "    if False:\n        registrar(nome, rota, motivo)", cenario_guarda_no_livro),
}


class TriagemDoPedido(Base):
    def setUp(self):
        super().setUp()
        self.triagem = self.crew.module("crew_triagem_pedido")
        self.triagem.conferir = self.triagem.conferir_original

    def test_implement_sem_triagem_e_recusado_com_a_lista_de_rotas(self):
        for tipo in ("implement", None):
            with self.subTest(tipo), self.assertRaises(self.crew.Fail) as caught:
                self.spawn("job", "do it", tipo)
            self.assertEqual(caught.exception.step, "triagem")
            for rota in (*ROTAS, "nao"):
                self.assertIn(rota, str(caught.exception))
        self.assertEqual(self.herdr.launched, {})

    def test_com_rota_valida_o_worker_abre_e_a_rota_vai_para_o_brief_e_o_livro(self):
        resposta = self.spawn("job", "do it", "implement", triagem="Protótipo: é gosto do dono, vira voto")
        with open(resposta["brief"], encoding="utf-8") as f:
            self.assertIn("Rota: prototipo. Motivo: é gosto do dono, vira voto", f.read())
        self.assertEqual(self.livro()["tarefa:t-job"]["triagem"]["rota"], "prototipo")

    def test_nao_registra_o_motivo_e_nao_abre_worker(self):
        resposta = self.spawn("job", "do it", "implement", triagem="nao: overengineering")
        self.assertFalse(resposta["aberto"])
        self.assertEqual(self.livro()["tarefa:t-job"]["triagem"], {**self.livro()["tarefa:t-job"]["triagem"], "rota": "nao", "motivo": "overengineering"})
        self.assertEqual(self.herdr.launched, {})
        self.assertFalse(os.path.exists(os.path.join(self.state, "t-job")))

    def test_outros_tipos_nao_precisam_de_triagem(self):
        for indice, tipo in enumerate(("research", "plan", "review", "merge")):
            with self.subTest(tipo):
                self.assertIsNone(self.triagem.conferir(argumentos(), "t-job%d" % indice, tipo))

    def test_fix_por_etapa_tambem_exige(self):
        with self.assertRaises(self.crew.Fail):
            self.spawn("fix-1", "Conserte a PR #5", "research", etapa="fix", pr="5")

    def test_dry_run_nao_grava_e_a_fila_reabre_sem_repetir(self):
        self.triagem.conferir(argumentos(dry_run=True, triagem="fazer: comum"), "t-job", "implement")
        self.assertFalse(os.path.exists(os.path.join(self.state, "_revisoes.json")))
        self.triagem.conferir(argumentos(triagem="fazer: comum"), "t-job", "implement")
        self.assertIsNone(self.triagem.conferir(argumentos(da_fila=True), "t-job", "implement"))
        with self.assertRaises(self.crew.Fail):
            self.triagem.conferir(argumentos(da_fila=True), "t-outro", "implement")

    def test_o_original_cumpre_cada_cenario(self):
        for nome, (_, _, cenario) in MUTANTES.items():
            with self.subTest(nome):
                self.setUp()
                cenario(self, self.triagem)

    def test_cada_mutante_morre_no_seu_cenario(self):
        for nome, (antes, depois, cenario) in MUTANTES.items():
            with self.subTest(nome):
                self.setUp()
                mutado = self.carregar([(antes, depois)], "crew_triagem_pedido.py")
                with self.assertRaises((AssertionError, KeyError, TypeError, self.crew.Fail)):
                    cenario(self, mutado)


if __name__ == "__main__":
    import unittest
    unittest.main()
