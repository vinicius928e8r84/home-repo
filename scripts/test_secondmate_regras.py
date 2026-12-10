import unittest

from scripts.secondmate_regras import decidir, situacao, slug

HEAD = "a" * 40
VELHO = "b" * 40
REPOSITORIO = "dono/Repo"


def check(nome, conclusao="SUCCESS", status="COMPLETED"):
    return dict(__typename="CheckRun", name=nome, status=status, conclusion=conclusao)


def verde(registro="SUCCESS"):
    return [check("Testes"), check("Freios"), check("Registro da PR", registro)]


def revisao(veredito="CLEAN", head=HEAD, risco="BAIXA", quando="2026-12-01T10:00:00Z"):
    corpo = "Registro de revisão independente\n\nVeredito: %s\nHead: %s\nAutor: worker x-t1\nRevisor: worker x-rev-1\nRisco: %s\n" % (veredito, head, risco)
    return dict(body=corpo, authorAssociation="OWNER", submittedAt=quando)


def prova(head=HEAD, extra=""):
    return "\n\n## Prova real\n\nPROVADO 100%% REAL\nHead: %s\n\nRodei o lote no Mac de prova e todos os itens do roteiro passaram.%s\n" % (head, extra)


def pr(numero=12, atencao="BAIXA", **campos):
    revisoes, checks = campos.pop("revisoes", None), campos.pop("checks", None)
    corpo = "## Resumo\n\nMuda algo.\n\nAtenção: %s\n\nSem issue\n%s" % (atencao, campos.pop("corpo_extra", ""))
    base = dict(number=numero, title="Titulo", state="OPEN", baseRefName="main", isDraft=False, mergeable="MERGEABLE", headRefOid=HEAD, body=corpo,
                author=dict(login="dono"), comments=[], reviews=[revisao()] if revisoes is None else revisoes,
                statusCheckRollup=verde() if checks is None else checks)
    return dict(base, **campos)


def registro_em(conclusao, quando, run, status="COMPLETED"):
    return dict(check("Registro da PR", conclusao, status), startedAt=quando,
                detailsUrl="https://github.com/dono/Repo/actions/runs/%d/job/9%d" % (run, run))


def com_registro_velho():
    return [check("Testes"), registro_em("FAILURE", "2026-12-01T16:54:07Z", 101), registro_em("CANCELLED", "2026-12-01T17:10:00Z", 102),
            registro_em("SUCCESS", "2026-12-01T18:28:52Z", 103)]


def passo(dados, repo="Repo"):
    return decidir(repo, dados, REPOSITORIO)["passo"]


class BaixaEMedia(unittest.TestCase):
    def test_ci_verde_e_revisao_clean_no_head_mescla(self):
        decisao = decidir("Repo", pr(), REPOSITORIO)
        self.assertTrue(decisao["pode"])
        self.assertEqual(decisao["comando"], ["gh", "pr", "merge", "12", "--merge", "--match-head-commit", HEAD, "--repo", REPOSITORIO])

    def test_media_mescla_sem_prova(self):
        self.assertEqual(passo(pr(atencao="MÉDIA", revisoes=[revisao(risco="MÉDIA")])), "mesclar")

    def test_o_comando_nunca_leva_admin_nem_auto(self):
        comando = decidir("cloakbrowser-perfis", pr(), REPOSITORIO)["comando"]
        self.assertNotIn("--admin", comando)
        self.assertNotIn("--auto", comando)

    def test_sem_revisao_pede_revisao(self):
        self.assertEqual(passo(pr(revisoes=[])), "precisa de revisão")

    def test_revisao_clean_de_head_antigo_pede_revisao_nova(self):
        self.assertEqual(passo(pr(revisoes=[revisao(head=VELHO)])), "precisa de revisão")

    def test_revisao_que_bloqueia_o_head_nao_mescla(self):
        decisao = decidir("Repo", pr(revisoes=[revisao(veredito="BLOQUEIA")]), REPOSITORIO)
        self.assertEqual((decisao["pode"], decisao["passo"], decisao["comando"]), (False, "revisão reprovou", None))

    def test_bloqueio_no_head_vale_mesmo_com_clean_depois(self):
        revisoes = [revisao(veredito="BLOQUEIA"), revisao(quando="2026-12-01T11:00:00Z")]
        self.assertEqual(passo(pr(revisoes=revisoes)), "revisão reprovou")

    def test_revisao_de_quem_nao_e_do_repo_nao_conta(self):
        estranha = dict(revisao(), authorAssociation="NONE")
        self.assertEqual(passo(pr(revisoes=[estranha])), "precisa de revisão")

    def test_revisao_em_comentario_tambem_conta(self):
        comentario = dict(revisao(), createdAt="2026-12-01T10:00:00Z")
        self.assertEqual(passo(pr(revisoes=[], comments=[comentario])), "mesclar")


