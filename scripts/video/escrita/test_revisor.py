import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import pessoal
from scripts.video import cli, regras
from scripts.video.escrita import comparar, conferencia, leitura, repetida, revisor, tabela

CENA = str(comparar.RAIZ / "scripts/video/prototipo_kit/cena_12.json")
PERSONA = "Zuleide Inventada, 61, cria abelhas em Marte e odeia siglas."
PAGAS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
CLAUDE_DE_MENTIRA = """#!{python}
import json, os, sys
from pathlib import Path
aqui = Path(__file__).parent
sistema = Path(sys.argv[sys.argv.index("--system-prompt-file") + 1]).read_text(encoding="utf-8") if "--system-prompt-file" in sys.argv else ""
visto = {{"argv": sys.argv[1:], "sistema": sistema, "texto": sys.stdin.read(), "pasta": os.listdir("."), "chaves": sorted(k for k in {pagas!r} if k in os.environ)}}
with open(aqui / "visto.jsonl", "a", encoding="utf-8") as arquivo:
    arquivo.write(json.dumps(visto) + "\\n")
feitas = len((aqui / "visto.jsonl").read_text(encoding="utf-8").splitlines())
if os.environ.get("FALHA_NA") == str(feitas):
    sys.exit(1)
if os.environ.get("SAI_COM"):
    sys.stdout.write((aqui / "resposta.json").read_text(encoding="utf-8"))
    sys.exit(int(os.environ["SAI_COM"]))
sys.stdout.write((aqui / "resposta.json").read_text(encoding="utf-8"))
"""


def item(regra, frase, melhor=""):
    return {"regra": regra, "frase": frase, "porque": "soa a manual", "melhor": melhor}


def resposta_de(itens):
    ditas = [{"pergunta": p, "resposta": "nao-se-aplica", "frase": "", "porque": "", "melhor": ""} for p in ("p-voz", "p-certeza")]
    return json.dumps({"respostas": ditas, "achados": itens})


class ComClaudeDeMentira(unittest.TestCase):
    FALAS = "Okay, you bake it."

    def setUp(self):
        pasta = self.enterContext(tempfile.TemporaryDirectory())
        self.pasta = Path(pasta)
        programa = self.pasta / "claude"
        programa.write_text(CLAUDE_DE_MENTIRA.format(python=sys.executable, pagas=PAGAS), encoding="utf-8")
        programa.chmod(0o755)
        ambiente = {k: v for k, v in os.environ.items() if k != "CI"}
        ambiente.update({"PATH": f"{pasta}{os.pathsep}{os.environ['PATH']}", pessoal.VARIAVEL: pasta, **dict.fromkeys(PAGAS, "chave-de-mentira")})
        self.enterContext(mock.patch.dict(os.environ, ambiente, clear=True))
        (self.pasta / "persona-de-teste.md").write_text("Baker, 61.", encoding="utf-8")
        (self.pasta / "ditas.md").write_text(self.FALAS, encoding="utf-8")
        self.configurar({})
        self.responder([])

    def configurar(self, dados):
        (self.pasta / "config.json").write_text(json.dumps({revisor.CHAVE_DA_PERSONA: "persona-de-teste.md", revisor.CHAVE_DAS_FALAS: "ditas.md", **dados}), encoding="utf-8")

    def responder(self, itens, erro=False):
        resultado = itens if isinstance(itens, str) else resposta_de(itens)
        (self.pasta / "resposta.json").write_text(json.dumps({"is_error": erro, "result": resultado}), encoding="utf-8")

    def rodar(self, *argv):
        saida = io.StringIO()
        argv = (*argv, "--modelo", "claude-opus-5-6") if argv[0] == "escrita" else argv
        with mock.patch("os.nice"), contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
            return cli.main(list(argv)), saida.getvalue()

    def vistos(self):
        return [json.loads(linha) for linha in (self.pasta / "visto.jsonl").read_text(encoding="utf-8").splitlines()]


