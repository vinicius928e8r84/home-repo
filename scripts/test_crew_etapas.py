import types

from scripts.test_crew_uma_revisao import Base, argumentos, registro

PR = "Conserte os achados da PR #5"
FIX = {"type": "implement", "etapa": "fix", "task": "fix-x"}


def entrada(etapa, achou=None):
    return {"etapa": etapa, "historico": [{"etapa": etapa, "worker": "t-antes", "antes": None, "at": "t", "achou": achou}]}


def guardar(caso, modulo, etapa, achou=None):
    uma = modulo.crew.module("crew_uma_revisao")
    uma.gravar_livro({"dono/test#5": entrada(etapa, achou)})


def refusa(caso, modulo, **campos):
    with caso.assertRaises(caso.crew.Fail) as caught:
        modulo.conferir(argumentos(**campos), "t-fix", campos.pop("pedido", PR))
    return str(caught.exception)


def passa(caso, modulo, **campos):
    return modulo.conferir(argumentos(**campos), "t-fix", PR)


def cenario_fix_sem_pr(caso, modulo):
    guardar(caso, modulo, "review")
    caso.assertIn("PR só", refusa(caso, modulo, **FIX, pedido="Conserte tudo"))


def cenario_fix_antes_da_revisao(caso, modulo):
    caso.assertIn("fora de ordem", refusa(caso, modulo, **FIX))
    guardar(caso, modulo, "implement")
    refusa(caso, modulo, **FIX)


def cenario_merge_sem_prova(caso, modulo):
    for etapa in ("review", "fix"):
        guardar(caso, modulo, etapa)
        caso.assertIn("prova registrada", refusa(caso, modulo, type="merge"))
    guardar(caso, modulo, "prova")
    passa(caso, modulo, type="merge")


def cenario_fix_da_prova_so_se_achou(caso, modulo):
    guardar(caso, modulo, "prova")
    caso.assertIn("merge direto", refusa(caso, modulo, **FIX))
    guardar(caso, modulo, "prova", "o render quebra no zoom")
    passa(caso, modulo, **FIX)
    caso.assertEqual(modulo.crew.module("crew_uma_revisao").ler_livro()["dono/test#5"]["etapa"], "fix-da-prova")


def cenario_depois_do_fix_da_prova_so_merge(caso, modulo):
    guardar(caso, modulo, "fix-da-prova")
    caso.assertIn("fora de ordem", refusa(caso, modulo, type="review"))
    passa(caso, modulo, type="merge")


def cenario_push_na_pr_original(caso, modulo):
    guardar(caso, modulo, "review")
    pedido = passa(caso, modulo, **FIX)
    for trecho in ("git push origin pi/ramo-da-pr", "NÃO abra PR nova", "dono/test#5"):
        caso.assertIn(trecho, pedido)


MUTANTES = {
    "merge_sem_prova": ('"review": ("fix", "prova"),', '"review": ("fix", "prova", "merge"),', cenario_merge_sem_prova),
    "fix_sem_pr": ("    if len(alvos) == 1:\n        return alvos[0]", "    if True:\n        return alvos[0] if alvos else None", cenario_fix_sem_pr),
    "fix_antes_da_revisao": ('None: ("implement", "review"),', 'None: ("implement", "review", "fix"),', cenario_fix_antes_da_revisao),
    "fix_da_prova_sem_achado": ("and not prova_achou(entrada)", "and False", cenario_fix_da_prova_so_se_achou),
    "revisao_depois_do_fix_da_prova": ('"fix-da-prova": ("fix-da-prova", "merge"),', '"fix-da-prova": ("fix-da-prova", "review", "merge"),', cenario_depois_do_fix_da_prova_so_merge),
    "sem_a_ordem_de_push": ("return pedido + instrucao_do_fix(alvo, ramo, final) if ramo else pedido", "return pedido", cenario_push_na_pr_original),
}