class Ci(unittest.TestCase):
    def test_check_rodando_espera(self):
        self.assertEqual(passo(pr(checks=[check("Testes", None, "IN_PROGRESS"), check("Registro da PR")])), "espera CI")

    def test_sem_checks_espera(self):
        self.assertEqual(passo(pr(checks=[])), "espera CI")

    def test_check_vermelho_nao_mescla(self):
        decisao = decidir("Repo", pr(checks=[check("Testes", "FAILURE"), check("Registro da PR")]), REPOSITORIO)
        self.assertEqual((decisao["passo"], decisao["motivo"]), ("CI falhou", "checks vermelhos: Testes"))

    def test_registro_vermelho_com_o_resto_certo_pede_um_rerun(self):
        self.assertEqual(passo(pr(checks=verde("FAILURE"))), "Registro vermelho")

    def test_registro_duplicado_com_uma_execucao_cancelada_nao_mescla(self):
        self.assertEqual(passo(pr(checks=verde() + [check("Registro da PR", "CANCELLED")])), "Registro vermelho")

    def test_vale_a_execucao_mais_nova_de_cada_check(self):
        checks = [dict(check("Testes", "FAILURE"), startedAt="2026-12-01T16:00:00Z"), dict(check("Testes"), startedAt="2026-12-01T17:00:00Z"),
                  check("Registro da PR")]
        self.assertEqual(passo(pr(checks=checks)), "mesclar")

    def test_execucao_nova_vermelha_vale_sobre_a_velha_verde(self):
        checks = [dict(check("Testes"), startedAt="2026-12-01T16:00:00Z"), dict(check("Testes", "FAILURE"), startedAt="2026-12-01T17:00:00Z"),
                  check("Registro da PR")]
        self.assertEqual(passo(pr(checks=checks)), "CI falhou")

    def test_sem_check_do_registro_nao_mescla(self):
        self.assertEqual(passo(pr(checks=[check("Testes")])), "Registro vermelho")


class RegistroVelho(unittest.TestCase):
    def test_run_vermelho_antigo_ao_lado_do_verde_pede_rerun_do_vermelho_mais_recente(self):
        decisao = decidir("Repo", pr(checks=com_registro_velho()), REPOSITORIO)
        self.assertEqual((decisao["pode"], decisao["passo"], decisao["rerun"]), (False, "Registro velho", "102"))
        self.assertIsNone(decisao["comando"])

    def test_registro_rodando_em_qualquer_run_espera_sem_rerun(self):
        checks = com_registro_velho() + [registro_em(None, "2026-12-01T16:00:00Z", 104, status="IN_PROGRESS")]
        decisao = decidir("Repo", pr(checks=checks), REPOSITORIO)
        self.assertEqual((decisao["passo"], decisao["rerun"]), ("espera CI", None))

    def test_registro_so_verde_mescla_sem_rerun(self):
        decisao = decidir("Repo", pr(checks=[check("Testes"), registro_em("SUCCESS", "2026-12-01T18:28:52Z", 103)]), REPOSITORIO)
        self.assertEqual((decisao["passo"], decisao["rerun"]), ("mesclar", None))

    def test_vermelho_mais_novo_que_o_verde_nao_e_velho(self):
        checks = [check("Testes"), registro_em("SUCCESS", "2026-12-01T16:00:00Z", 103), registro_em("FAILURE", "2026-12-01T17:00:00Z", 104)]
        self.assertEqual(passo(pr(checks=checks)), "Registro vermelho")

    def test_run_velho_sem_link_de_run_fica_sem_rerun(self):
        checks = [check("Testes"), dict(check("Registro da PR", "FAILURE"), startedAt="2026-12-01T16:00:00Z"),
                  registro_em("SUCCESS", "2026-12-01T18:00:00Z", 103)]
        decisao = decidir("Repo", pr(checks=checks), REPOSITORIO)
        self.assertEqual((decisao["passo"], decisao["rerun"]), ("Registro velho", None))


