import contextlib
import io
import os
import unittest
from unittest import mock

from scripts.freios import registro_da_pr
from scripts.freios.apoio_de_teste import RepositorioTemporario
from scripts.freios.github_api import ErroDoGitHub
from scripts.freios.registro_da_pr import (
    Pr,
    atencao_de,
    caminhos_sensiveis,
    categorias_desde,
    conferir,
    exige_categoria,
    falta_da_issue,
    falta_da_prova,
    falta_do_registro,
    instante,
    maior_atencao,
    marca_de_prova_parcial,
    risco_do_revisor,
)
from scripts.freios.registro_texto import linhas_que_valem

HEAD = "a1" * 20
OUTRO = "b2" * 20
REPO = "dono/home-repo"
FECHA = f"Closes https://github.com/{REPO}/issues/12"
FRASE = "PROVADO 100% REAL"


def revisao(head=HEAD, veredito="CLEAN", risco="BAIXA", autor="agente-a"):
    return f"Veredito: {veredito}\nHead: {head}\nAutor: {autor}\nRevisor: agente-b\nRisco: {risco}\n"


def prova(head=HEAD, explicacao="Rodei o check numa PR de teste e ele barrou."):
    return f"## Prova real\n\n{FRASE}\nHead: {head}\n\n{explicacao}\n"


def pr(atencao="BAIXA", resto="", **mudancas):
    corpo = f"Categoria: freio\nAtenção: {atencao}\n{FECHA}\n\n{resto}"
    base = {"corpo": corpo, "head": HEAD, "registros": [revisao()], "autor": "dono", "repositorio": REPO}
    return Pr(**{**base, **mudancas})


class Base(unittest.TestCase):
    def passa(self, dados, trecho=""):
        ok, mensagem = conferir(dados)
        self.assertTrue(ok, mensagem)
        self.assertIn(trecho, mensagem)

    def falha(self, dados, *trechos):
        ok, mensagem = conferir(dados)
        self.assertFalse(ok, mensagem)
        for trecho in trechos:
            self.assertIn(trecho, mensagem)
        return mensagem


class TesteDaAtencao(Base):
    def test_a_maior_atencao_segue_a_ordem(self):
        self.assertEqual(maior_atencao("BAIXA", "MÉDIA"), "MÉDIA")
        self.assertEqual(maior_atencao("ALTA", "BAIXA"), "ALTA")
        self.assertEqual(maior_atencao(None, "BAIXA"), "BAIXA")
        self.assertIsNone(maior_atencao(None, None))

    def test_a_mesma_atencao_repetida_vale_e_a_escrita_sem_acento_tambem(self):
        self.assertEqual(atencao_de(["Atenção: MÉDIA", "Atenção: media"]), ("MÉDIA", None))

    def test_a_atencao_da_mensagem_e_a_maior_entre_corpo_e_revisor(self):
        self.passa(pr("BAIXA", registros=[revisao(risco="MÉDIA")]), "atenção MÉDIA")
        self.passa(pr("MÉDIA", registros=[revisao(risco="BAIXA")]), "atenção MÉDIA")

    def test_so_a_pr_alta_diz_que_foi_provada(self):
        self.assertNotIn(FRASE, conferir(pr("MÉDIA"))[1])
        self.assertIn(FRASE, conferir(pr("ALTA", prova(), registros=[revisao(risco="ALTA")]))[1])