class SessaoLimpa(ComClaudeDeMentira):
    def test_recebe_so_os_padroes_as_perguntas_e_o_texto_numa_pasta_vazia_e_sem_ferramenta(self):
        codigo, saida = self.rodar("escrita", CENA, "--tipo", "roteiro")
        visto = self.vistos()[0]
        self.assertEqual((codigo, visto["pasta"]), (0, []))
        self.assertEqual(visto["sistema"], revisor.instrucao("copy", revisor.Material("roteiro", "Baker, 61.", self.FALAS)))
        self.assertIn(revisor.PADROES.read_text(encoding="utf-8"), visto["sistema"])
        self.assertNotIn("## Lado spec", visto["sistema"])
        self.assertEqual(visto["argv"][visto["argv"].index("--tools") + 1], "")
        self.assertTrue({"--safe-mode", "--no-session-persistence"} <= set(visto["argv"]))
        texto = "\n".join(f.texto for f in leitura.ler(CENA, "roteiro"))
        self.assertEqual(visto["texto"], f"Tipo: roteiro\n<TEXTO>\n{texto}\n</TEXTO>\n")
        self.assertIn("0 achados", saida)

    def test_mutante_a_chave_da_api_paga_nunca_chega_ao_modelo(self):
        self.rodar("escrita", CENA, "--tipo", "roteiro")
        self.assertEqual(self.vistos()[0]["chaves"], [])
        with mock.patch.object(revisor, "DA_API_PAGA", ()):
            self.rodar("escrita", CENA, "--tipo", "roteiro")
        self.assertEqual(self.vistos()[-1]["chaves"], sorted(PAGAS))

    def test_mutante_saida_com_erro_do_claude_nao_passa_por_revisao_feita(self):
        with mock.patch.dict(os.environ, {"SAI_COM": "3"}):
            codigo, saida = self.rodar("escrita", CENA, "--tipo", "roteiro")
        self.assertEqual(codigo, 2)
        self.assertIn("revisão incompleta", saida)

    def test_no_ci_e_sem_login_sai_com_erro_e_diz_o_motivo(self):
        self.responder("Not logged in", erro=True)
        self.assertEqual(self.rodar("escrita", CENA, "--tipo", "roteiro")[0], 2)
        self.assertIn("Not logged in", self.rodar("escrita", CENA, "--tipo", "roteiro")[1])
        chamadas = len(self.vistos())
        with mock.patch.dict(os.environ, {"CI": "true"}):
            self.assertIn("não roda no CI", self.rodar("escrita", CENA, "--tipo", "roteiro")[1])
        self.assertEqual(len(self.vistos()), chamadas)


class Persona(ComClaudeDeMentira):
    def test_a_persona_do_caminho_configurado_chega_ao_revisor_e_nao_sai_na_tela(self):
        self.configurar({revisor.CHAVE_DA_PERSONA: "copy/persona.md"})
        (self.pasta / "copy").mkdir()
        (self.pasta / "copy" / "persona.md").write_text(PERSONA, encoding="utf-8")
        _codigo, saida = self.rodar("escrita", CENA, "--tipo", "roteiro")
        self.assertIn(f"<PERSONA>\n{PERSONA}\n</PERSONA>", self.vistos()[0]["sistema"])
        self.assertNotIn("Zuleide", " ".join(self.vistos()[0]["argv"]))
        self.assertIn("persona: lida", saida)
        self.assertNotIn("Zuleide", saida)

    def test_mutante_arquivo_apontado_que_nao_abre_sai_com_dois_e_guarda_os_avisos_do_codigo(self):
        torto = self.pasta / "torto.md"
        torto.write_bytes(b"\xff\xfe\xe9")
        for opcao in ("--persona", "--falas", "--spec"):
            for arquivo in (torto, self.pasta / "nao-existe.md"):
                with self.subTest(opcao, arquivo=arquivo.name):
                    codigo, saida = self.rodar("escrita", CENA, "--tipo", "roteiro", opcao, str(arquivo))
                    self.assertEqual(codigo, 2)
                    self.assertIn(arquivo.name, saida)
                    self.assertIn("só avisa, não barra", saida)
        self.assertFalse((self.pasta / "visto.jsonl").exists())

    def test_a_persona_citada_pelo_modelo_nao_sai_na_tela_nem_no_arquivo(self):
        persona, gravado = self.pasta / "persona.md", self.pasta / "rodadas.json"
        persona.write_text(PERSONA, encoding="utf-8")
        self.responder([item("unslop", PERSONA)])
        _codigo, tela = self.rodar("escrita", CENA, "--tipo", "roteiro", "--persona", str(persona))
        self.assertIn("não está no texto", tela)
        _codigo, tabela_na_tela = self.rodar("comparar-revisores", "--modelo", "claude-opus-5-6", "--persona", str(persona), "--saida", str(gravado))
        self.assertNotIn("Zuleide", tela + tabela_na_tela + gravado.read_text(encoding="utf-8"))