class RevisaoComentada(unittest.TestCase):
    def comentada(self, veredito, head, quando):
        return dict(revisao(veredito, head, quando=quando), state="COMMENTED", author=dict(login="vinicius928e8r84"), commit=dict(oid=head))

    def test_revisao_commented_com_veredito_no_texto_vale_como_clean(self):
        revisoes = [self.comentada("FINDINGS", VELHO, "2026-12-01T10:00:00Z"), self.comentada("CLEAN", HEAD, "2026-12-01T11:00:00Z")]
        self.assertEqual(passo(pr(revisoes=revisoes)), "mesclar")

    def test_revisao_commented_que_bloqueia_o_head_nao_mescla(self):
        self.assertEqual(passo(pr(revisoes=[self.comentada("BLOQUEIA", HEAD, "2026-12-01T11:00:00Z")])), "revisão reprovou")

    def test_revisao_commented_de_quem_nao_escreve_no_repo_nao_vale(self):
        de_fora = dict(self.comentada("CLEAN", HEAD, "2026-12-01T11:00:00Z"), authorAssociation="NONE")
        self.assertEqual(passo(pr(revisoes=[de_fora])), "precisa de revisão")


class Alta(unittest.TestCase):
    def alta(self, corpo_extra="", repo="Repo", revisoes=None, **campos):
        return decidir(repo, pr(atencao="ALTA", corpo_extra=corpo_extra, revisoes=revisoes or [revisao(risco="ALTA")], **campos), REPOSITORIO)

    def da_cb(self, frase, *caminhos):
        arquivos = [dict(path=c) for c in caminhos or ("backend/main.py",)]
        return self.alta(prova(extra="\n" + frase), repo="cloakbrowser-perfis", files=arquivos)

    def test_alta_sem_prova_vai_para_o_lote(self):
        self.assertEqual(self.alta()["passo"], "precisa de prova")

    def test_alta_com_prova_no_head_mescla(self):
        self.assertTrue(self.alta(prova())["pode"])

    def test_prova_de_head_antigo_nao_vale(self):
        self.assertEqual(self.alta(prova(VELHO))["passo"], "precisa de prova")

    def test_prova_com_nao_coberto_nao_vale(self):
        self.assertEqual(self.alta(prova(extra="\nItem 3: NÃO COBERTO."))["passo"], "precisa de prova")

    def test_prova_com_bloqueada_nao_vale(self):
        self.assertEqual(self.alta(prova(extra="\nItem 4: BLOQUEADA pela trava."))["passo"], "precisa de prova")

    def test_revisor_que_diz_alta_sobe_a_atencao_do_corpo(self):
        decisao = decidir("Repo", pr(atencao="BAIXA", revisoes=[revisao(risco="ALTA")]), REPOSITORIO)
        self.assertEqual((decisao["atencao"], decisao["passo"]), ("ALTA", "precisa de prova"))

    def test_prova_da_cloakbrowser_sem_lic_off_nao_vale(self):
        self.assertEqual(self.alta(prova(), repo="cloakbrowser-perfis")["passo"], "precisa de prova")

    def test_prova_da_cloakbrowser_com_lic_off_mescla(self):
        com_lic = prova(extra="\nRodei com LIC_OFF=1 e o navegador oficial baixado na hora.")
        self.assertTrue(self.alta(com_lic, repo="cloakbrowser-perfis")["pode"])

    def test_prova_da_cloakbrowser_afirmativa_como_o_lote_escreve_mescla(self):
        frase = "A corrida inteira foi feita com o gancho desligado (`LIC_OFF=1`) e o navegador oficial."
        self.assertTrue(self.da_cb(frase, "backend/lote.py", "frontend/src/App.tsx")["pode"])

    def test_prova_da_cloakbrowser_que_nega_lic_off_nao_vale(self):
        for frase in ("Por isso não rodei o navegador: esta prova não foi feita com LIC_OFF=1 nem com o navegador oficial baixado na hora.",
                      "Rodei sem LIC_OFF=1.", "Nem com `LIC_OFF=1` nem com o navegador oficial.", "LIC_OFF=1 não foi usado.",
                      "Rodei sem-LIC_OFF=1.", "Nunca usei LIC_OFF=1.", "Rodei com LIC_OFF=10."):
            self.assertEqual(self.da_cb(frase)["passo"], "precisa de prova", frase)

    def test_prova_da_cloakbrowser_de_pr_so_de_ci_docs_e_testes_dispensa_lic_off(self):
        frase = "A prova é o CI verde no head; esta prova não foi feita com LIC_OFF=1."
        caminhos = (".github/workflows/ci.yml", "README.md", "docs/x.md", "backend/tests/test_lote.py", "frontend/src/components/Botao.test.tsx")
        self.assertTrue(self.da_cb(frase, *caminhos)["pode"])

    def test_prova_da_cloakbrowser_de_pr_que_toca_frontend_fora_de_teste_exige_lic_off(self):
        frase = "A prova é o CI verde no head."
        self.assertEqual(self.da_cb(frase, ".github/workflows/ci.yml", "frontend/src/App.tsx")["passo"], "precisa de prova")

    def test_prova_da_cloakbrowser_de_pr_que_toca_o_resto_do_app_exige_lic_off(self):
        for caminho in ("run.py", "app_entry.py", "Dockerfile", "entrypoint.sh", "packaging/manager.spec", "pyproject.toml", "scripts/prova/roteiro.py"):
            self.assertEqual(self.da_cb("A prova é o CI verde no head.", "README.md", caminho)["passo"], "precisa de prova", caminho)