class TesteDaRevisao(Base):
    def test_o_maior_risco_entre_os_registros_do_head_manda(self):
        registros = [revisao(risco="ALTA"), revisao(risco="BAIXA")]
        self.assertEqual(risco_do_revisor(registros, HEAD), "ALTA")
        self.assertEqual(risco_do_revisor(registros[::-1], HEAD), "ALTA")
        self.assertEqual(risco_do_revisor([revisao(risco="sei lá"), revisao(risco="media")], HEAD), "MÉDIA")
        self.falha(pr("MÉDIA", registros=registros), "o revisor disse Risco: ALTA, o corpo diz MÉDIA")

    def test_revisor_com_risco_alta_e_corpo_sem_atencao(self):
        dados = pr(registros=[revisao(risco="ALTA")], corpo=f"Categoria: freio\n{FECHA}\n")
        self.falha(dados, "não tem a linha de atenção", "o revisor disse Risco: ALTA, o corpo diz nada")

    def test_registro_sem_autor_ou_sem_revisor(self):
        for campo in ("Autor", "Revisor"):
            texto = "\n".join(linha for linha in revisao().split("\n") if not linha.startswith(campo + ":"))
            self.falha(pr(registros=[texto]), "não diz quem é o autor e quem é o revisor")

    def test_risco_repetido_ou_desconhecido(self):
        for texto in (revisao() + "Risco: BAIXA\n", revisao(risco="talvez")):
            self.falha(pr(registros=[texto]), "não diz o risco que o revisor viu")

    def test_revisor_igual_sem_diferenca_de_caixa_nem_acento(self):
        self.assertIn("próprio autor (José)", falta_do_registro(["Autor: José", "Revisor: JOSE"], None))
        self.assertIsNone(falta_do_registro(["Autor: José", "Revisor: Ana", "Risco: BAIXA"], None))

    def test_um_registro_completo_do_head_basta(self):
        incompleto = revisao().replace("Autor: agente-a\n", "")
        self.passa(pr(registros=[incompleto, revisao()]))
        self.passa(pr(registros=[revisao(), incompleto]))

    def test_com_todos_incompletos_a_falta_e_a_do_mais_recente(self):
        sem_autor = revisao().replace("Autor: agente-a\n", "")
        mensagem = self.falha(pr(registros=[sem_autor, revisao(risco="talvez")]), "não diz o risco")
        self.assertNotIn("quem é o autor", mensagem)

    def test_sem_registro_do_head_fala_do_mais_recente(self):
        terceiro = "c3" * 20
        mensagem = self.falha(pr(registros=[revisao(terceiro), revisao(OUTRO)]), f"é do commit {OUTRO}")
        self.assertNotIn(terceiro, mensagem)

    def test_veredito_ruim_de_outro_head_nao_reprova_este(self):
        self.passa(pr(registros=[revisao(OUTRO, veredito="MUDANÇAS"), revisao()]))

    def test_veredito_ruim_reprova_em_qualquer_ordem_e_com_mais_texto_no_head(self):
        for ruim in (revisao(veredito="MUDANÇAS"), revisao(f"{HEAD} (reli)", veredito="MUDANÇAS")):
            for registros in ([ruim, revisao()], [revisao(), ruim]):
                self.falha(pr(registros=registros), "tem o veredito MUDANÇAS, não CLEAN")