class Resposta(unittest.TestCase):
    TEXTO = "You can bake it now.\nThe agent opens one file."

    def test_achado_com_frase_do_texto_e_regra_conhecida_vale(self):
        achados, recusados, *_ = revisor.ler_resposta(resposta_de([item("escrita-4us", "The agent opens one file.", "The agent opens only app.py.")]), self.TEXTO)
        self.assertEqual(([a.regra for a in achados], recusados), (["escrita-4us"], []))

    def test_mutante_frase_ou_regra_inventada_e_recusada_e_a_troca_com_numero_novo_sai(self):
        achados, recusados, *_ = revisor.ler_resposta(resposta_de([item("escrita-4us", "Never said."), item("inventada", "You can bake it now."), item("unslop", "The agent opens one file.", "It opens 16 files.")]), self.TEXTO)
        self.assertEqual(len(recusados), 2)
        self.assertEqual([a.melhor for a in achados], ["sem troca segura: a do revisor inventou 16"])

    def test_a_prova_copiada_com_outra_caixa_vale_e_volta_como_no_texto(self):
        ditas = [{"pergunta": p, "resposta": "sim", "frase": "you can BAKE it now.", "porque": "x", "melhor": ""} for p in revisor.perguntas("copy")]
        revisao = revisor.ler_resposta(json.dumps({"respostas": ditas, "achados": [item("unslop", "the agent opens one file.")]}), self.TEXTO)
        self.assertEqual(({r.frase for r in revisao.respostas}, revisao.achados[0].frase, revisao.sem_prova), ({"You can bake it now."}, "The agent opens one file.", ()))

    def test_resposta_fora_do_formato_e_erro(self):
        for resposta in ("looks good!", '{"achados": []}', "[]", resposta_de([{"regra": "unslop"}])):
            with self.subTest(resposta), self.assertRaises(revisor.ErroDoRevisor):
                revisor.ler_resposta(resposta, self.TEXTO)


class GanchoForaDoPost(unittest.TestCase):
    def test_mutante_o_post_nao_recebe_a_pergunta_do_gancho_e_o_roteiro_recebe(self):
        for tipo, vai in (("post", False), ("roteiro", True), ("pagina", True)):
            with self.subTest(tipo):
                pedido = revisor.instrucao("funcao", revisor.Material(tipo))
                self.assertEqual("| `p-gancho` |" in pedido, vai)
                self.assertIn("| `p-util` |", pedido)

    def test_mutante_resposta_sobre_o_gancho_em_post_nao_conta(self):
        dada = json.dumps({"respostas": [{"pergunta": "p-gancho", "resposta": "nao", "frase": "You bake it now.", "porque": "x", "melhor": ""}], "achados": []})
        for tipo, contam in (("post", 0), ("roteiro", 1)):
            with self.subTest(tipo), mock.patch.object(revisor, "chamar", return_value=dada):
                self.assertEqual(len(revisor.revisar("funcao", "You bake it now.", "m", revisor.Material(tipo)).respostas), contam)


