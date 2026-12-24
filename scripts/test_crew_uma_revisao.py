import json
import os
import types

from scripts.test_crew import CrewCase, HERE

REMOTE = "https://github.com/dono/Test"
HEAD = "a" * 40


def registro(revisor="worker t-rev-1"):
    return "Registro de revisão independente\n\nVeredito: CLEAN\nHead: %s\nAutor: worker t-job\nRevisor: %s\nRisco: BAIXA\n" % (HEAD, revisor)


class GhFalso:
    def __init__(self):
        self.reviews, self.comentarios, self.erro, self.chamadas = {}, {}, None, []

    def __call__(self, argumentos):
        self.chamadas.append(argumentos)
        caminho = next(item for item in argumentos if item.startswith("repos/"))
        if self.erro and not caminho.rsplit("/", 2)[-2] == "pulls":
            raise self.erro
        _, slug_dono, slug_repo, *resto = caminho.split("/")
        numero = int(resto[1])
        if resto[0] == "pulls" and len(resto) == 2:
            return ("pi/ramo-da-pr" if ".head.ref" in argumentos else HEAD) + "\n"
        fonte = self.reviews if resto[2] == "reviews" else self.comentarios
        return "\n".join(json.dumps(texto) for texto in fonte.get(("%s/%s" % (slug_dono, slug_repo), numero), []))


def argumentos(**campos):
    padrao = {"repo": "Test", "type": "implement", "context": None, "outra_revisao_do_dono": None, "dry_run": False, "da_fila": False}
    return types.SimpleNamespace(**{**padrao, **campos})


class Base(CrewCase):
    def setUp(self):
        super().setUp()
        with open(os.environ["CREW_REPOS"], "w") as f:
            json.dump({"Test": dict(path=self.repo, remote=REMOTE, short="t", branch="pi/{task}", default_branch="main")}, f)
        self.gh = GhFalso()
        self.mod = self.crew.module("crew_uma_revisao")
        self.mod.chamar_gh = self.gh
        self.crew.module("crew_fila").escolher = lambda a, repo, tipo, liberada=False: ("local", None)

    def carregar(self, trocas=(), arquivo="crew_uma_revisao.py"):
        with open(os.path.join(HERE, arquivo), encoding="utf-8") as f:
            fonte = f.read()
        for antes, depois in trocas:
            self.assertEqual(fonte.count(antes), 1, antes)
            fonte = fonte.replace(antes, depois)
        modulo = types.ModuleType("mutante")
        exec(compile(fonte, "mutante", "exec"), modulo.__dict__)
        modulo.Fail, modulo.crew, modulo.chamar_gh = self.crew.Fail, self.crew, GhFalso()
        return modulo

    def spawn(self, task, request, tipo="implement", **extra):
        a = types.SimpleNamespace(repo="Test", task=task, type=tipo, model=None, request=request, request_file=None, done="done", context=None,
                                  host="local", start_timeout=5, prompt_timeout=10, dry_run=False, **extra)
        return self.crew.cmd_spawn(a)

    def revisar(self, task, *prs, pedido="Revise", **extra):
        return self.spawn(task, pedido, "review", revisa=["Test#%d" % n for n in prs], **extra)

    def livro(self):
        with open(os.path.join(self.state, "_revisoes.json"), encoding="utf-8") as f:
            return json.load(f)


