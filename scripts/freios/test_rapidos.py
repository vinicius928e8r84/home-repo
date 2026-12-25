import argparse
import copy
import sys
import unittest
from pathlib import Path
from unittest import mock

from scripts.freios import principal, rapidos
from scripts.freios.apoio_de_teste import RepositorioTemporario
from scripts.freios.contexto import RAIZ_PADRAO, carregar_json
from scripts.freios.git import caminhos_do_push, montar_contexto



def medidas_com(modulo, segundos):
    medidas = copy.deepcopy(carregar_json("rapidos.json"))
    medidas["modulos"][modulo] = {"s": segundos, "no_pre_push": True}
    return medidas


class ListaDosRapidos(unittest.TestCase):
    def test_a_lista_real_cabe_no_orcamento(self):
        medidas = carregar_json("rapidos.json")
        self.assertEqual(rapidos.estouros(medidas), [])
        self.assertLessEqual(medidas["orcamento_s"], 3.5)
        self.assertLessEqual(medidas["teto_por_modulo_s"], 1.0)

    def test_cada_modulo_escolhido_existe(self):
        for nome in rapidos.escolhidos(carregar_json("rapidos.json")):
            self.assertTrue((Path(RAIZ_PADRAO) / (nome.replace(".", "/") + ".py")).is_file(), nome)

    def test_o_proprio_freio_esta_na_lista(self):
        self.assertIn("scripts.freios.test_rapidos", rapidos.escolhidos(carregar_json("rapidos.json")))

    def test_modulo_lento_na_lista_reprova_e_aparece_pelo_nome(self):
        medidas = medidas_com("scripts.test_crew_remote", 80.45)
        problemas = rapidos.estouros(medidas)
        self.assertTrue(any("scripts.test_crew_remote" in p and "teto por módulo" in p for p in problemas))
        self.assertTrue(any("passa do orçamento" in p and "scripts.test_crew_remote" in p for p in problemas))

    def test_muitos_modulos_rapidos_estouram_a_soma_e_listam_os_mais_lentos(self):
        medidas = carregar_json("rapidos.json")
        for i in range(30):
            medidas["modulos"][f"scripts.test_falso{i}"] = {"s": 0.5, "no_pre_push": True}
        problemas = rapidos.estouros(medidas)
        self.assertEqual(len(problemas), 1)
        self.assertIn("mais lentos", problemas[0])

    def test_verificar_devolve_achado_sem_rodar_nada_quando_estoura(self):
        with mock.patch.object(rapidos, "carregar_json", return_value=medidas_com("scripts.x", 9)):
            with mock.patch.object(rapidos.subprocess, "run") as rodar:
                achados = rapidos.verificar(mock.Mock(raiz="."))
        rodar.assert_not_called()
        self.assertTrue(achados)
        self.assertEqual(achados[0].arquivo, "scripts/freios/rapidos.json")


class GanchoDoPush(unittest.TestCase):
    def test_o_gancho_roda_o_modo_push_e_nao_o_tudo(self):
        texto = (Path(RAIZ_PADRAO) / ".githooks" / "pre-push").read_text(encoding="utf-8")
        self.assertIn("freios.py --push", texto)
        self.assertNotIn("--tudo", texto)
        self.assertNotIn("--so", texto)
        self.assertNotIn("--sem", texto)

    def test_o_modo_push_roda_os_testes_rapidos_e_o_tudo_nao(self):
        push = principal.verificacoes_do_modo(argparse.Namespace(modo="push", so=[], sem_testes=False))
        tudo = principal.verificacoes_do_modo(argparse.Namespace(modo="tudo", so=[], sem_testes=False))
        self.assertIn(rapidos, push)
        self.assertNotIn(principal.testes, push)
        self.assertNotIn(rapidos, tudo)
        self.assertIn(principal.testes, tudo)

    def test_o_ci_continua_rodando_a_suite_inteira(self):
        texto = (Path(RAIZ_PADRAO) / ".github" / "workflows" / "freios.yml").read_text(encoding="utf-8")
        self.assertIn("freios.py --tudo --sem-testes", texto)
        self.assertIn("parte: [1, 2, 3, 4]\n", texto)
        self.assertIn("PARTE: ${{ matrix.parte }}/4\n        run: python -m unittest scripts.freios.partes\n", texto)
        self.assertNotIn("--push", texto)