class Comparacao(ComClaudeDeMentira):
    MODELOS = ("claude-opus-5-6", "claude-fable-5-2")
    DOIS = ("--modelo", MODELOS[0], "--modelo", MODELOS[1])
    CASOS = json.loads(comparar.PLANTADOS.read_text(encoding="utf-8"))

    def test_todo_erro_plantado_entra_no_texto_e_cita_uma_regra_dos_padroes(self):
        conhecidas = [*revisor.regras_dos_padroes(), *revisor.perguntas("copy"), *revisor.perguntas("funcao")]
        for caso in self.CASOS:
            texto = comparar.plantar(caso)
            for planta in caso["plantas"]:
                with self.subTest(planta["erro"]):
                    self.assertIn(planta["erro"], texto)
                    self.assertIn(planta["regra"], conhecidas)

    def test_mutante_acerto_pede_a_frase_e_a_regra_e_o_resto_e_falso(self):
        plantas = [{"regra": "unslop", "erro": "A testament."}, {"regra": "escrita-4us", "erro": "Good stuff."}, {"regra": "escrita-4us", "erro": "Nice."}]
        achados = [revisor.Achado("unslop", "A testament.", "", ""), revisor.Achado("unslop", "Good stuff.", "", ""), revisor.Achado("unslop", "Fine line.", "", "")]
        nota = comparar.corrigir(plantas, revisor.Revisao(achados, ["citou"], 1.0))
        self.assertEqual([len(campo) for campo in nota], [1, 1, 1, 2])

    def test_mutante_pedaco_solto_da_frase_nao_conta_como_acerto(self):
        planta = [{"regra": "unslop", "erro": "This is a testament of our work here."}]
        for frase, acertos in (("of", 0), ("is a", 0), ("a testament of our work", 1), ("So. This is a testament of our work here.", 1)):
            with self.subTest(frase):
                nota = comparar.corrigir(planta, revisor.Revisao([revisor.Achado("unslop", frase, "", "")], [], 1.0))
                self.assertEqual(len(nota.acertos), acertos)

    def test_os_dois_revisores_leem_as_mesmas_falas_e_a_tabela_sai(self):
        saida_json = self.pasta / "rodadas.json"
        self.responder([item("escrita-4us", "And the agent works in a much better way.")])
        codigo, saida = self.rodar("comparar-revisores", *self.DOIS, "--saida", str(saida_json))
        self.assertEqual(codigo, 0)
        vistos = self.vistos()
        metade = len(vistos) // 2
        self.assertEqual([v["texto"] for v in vistos[:metade]], [v["texto"] for v in vistos[metade:]])
        self.assertEqual([v["argv"][2] for v in vistos[::metade]], list(self.MODELOS))
        plantados = sum(len(caso["plantas"]) for caso in self.CASOS)
        for modelo in self.MODELOS:
            self.assertIn(f"| {modelo} | 1 de {plantados} | 0 | {2 * len(self.CASOS) - 1} |", saida)
        self.assertNotIn("soa a manual", saida_json.read_text(encoding="utf-8"))

    def test_mutante_o_texto_bom_nao_tem_planta_e_todo_achado_nele_e_alarme_falso(self):
        bons = [c for c in self.CASOS if not c["plantas"]]
        self.assertGreaterEqual(len(bons), 2)
        nao = revisor.Resposta("p-voz", "nao", "Any line.", "", "")
        achado = revisor.Achado("unslop", "Any line.", "", "")
        self.assertEqual(comparar.corrigir([], revisor.Revisao([achado], [], 1.0, (nao,))).falsos, ["[unslop] Any line."])

    def test_a_rodada_que_falha_nao_leva_as_prontas(self):
        gravado = self.pasta / "rodadas.json"
        with mock.patch.dict(os.environ, {"FALHA_NA": "7"}):
            codigo, saida = self.rodar("comparar-revisores", *self.DOIS, "--saida", str(gravado))
        self.assertEqual((codigo, len(self.vistos())), (2, 7))
        self.assertEqual(len(json.loads(gravado.read_text(encoding="utf-8"))), 3)
        self.assertIn(f"| {self.MODELOS[0]} |", saida)

    def test_a_pasta_que_nao_existe_para_antes_da_primeira_chamada(self):
        codigo, saida = self.rodar("comparar-revisores", *self.DOIS, "--saida", str(self.pasta / "nao" / "rodadas.json"))
        self.assertEqual(codigo, 2)
        self.assertIn("a pasta", saida)
        self.assertFalse((self.pasta / "visto.jsonl").exists())