class UmaRevisaoPorPr(Base):
    def test_primeira_revisao_passa_e_entra_no_livro(self):
        resposta = self.revisar("rev-1", 5)
        self.assertTrue(resposta["ok"])
        entrada = self.livro()["dono/test#5"]
        self.assertEqual((entrada["worker"], entrada["head"]), ("t-rev-1", HEAD))
        self.assertTrue(entrada["at"])

    def test_pr_com_revisao_no_livro_recusa_a_segunda_em_qualquer_forma_do_campo(self):
        self.revisar("rev-1", 5)
        for prs in (["Test#5"], ["dono/test#5"], ["Test#7", "Dono/Test#5"]):
            with self.subTest(prs), self.assertRaises(self.crew.Fail) as caught:
                self.spawn("rev-2", "Revise", "review", revisa=prs)
            erro = str(caught.exception)
            self.assertEqual(caught.exception.step, "revisao")
            for trecho in ("regra 87", "t-rev-1", "dono/test#5", "--outra-revisao-do-dono", "não existe segundo revisor"):
                self.assertIn(trecho, erro.replace("Não existe", "não existe"))
        self.assertNotIn("t-rev-2", os.listdir(self.state))

    def test_registro_independente_no_github_recusa_mesmo_sem_livro(self):
        self.gh.reviews[("dono/test", 9)] = ["Resumo\n", registro()]
        with self.assertRaises(self.crew.Fail) as caught:
            self.revisar("rev-1", 9)
        self.assertIn("worker t-rev-1", str(caught.exception))
        self.assertIn("GitHub", str(caught.exception))
        self.assertFalse(os.path.exists(os.path.join(self.state, "_revisoes.json")))

    def test_registro_em_comentario_tambem_conta(self):
        self.gh.comentarios[("dono/test", 9)] = [registro()]
        with self.assertRaises(self.crew.Fail):
            self.revisar("rev-1", 9)

    def test_registro_do_chief_nao_e_revisao_independente(self):
        for indice, revisor in enumerate(("chief", "worker chief", "Chief")):
            self.gh.reviews[("dono/test", 9)] = [registro(revisor)]
            self.assertTrue(self.revisar("rev-%d" % indice, 9)["ok"])
            os.remove(os.path.join(self.state, "_revisoes.json"))

    def test_erro_da_api_recusa_dizendo_o_motivo(self):
        self.gh.erro = self.crew.Fail("revisao", "HTTP 502 do GitHub")
        with self.assertRaises(self.crew.Fail) as caught:
            self.revisar("rev-1", 5)
        self.assertIn("HTTP 502", str(caught.exception))
        self.assertIn("recusado", str(caught.exception))

    def test_sem_o_campo_a_revisao_e_recusada_com_a_linha_pronta_e_nada_e_anotado(self):
        for pedido, linha in {
            "Revise a PR #5. Ela bloqueia a PR #7": "--revisa dono/test#5 --revisa dono/test#7 (tire as que o texto só cita)",
            "Revise https://github.com/outro/Repo/pull/9": "--revisa outro/repo#9 (tire", "Revise o repositório": "--revisa Test#N (tire",
        }.items():
            with self.subTest(pedido), self.assertRaises(self.crew.Fail) as caught:
                self.spawn("rev-1", pedido, "review")
            self.assertIn(linha, str(caught.exception))
        self.assertFalse(os.path.exists(os.path.join(self.state, "_revisoes.json")))
        self.assertTrue(self.spawn("rev-1", "Revise o repositório", "research")["ok"])
        self.assertEqual(self.gh.chamadas, [])

    def test_pr_so_citada_nao_conta_como_revisada(self):
        self.revisar("rev-1", 5, pedido="Revisão independente da PR #5. Ela bloqueia 3 PRs de trava (#246, #247, #249)")
        self.assertEqual(list(self.livro()), ["dono/test#5"])
        self.assertTrue(self.revisar("rev-2", 246)["ok"])

    def test_campo_malformado_e_recusado(self):
        for valor in ("5", "Test", "Test#5 e #6", "nao-existe#5"):
            with self.subTest(valor), self.assertRaises(self.crew.Fail):
                self.spawn("rev-1", "Revise a PR #5", "review", revisa=[valor])

    def test_segundo_revisor_da_1220_e_recusado(self):
        self.revisar("rev-1", 1220)
        pedido = "Segunda revisão independente, das PRs do PerpetualMiner #1211 (head edf590bd) e #1220 (head 6663a685, contém a #1211). Leia AGENTS.md."
        with self.assertRaises(self.crew.Fail) as caught:
            self.revisar("rev-1b", 1211, 1220, pedido=pedido)
        self.assertIn("dono/test#1220", str(caught.exception))
        self.assertEqual(list(self.livro()), ["dono/test#1220"])

    def test_worker_de_outro_tipo_com_o_campo_entra_no_livro(self):
        self.spawn("job", "Leia e diga o que acha", "research", revisa=["Test#5"])
        with self.assertRaises(self.crew.Fail):
            self.revisar("rev-1", 5)

    def test_o_dono_libera_com_as_palavras_dele_e_o_livro_guarda(self):
        self.revisar("rev-1", 5)
        self.assertTrue(self.revisar("rev-2", 5, outra_revisao_do_dono="quero outra revisão, disse o dono")["ok"])
        entrada = self.livro()["dono/test#5"]
        self.assertEqual(entrada["worker"], "t-rev-2")
        self.assertEqual(entrada["antes"][0]["worker"], "t-rev-1")
        self.assertEqual(entrada["autorizadas"][0]["palavras"], "quero outra revisão, disse o dono")
        with self.assertRaises(self.crew.Fail):
            self.revisar("rev-3", 5)

    def test_flag_vazia_nao_libera(self):
        self.revisar("rev-1", 5)
        for tipo in ("review", "implement"):
            with self.assertRaises(self.crew.Fail) as caught:
                self.spawn("rev-2", "Revise a PR #5", tipo, outra_revisao_do_dono="pode")
            self.assertIn("--revisa dono/test#5", str(caught.exception))
        for palavras in ("", "   "):
            with self.assertRaises(self.crew.Fail) as caught:
                self.revisar("rev-2", 5, outra_revisao_do_dono=palavras)
            self.assertIn("vazio", str(caught.exception))

    def test_spawn_que_falha_devolve_a_reserva(self):
        self.crew.module("crew_retomada").abrir_painel = lambda *a, **k: (_ for _ in ()).throw(self.crew.Fail("agent", "sem painel"))
        with self.assertRaises(self.crew.Fail):
            self.revisar("rev-1", 5)
        self.assertEqual(self.livro(), {})
        self.crew.module("crew_retomada").abrir_painel = lambda *a, **k: "w1:p1"
        self.assertTrue(self.mod.conferir(argumentos(type="review", revisa=["Test#5"]), "t-rev-1", "Revise a PR #5") is None)

    def test_recusa_nao_apaga_a_revisao_antiga(self):
        self.revisar("rev-1", 5)
        with self.assertRaises(self.crew.Fail):
            self.revisar("rev-1", 5)
        self.assertEqual(self.livro()["dono/test#5"]["worker"], "t-rev-1")

    def test_dry_run_nao_grava(self):
        self.mod.conferir(argumentos(dry_run=True, type="review", revisa=["Test#5"]), "t-rev-1", "Revise a PR #5")
        self.assertFalse(os.path.exists(os.path.join(self.state, "_revisoes.json")))

    def test_fila_reabre_o_mesmo_worker_sem_ser_recusada(self):
        self.mod.conferir(argumentos(type="review", revisa=["Test#5"]), "t-rev-1", "Revise a PR #5")
        self.mod.conferir(argumentos(da_fila=True, type="review", revisa=["Test#5"]), "t-rev-1", "Revise a PR #5")
        with self.assertRaises(self.crew.Fail):
            self.mod.conferir(argumentos(type="review", revisa=["Test#5"]), "t-rev-1", "Revise a PR #5")

    def test_tarefa_que_ja_estava_na_fila_sem_o_campo_abre(self):
        self.assertIsNone(self.mod.conferir(argumentos(da_fila=True, type="review"), "t-rev-1", "Revise a PR #5"))

    def test_tipos_de_revisao(self):
        for tipo in ("review", "Review", "review-2", "code_review"):
            self.assertTrue(self.mod.e_revisao(tipo), tipo)
        for tipo in ("implement", "preview", "reviewer-x", None, "plan"):
            self.assertFalse(self.mod.e_revisao(tipo), tipo)