class Fora(unittest.TestCase):
    def test_perpetualminer_637_e_380_nunca(self):
        for numero in (637, 380):
            decisao = decidir("PerpetualMiner", pr(numero=numero), REPOSITORIO)
            self.assertEqual((decisao["pode"], decisao["passo"]), (False, "nunca"))

    def test_o_mesmo_numero_em_outro_repo_mescla(self):
        self.assertEqual(passo(pr(numero=637), repo="Nova-AI"), "mesclar")

    def test_rascunho_conflito_e_fechada_nao_mesclam(self):
        self.assertEqual(passo(pr(isDraft=True)), "rascunho")
        self.assertEqual(passo(pr(mergeable="CONFLICTING")), "conflito")
        self.assertEqual(passo(pr(state="MERGED")), "fechada")

    def test_pr_empilhada_em_outra_branch_espera_a_base(self):
        decisao = decidir("Repo", pr(baseRefName="agent/pi/outra"), REPOSITORIO)
        self.assertEqual((decisao["pode"], decisao["passo"]), (False, "outra base"))

    def test_base_padrao_vem_do_repo(self):
        self.assertEqual(decidir("Repo", pr(baseRefName="master"), REPOSITORIO, "master")["passo"], "mesclar")

    def test_corpo_sem_atencao_nao_mescla(self):
        dados = pr(revisoes=[dict(revisao(), body=revisao()["body"].replace("Risco: BAIXA", "Risco: ?"))])
        dados["body"] = "## Resumo\n\nSem issue\n"
        self.assertFalse(decidir("Repo", dados, REPOSITORIO)["pode"])


class Situacao(unittest.TestCase):
    def test_worker_aberto_para_a_pr_troca_a_acao(self):
        self.assertIn("nova-rev-12", situacao("Repo", pr(revisoes=[]), ["nova-rev-12"])["acao"])

    def test_pronta_diz_para_mesclar(self):
        self.assertEqual(situacao("Repo", pr(), [])["passo"], "mesclar")

    def test_slug_do_remote(self):
        self.assertEqual(slug("https://github.com/dono/Nova-AI"), "dono/Nova-AI")
        self.assertEqual(slug("git@github.com:dono/Nova-AI.git"), "dono/Nova-AI")


if __name__ == "__main__":
    unittest.main()