class TesteDaProva(Base):
    def test_caminho_sensivel_pede_a_prova_e_alta_limpa_passa(self):
        self.passa(pr("ALTA", prova(), arquivos=["AGENTS.md", "wiki/x.md"]), FRASE)
        dados = pr("BAIXA", arquivos=["AGENTS.md"])
        self.falha(dados, "mexe em caminho sensível", "não tem a seção")

    def test_a_mensagem_so_culpa_o_revisor_quando_foi_ele_que_subiu(self):
        self.assertNotIn("o revisor disse", conferir(pr("BAIXA", arquivos=["AGENTS.md"]))[1])
        self.assertNotIn("o revisor disse", conferir(pr("ALTA", registros=[revisao(risco="ALTA")]))[1])

    def test_a_mensagem_mostra_ate_cinco_caminhos(self):
        caminhos = [f"scripts/freios/f{n}.py" for n in range(7)]
        mensagem = self.falha(pr("BAIXA", arquivos=["wiki/a.md", *caminhos]), "; ".join(caminhos[:5]))
        self.assertNotIn(caminhos[5], mensagem)
        self.assertEqual(caminhos_sensiveis(["wiki/a.md", *caminhos]), caminhos)

    def test_minimo_de_quarenta_caracteres(self):
        self.assertIsNone(falta_da_prova(prova(explicacao="x" * 40), HEAD))
        self.assertIsNone(falta_da_prova(prova(explicacao="x" * 19 + "\n" + "y" * 20), HEAD))
        self.assertIn("não explica", falta_da_prova(prova(explicacao="x" * 39), HEAD))

    def test_frase_e_head_repetidos_nao_contam_como_explicacao(self):
        repetida = f"provado 100% real\n{FRASE}\nHead: {HEAD}\n{FRASE}\nok"
        self.assertIn("não explica", falta_da_prova(prova(explicacao=repetida), HEAD))

    def test_prova_em_bloco_de_codigo_nao_conta(self):
        self.assertIn("não tem a linha", falta_da_prova(f"## Prova real\n```\n{FRASE}\n```\nHead: {HEAD}\n", HEAD))
        texto = prova(explicacao="```\n" + "saída do teste " * 5 + "\n```")
        self.assertIn("não explica", falta_da_prova(texto, HEAD))

    def test_marca_parcial_em_bloco_ou_citacao_tambem_reprova(self):
        for marca in ("> NÃO COBERTO: x", "```\nBLOQUEADO\n```"):
            self.assertIn("prova parcial", falta_da_prova(prova() + marca, HEAD))

    def test_cada_forma_da_marca_parcial(self):
        for marca in ("não coberto", "NÃO COBERTA", "nao-cobertos", "NÃO - COBERTAS", "não\ncoberto", "_NÃO_ `COBERTO`"):
            with self.subTest(marca=marca):
                self.assertTrue(marca_de_prova_parcial(marca).startswith("NAO COBERT"))
        for marca in ("bloqueado", "Bloqueada", "BLOQUEADOS", "bloqueadas"):
            self.assertEqual(marca_de_prova_parcial(f"x {marca}: y"), marca.upper())
        for texto in ("desbloqueado", "não cobertura", "senao coberto", "naocoberto", "", None):
            self.assertIsNone(marca_de_prova_parcial(texto))


class TesteDaIssue(unittest.TestCase):
    def falta(self, corpo, repositorio=REPO):
        return falta_da_issue(linhas_que_valem(corpo), repositorio)

    def test_formas_que_valem(self):
        for corpo in (FECHA, FECHA.upper(), "- " + FECHA, FECHA.replace(" ", "   "), "sem issue", "**Sem issue.**"):
            with self.subTest(corpo=corpo):
                self.assertIsNone(self.falta(corpo))

    def test_uma_linha_errada_reprova_mesmo_com_outra_certa(self):
        self.assertIn('a linha "Closes #3"', self.falta(f"{FECHA}\nCloses #3\nCloses #4"))
        self.assertIn('a linha "Closes #3"', self.falta("Sem issue\nCloses #3"))

    def test_url_com_sobra_ou_de_outro_lugar_reprova(self):
        for url in (
            f"https://github.com/{REPO}/issues/12/x", f"https://github.com/{REPO}/pull/12", f"http://github.com/{REPO}/issues/1",
            "https://github.com/dono/homeXrepo/issues/12", f"https://github.com/{REPO}/issues/", f"veja https://github.com/{REPO}/issues/1",
        ):
            with self.subTest(url=url):
                self.assertIn("não tem a URL completa", self.falta("Closes " + url))
        self.assertIn("não tem a URL completa", self.falta("Closes https://github.com/x/issues/12", None))
        self.assertIsNone(self.falta("Closes https://github.com/a.b-c/d_e.f/issues/12", None))

    def test_codigo_no_meio_da_linha_nao_conta(self):
        self.assertIn("o corpo não diz a issue", self.falta(f"`{FECHA}`"))
        self.assertIn("o corpo não diz a issue", self.falta(f"isto Closes {FECHA}"))