PEDEM = (
    "Faça uma nova revisão independente da PR #5",
    "Rode a revisão independente do head abc123 na PR #5",
    "Re-review PR #5 depois do fix",
    "Corrija o achado 2. Nova revisão do head abc na PR #5",
    "Peça a revB da PR #5",
    "Quero outra revisão da PR #5",
    "Please run a re-review of PR #5",
    "Revise de novo a PR #5",
    "Quero a rev c da PR #5",
)
NORMAIS = (
    "Corrija os achados da revisão independente do head abc123 na PR #5",
    "Faça o fix dos achados da revisão independente do head abc123 (PR #5)",
    "Aplique o conserto da PR #5. A revisão independente do head abc já foi feita. Não peça nova revisão.",
    "Fix the findings of the re-review of PR #5",
    "Revisão independente do head abc na PR #5: 3 achados.\nCorrija todos.",
    "Implemente o item 2 da PR #5 e depois escreva o relatório; o chief verifica",
    "Implemente o que a revB pediu na PR #5",
    "Nunca faça uma nova revisão da PR #5; só conserte",
)


class CaminhoIndireto(Base):
    def test_pedido_de_nova_revisao_em_outro_tipo_e_recusado_quando_a_pr_ja_tem_uma(self):
        self.gh.reviews[("dono/test", 5)] = [registro()]
        for numero, pedido in enumerate(PEDEM):
            for tipo in ("implement", "research", "fix"):
                with self.subTest(pedido=pedido, tipo=tipo), self.assertRaises(self.crew.Fail) as caught:
                    self.mod.conferir(argumentos(type=tipo), "t-job%d" % numero, pedido)
                self.assertIn("regra 87", str(caught.exception))

    def test_conserto_que_so_cita_a_revisao_anterior_passa(self):
        self.gh.reviews[("dono/test", 5)] = [registro()]
        for numero, pedido in enumerate(NORMAIS):
            with self.subTest(pedido=pedido):
                self.assertIsNone(self.mod.conferir(argumentos(), "t-job%d" % numero, pedido))

    def test_pedido_de_nova_revisao_de_pr_sem_revisao_previa_passa(self):
        for numero, pedido in enumerate(PEDEM):
            self.assertIsNone(self.mod.conferir(argumentos(), "t-job%d" % numero, pedido.replace("#5", "#6")))

    def test_pedido_de_nova_revisao_no_ledger_tambem_recusa(self):
        self.revisar("rev-1", 5)
        with self.assertRaises(self.crew.Fail):
            self.spawn("job", "Faça uma nova revisão da PR #5")
        self.assertTrue(self.spawn("job", "Corrija os achados da revisão independente do head x na PR #5")["ok"])

    def test_o_dono_libera_o_caminho_indireto_e_fica_no_livro(self):
        self.gh.reviews[("dono/test", 5)] = [registro()]
        self.mod.conferir(argumentos(outra_revisao_do_dono="o dono quer", type="implement", revisa=["Test#5"]), "t-job", "Faça uma nova revisão da PR #5")
        self.assertEqual(self.livro()["dono/test#5"]["autorizadas"][0]["worker"], "t-job")
        self.mod.conferir(argumentos(da_fila=True, type="implement"), "t-job", "Faça uma nova revisão da PR #5")

    def test_pede_nova_revisao_direto(self):
        for pedido in PEDEM:
            self.assertTrue(self.mod.pede_nova_revisao(pedido), pedido)
        for pedido in NORMAIS:
            self.assertFalse(self.mod.pede_nova_revisao(pedido), pedido)