class Padroes(unittest.TestCase):
    TEXTO = revisor.PADROES.read_text(encoding="utf-8")

    def test_toda_regra_dos_padroes_mora_no_registro_e_toda_regra_de_escrita_esta_neles(self):
        registro = {r["id"] for r in regras.carregar()[0]["regras"]} | {"unslop"}
        nos_padroes = revisor.regras_dos_padroes()
        self.assertEqual(set(nos_padroes) - registro, set())
        self.assertEqual({r for r in registro if r.startswith("escrita-")} - set(nos_padroes) - {"escrita-sem-frase-picada", "escrita-pergunta-e-adverbio-livres"}, set())
        self.assertEqual(len(nos_padroes), len(set(nos_padroes)))

    def test_todo_comando_citado_existe(self):
        citados = {c.split()[0] for linha in self.TEXTO.splitlines() if linha.startswith("| `") for c in re.findall(r"`([^`]+)`", linha.rsplit("|", 2)[1])}
        self.assertEqual(citados, {"voz", "escrita"})
        self.assertIn("escrita", cli.DO_LACO)

    def test_cada_regra_diz_quem_confere(self):
        for linha in revisor.LINHA_DA_REGRA.finditer(self.TEXTO):
            inteira = self.TEXTO[linha.start():self.TEXTO.index("\n", linha.start())]
            self.assertRegex(inteira.rsplit("|", 2)[1], r"`(voz|escrita)|só leitura")


class JaExplicado(unittest.TestCase):
    EXPLICA = "The deletion test means you delete the file and check that nothing gets harder"
    DE_NOVO = "With the deletion test you delete a file and check if anything gets harder"
    USA = "So run the deletion test here first"

    def regras(self, *frases, todas=True):
        return [a.regra for a in conferencia.conferir([leitura.Frase(f"l{n}", f) for n, f in enumerate(frases)], "en", todas=todas).avisos]

    def test_explicar_de_novo_avisa_na_segunda_e_diz_onde_foi_a_primeira(self):
        self.assertEqual(self.regras(self.EXPLICA, self.USA, self.DE_NOVO), ["repetida"])
        aviso = conferencia.conferir([leitura.Frase("l1", self.EXPLICA), leitura.Frase("l9", self.DE_NOVO)], "en", todas=True).avisos[0]
        self.assertEqual(aviso.onde, "l9")
        self.assertIn(self.EXPLICA, aviso.detalhe)
        self.assertEqual(list(repetida.pares(["O cartão chega com tradução, pronúncia, áudio e imagem.", "Oi.", "O cartão traz tradução, pronúncia, áudio e imagem."], "pt")), [(2, 0)])

    def test_usar_o_termo_ja_explicado_passa(self):
        self.assertEqual(self.regras(self.EXPLICA, self.USA), [])

    def test_mutante_frase_que_traz_muita_coisa_nova_ou_e_muito_pequena_passa(self):
        nova = "The deletion test means you delete the file, run Playwright, open Chrome, read logs and call Maria"
        self.assertEqual(self.regras(self.EXPLICA, nova), [])
        self.assertEqual(self.regras("Click your red button", "Click your red button"), [])
        self.assertEqual(self.regras("Click your big red button twice", "Click your big red button twice"), ["repetida"])

    def test_mutante_a_regra_tirada_da_tabela_deixa_a_repeticao_passar(self):
        outras = tuple(r for r in tabela.REGRAS if r.id != "repetida")
        self.assertEqual(conferencia.conferir([leitura.Frase("a", self.EXPLICA), leitura.Frase("b", self.DE_NOVO)], "en", outras, todas=True).avisos, [])

    def test_fica_desligada_no_codigo_porque_erra_muito(self):
        self.assertEqual(self.regras(self.EXPLICA, self.DE_NOVO, todas=False), [])

    def test_cabecalho_do_markdown_nao_e_texto(self):
        self.assertEqual([f.texto for f in leitura.do_texto("---\nname: x\ndescription: Does things.\n---\n\nReal text.\n")], ["Real text."])