class EtapasDaPr(Base):
    def etapa(self, **campos):
        etapas = self.crew.module("crew_etapas")
        return etapas.comando(types.SimpleNamespace(**{"alvo": "dono/test#5", "marcar": None, "achou": None, "limpa": False, **campos}))

    def brief(self, resposta):
        with open(resposta["brief"], encoding="utf-8") as f:
            return f.read()

    def fluxo_ate(self, etapa):
        self.spawn("rev-1", "Revise a PR #5", "review")
        if etapa == "review":
            return
        self.etapa(marcar="prova", limpa=True)

    def test_o_comando_mostra_a_etapa_e_o_proximo_passo(self):
        self.assertIsNone(self.etapa()["etapa"])
        self.spawn("rev-1", "Revise a PR #5", "review")
        dito = self.etapa()
        self.assertEqual((dito["etapa"], dito["proximos"]), ("review", ["fix", "prova"]))
        self.assertEqual(self.etapa(alvo="Test#5")["pr"], "dono/test#5")

    def test_a_etapa_vem_do_github_quando_o_livro_nao_conhece_a_pr(self):
        self.gh.reviews[("dono/test", 5)] = [registro()]
        self.assertEqual(self.etapa()["etapa"], "review")

    def test_fluxo_completo_com_fix_da_prova_e_merge_direto(self):
        self.fluxo_ate("review")
        self.spawn("fix-5", PR, "implement", etapa="fix", pr="5")
        self.assertEqual(self.etapa()["etapa"], "fix")
        self.etapa(marcar="prova", achou="o render quebra")
        self.spawn("fix-5b", PR, "implement", etapa="fix", pr="#5")
        self.assertEqual(self.etapa()["etapa"], "fix-da-prova")
        with self.assertRaises(self.crew.Fail):
            self.etapa(marcar="prova", limpa=True)
        self.spawn("merge-5", "Mescle a PR #5", "merge")
        self.assertEqual(self.etapa()["etapa"], "merge")

    def test_a_prova_pede_o_resultado(self):
        self.fluxo_ate("review")
        with self.assertRaises(self.crew.Fail) as caught:
            self.etapa(marcar="prova")
        self.assertIn("--achou", str(caught.exception))

    def test_fix_pelo_nome_com_pr_revisada_e_tratado_como_fix(self):
        self.fluxo_ate("review")
        resposta = self.spawn("fix287", PR, "implement")
        self.assertIn("NÃO abra PR nova", self.brief(resposta))
        self.assertEqual(self.etapa()["etapa"], "fix")

    def test_tarefa_chamada_fix_que_cita_pr_sem_etapa_e_tarefa_comum(self):
        resposta = self.spawn("fix-vigia", "Conserte o vigia como na PR #5", "implement")
        self.assertNotIn("NÃO abra PR nova", self.brief(resposta))
        self.assertIsNone(self.etapa()["etapa"])

    def test_spawn_que_falha_devolve_a_etapa(self):
        self.fluxo_ate("review")
        self.crew.module("crew_retomada").abrir_painel = lambda *a, **k: (_ for _ in ()).throw(self.crew.Fail("agent", "sem painel"))
        with self.assertRaises(self.crew.Fail):
            self.spawn("fix-5", PR, "implement", etapa="fix", pr="5")
        self.assertEqual(self.etapa()["etapa"], "review")

    def test_fila_nao_repete_o_aviso_nem_recusa(self):
        self.fluxo_ate("review")
        etapas = self.crew.module("crew_etapas")
        a = argumentos(**FIX)
        primeiro = etapas.conferir(a, "t-fix", PR)
        self.assertIn("NÃO abra PR nova", primeiro)
        self.assertEqual(etapas.conferir(argumentos(da_fila=True, **FIX), "t-fix", primeiro), primeiro)

    def test_dry_run_nao_avanca(self):
        self.fluxo_ate("review")
        self.crew.module("crew_etapas").conferir(argumentos(dry_run=True, **FIX), "t-fix", PR)
        self.assertEqual(self.etapa()["etapa"], "review")

    def test_marcar_so_em_ordem(self):
        for marcar, extra in (("prova", {"limpa": True}), ("merge", {})):
            with self.subTest(marcar), self.assertRaises(self.crew.Fail):
                self.etapa(marcar=marcar, **extra)


class CenariosDosRecusas(Base):
    def test_o_original_cumpre_cada_cenario(self):
        for nome, (_, _, cenario) in MUTANTES.items():
            with self.subTest(nome):
                self.setUp()
                self.gh = self.mod.chamar_gh
                cenario(self, self.crew.module("crew_etapas"))

    def test_cada_mutante_morre_no_seu_cenario(self):
        for nome, (antes, depois, cenario) in MUTANTES.items():
            with self.subTest(nome):
                self.setUp()
                mutado = self.carregar([(antes, depois)], "crew_etapas.py")
                mutado.crew = self.crew
                with self.assertRaises((AssertionError, KeyError, TypeError, self.crew.Fail)):
                    cenario(self, mutado)


if __name__ == "__main__":
    import unittest
    unittest.main()