def campo(tipo):
    return ["Test#5"] if tipo == "review" else None


def refusa(caso, modulo, tipo, pedido):
    with caso.assertRaises(caso.crew.Fail):
        modulo.conferir(argumentos(type=tipo, revisa=campo(tipo)), "t-novo", pedido)


def aceita(caso, modulo, tipo, pedido, **extra):
    caso.assertIsNone(modulo.conferir(argumentos(type=tipo, revisa=campo(tipo), **extra), "t-novo", pedido))


def cenario_livro(caso, modulo):
    modulo.crew.STATE = caso.state
    modulo.gravar_livro({"dono/test#5": dict(worker="t-rev-1", head=HEAD, at="x")})
    refusa(caso, modulo, "review", "Revise a PR #5")


def cenario_github(caso, modulo):
    modulo.chamar_gh.reviews[("dono/test", 5)] = [registro()]
    refusa(caso, modulo, "review", "Revise a PR #5")


def cenario_api(caso, modulo):
    modulo.chamar_gh.erro = caso.crew.Fail("revisao", "HTTP 502")
    refusa(caso, modulo, "review", "Revise a PR #5")


def cenario_flag(caso, modulo):
    modulo.chamar_gh.reviews[("dono/test", 5)] = [registro()]
    aceita(caso, modulo, "review", "Revise a PR #5", outra_revisao_do_dono="palavras do dono")
    modulo.crew.STATE = caso.state
    assert modulo.ler_livro()["dono/test#5"]["autorizadas"][0]["palavras"] == "palavras do dono"