class TempoEMutantes(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(rapidos.sys, "stdout")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_roda_o_corredor_com_os_modulos_da_lista(self):
        with mock.patch.object(rapidos.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=b"", stderr=b"")) as rodar:
            rapidos.verificar(mock.Mock(raiz=".", avisos=[]))
        comando = rodar.call_args[0][0]
        self.assertEqual(comando[1:3], ["-m", "scripts.freios.rapidos_tempos"])
        self.assertEqual(comando[3:], rapidos.escolhidos(carregar_json("rapidos.json")))

    def test_o_corredor_roda_de_verdade_e_falha_quando_o_teste_falha(self):
        ok = rapidos.subprocess.run([sys.executable, "-m", "scripts.freios.rapidos_tempos", "scripts.freios.test_sem_pulo"], capture_output=True, cwd=RAIZ_PADRAO)
        self.assertEqual(ok.returncode, 0)
        self.assertIn(b"TEMPO scripts.freios.test_sem_pulo", ok.stdout)
        ruim = rapidos.subprocess.run([sys.executable, "-m", "scripts.freios.rapidos_tempos", "scripts.nao_existe"], capture_output=True, cwd=RAIZ_PADRAO)
        self.assertNotEqual(ruim.returncode, 0)

    def test_avisa_sem_reprovar_quando_passa_do_teto_e_nomeia_o_modulo(self):
        medidas = carregar_json("rapidos.json")
        nome = rapidos.escolhidos(medidas)[0]
        ctx = mock.Mock(avisos=[])
        rapidos.avisar_do_tempo(ctx, medidas, 6.0, {nome: 3.0})
        self.assertEqual(len(ctx.avisos), 1)
        self.assertIn(nome, ctx.avisos[0])

    def test_avisa_quando_passa_do_dobro_do_gravado(self):
        medidas = carregar_json("rapidos.json")
        gravado = sum(rapidos.segundos(medidas, n) for n in rapidos.escolhidos(medidas))
        ctx = mock.Mock(avisos=[])
        rapidos.avisar_do_tempo(ctx, medidas, gravado * 2.5, {})
        self.assertEqual(len(ctx.avisos), 1)

    def test_nao_avisa_dentro_do_gravado(self):
        ctx = mock.Mock(avisos=[])
        rapidos.avisar_do_tempo(ctx, carregar_json("rapidos.json"), 1.5, {})
        self.assertEqual(ctx.avisos, [])

    def test_tempos_da_saida(self):
        self.assertEqual(rapidos.tempos_da_saida("TEMPO a.b 0.250\nlixo\n"), {"a.b": 0.25})

    def test_o_push_confere_o_lint_externo(self):
        push = principal.verificacoes_do_modo(argparse.Namespace(modo="push", so=[], sem_testes=False))
        self.assertIn(principal.externos, push)
        self.assertIn(principal.autoria, push)


class ArquivosDoPush(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)
        self.repo.adicionar("velho.md", "velho\n")
        self.repo.commitar("base")
        self.repo.git("branch", "origin-main")
        self.repo.adicionar("novo.md", "novo\n")
        self.repo.adicionar("velho.md", "mudou\n")
        self.repo.commitar("trabalho")

    def test_so_o_que_mudou_contra_a_base(self):
        self.repo.adicionar("parado.md", "x\n")
        self.repo.git("commit", "-q", "-m", "mais")
        self.assertEqual(caminhos_do_push(self.repo.raiz, "origin-main"), {"novo.md", "velho.md", "parado.md"})

    def test_renomeado_entra(self):
        self.repo.adicionar("grande.md", "linha\n" * 50)
        self.repo.commitar("grande")
        self.repo.git("branch", "antes-do-rename")
        self.repo.git("mv", "grande.md", "renomeado.md")
        self.repo.commitar("renomeia")
        self.assertEqual(caminhos_do_push(self.repo.raiz, "antes-do-rename"), {"renomeado.md"})

    def test_alvos_do_contexto_sao_so_os_mudados(self):
        self.repo.git("branch", "meio", "HEAD~1")
        ctx = montar_contexto(self.repo.raiz, "push", "meio")
        self.assertEqual({e.caminho for e in ctx.alvos}, {"novo.md", "velho.md"})
        self.assertEqual(len(ctx.universo), 2)

    def test_sem_a_base_confere_tudo(self):
        ctx = montar_contexto(self.repo.raiz, "push", "origin/nao-existe")
        self.assertEqual(len(ctx.alvos), len(ctx.universo))


if __name__ == "__main__":
    unittest.main()