class TesteDaData(unittest.TestCase):
    def test_data_sem_fuso_e_utc_e_vazia_nao_existe(self):
        self.assertEqual(instante("2026-01-01T00:00:00"), instante("2026-01-01T00:00:00Z"))
        self.assertEqual(instante(" 2026-01-01T03:00:00+03:00 "), instante("2026-01-01T00:00:00Z"))
        for texto in (None, "", "ontem"):
            self.assertIsNone(instante(texto))

    def test_sem_a_data_da_pr_a_categoria_e_exigida(self):
        self.assertTrue(exige_categoria(pr(criada=None, categorias_desde="2026-01-01T00:00:00Z")))

    def test_mudar_a_lista_depois_nao_muda_a_data_em_que_ela_chegou(self):
        repo = RepositorioTemporario()
        self.addCleanup(repo.limpar)
        for dia, lista in (("2026-01-01", "[]\n"), ("2026-03-03", "[1]\n")):
            repo.adicionar("scripts/freios/categorias.json", lista)
            with mock.patch.dict(os.environ, {"GIT_COMMITTER_DATE": f"{dia}T00:00:00Z"}):
                repo.commitar("lista")
        repo.git("update-ref", "refs/remotes/origin/main", "main")
        self.assertEqual(instante(categorias_desde("main", str(repo.raiz))), instante("2026-01-01T00:00:00Z"))


class TesteDoComando(unittest.TestCase):
    ENV = {"GITHUB_REPOSITORY": REPO, "PR": "7", "HEAD": HEAD, "GITHUB_TOKEN": "x"}

    def rodar(self, dados=None, erro=None, **mudancas):
        env = {nome: valor for nome, valor in {**self.ENV, **mudancas}.items() if valor is not None}
        lidos = {"corpo": pr().corpo, "head": HEAD, "registros": [revisao()], **(dados or {})}
        saida = io.StringIO()
        with mock.patch.object(registro_da_pr, "ler_pr", return_value=lidos, side_effect=erro) as ler:
            with contextlib.redirect_stdout(saida):
                codigo = registro_da_pr.main(env)
        return codigo, saida.getvalue(), ler

    def test_registro_certo_sai_com_zero_e_errado_com_um(self):
        codigo, saida, ler = self.rodar()
        self.assertEqual((codigo, ler.call_args[0][1]), (0, "7"), saida)
        self.assertIn("registro da PR ok", saida)
        codigo, saida, _ = self.rodar({"registros": []})
        self.assertEqual(codigo, 1)
        self.assertIn("✗ O registro da PR não vale", saida)

    def test_o_repositorio_do_ambiente_e_o_da_issue(self):
        self.assertEqual(self.rodar(GITHUB_REPOSITORY="outro/repo")[0], 1)

    def test_head_com_espaco_ou_maiuscula_vale(self):
        self.assertEqual(self.rodar(HEAD=f" {HEAD.upper()}\n")[0], 0)

    def test_ambiente_incompleto_mostra_o_uso_sem_chamar_o_github(self):
        for mudanca in (
            {"GITHUB_REPOSITORY": None}, {"GITHUB_REPOSITORY": ""}, {"PR": None}, {"PR": "7x"}, {"PR": ""},
            {"HEAD": None}, {"HEAD": HEAD[:39]}, {"HEAD": HEAD + "a"},
        ):
            with self.subTest(mudanca=mudanca):
                codigo, saida, ler = self.rodar(**mudanca)
                self.assertEqual((codigo, saida.strip()), (2, registro_da_pr.USO))
                ler.assert_not_called()

    def test_head_que_mudou_reprova(self):
        codigo, saida, _ = self.rodar({"head": OUTRO})
        self.assertEqual(codigo, 1)
        self.assertIn(f"agora é {OUTRO}, não {HEAD}", saida)

    def test_erro_do_github_sai_com_dois(self):
        codigo, saida, _ = self.rodar(erro=ErroDoGitHub("caiu"))
        self.assertEqual(codigo, 2)
        self.assertIn("Não consegui ler a PR 7 no GitHub: caiu", saida)


if __name__ == "__main__":
    unittest.main()