def cenario_indireto(caso, modulo):
    modulo.chamar_gh.reviews[("dono/test", 5)] = [registro()]
    refusa(caso, modulo, "implement", "Faça uma nova revisão da PR #5")


def cenario_lista_de_palavras(caso, modulo):
    modulo.chamar_gh.reviews[("dono/test", 5)] = [registro()]
    aceita(caso, modulo, "implement", "Corrija os achados da revisão independente do head abc na PR #5")
    refusa(caso, modulo, "implement", "Rode a revisão independente do head abc na PR #5")


MUTANTES = {
    "livro": ('if entrada.get("worker") and not (quem.da_fila and entrada["worker"] == quem.nome):', "if False:", cenario_livro),
    "github": ("revisor = revisao_no_github(alvo.slug, alvo.numero)", "revisor = None", cenario_github),
    "falha_aberta": ('    except Fail as e:\n        raise Fail("revisao", "não consegui ler as revisões', '    except Fail as e:\n        return None\n    except ZeroDivisionError as e:\n        raise Fail("revisao", "não consegui ler as revisões', cenario_api),
    "flag_ignorada": ("        if not quem.palavras:\n            conferir_uma(", "        if True:\n            conferir_uma(", cenario_flag),
    "caminho_indireto": ("if not revisao and pede_nova_revisao(pedido):", "if False:", cenario_indireto),
    "lista_de_palavras": ("if SOLTA.search(frase) or COM_VERBO.search(frase):", 'if re.search(r"revis|review", frase, re.I):', cenario_lista_de_palavras),
}


class MutantesMorrem(Base):
    def cenario_original(self, nome):
        cenario = MUTANTES[nome][2]
        self.mod.crew.STATE = self.state
        cenario(self, self.mod_com_gh())

    def mod_com_gh(self):
        self.mod.chamar_gh = GhFalso()
        return self.mod

    def rodar_mutante(self, nome):
        antes, depois, cenario = MUTANTES[nome]
        mutado = self.carregar([(antes, depois)])
        mutado.crew = self.crew
        with self.assertRaises((AssertionError, KeyError, TypeError, self.crew.Fail)):
            cenario(self, mutado)

    def test_o_original_passa_cada_cenario(self):
        for nome in MUTANTES:
            with self.subTest(nome):
                self.setUp()
                self.cenario_original(nome)

    def test_mutante_sem_o_livro_vive_sem_o_teste(self):
        self.rodar_mutante("livro")

    def test_mutante_sem_a_checagem_do_github(self):
        self.rodar_mutante("github")

    def test_mutante_que_abre_quando_a_api_falha(self):
        self.rodar_mutante("falha_aberta")

    def test_mutante_que_ignora_a_flag_do_dono(self):
        self.rodar_mutante("flag_ignorada")

    def test_mutante_sem_o_caminho_indireto(self):
        self.rodar_mutante("caminho_indireto")

    def test_mutante_de_lista_de_palavras_erra_o_conserto_normal(self):
        self.rodar_mutante("lista_de_palavras")


if __name__ == "__main__":
    import unittest
    unittest.main()
