import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import agy_contas, pessoal
from scripts.video import cli
from scripts.video.escrita import neon, revisor

AGY_DE_MENTIRA = """#!{python}
import json, os, sys
from pathlib import Path
aqui = Path(__file__).parent
with open(aqui / "visto.jsonl", "a", encoding="utf-8") as arquivo:
    pedido = json.loads(sys.stdin.read())["message"]["content"]
    arquivo.write(json.dumps({{"argv": sys.argv[1:], "pedido": pedido, "pasta": os.listdir("."), "casa": os.environ["HOME"]}}) + "\\n")
texto = (aqui / "resposta.json").read_text(encoding="utf-8")
if texto.startswith("{{"):
    dados = json.loads(texto)
    corpo = json.loads(dados["response"])
    corpo["respostas"] = [r for r in corpo["respostas"] if "| `" + r["pergunta"] + "` |" in pedido]
    texto = json.dumps({{"event": "init"}}) + "\\n" + json.dumps({{"event": "result", "result": {{**dados, "response": json.dumps(corpo)}}}}) + "\\n"
sys.stdout.write(texto)
"""
POST = "I baked a loaf and it came out flat\n\nYou should wait ten minutes"
FRASE = "You should wait ten minutes"


def respostas(**trocas):
    base = {p: {"pergunta": p, "resposta": "sim", "frase": FRASE, "porque": "está lá", "melhor": ""} for lado in (*revisor.LADOS, revisor.VOLTA) for p in revisor.perguntas(lado)}
    for nome, muda in trocas.items():
        base[nome.replace("_", "-")].update(muda)
    return list(base.values())


class RevisorNeon(unittest.TestCase):
    def setUp(self):
        self.casa = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.casa / "bin").mkdir()
        programa = self.casa / "bin" / "agy"
        programa.write_text(AGY_DE_MENTIRA.format(python=sys.executable), encoding="utf-8")
        programa.chmod(0o755)
        ambiente = {k: v for k, v in os.environ.items() if k != "CI"}
        ambiente.update({"AGY_HOME": str(self.casa), pessoal.VARIAVEL: str(self.casa)})
        self.enterContext(mock.patch.dict(os.environ, ambiente, clear=True))
        self.post = self.casa / "post.md"
        self.post.write_text(POST, encoding="utf-8")
        (self.casa / "persona.md").write_text("Baker, 61.", encoding="utf-8")
        (self.casa / "ditas.md").write_text("Okay, you bake it.", encoding="utf-8")
        self.configurar({revisor.CHAVE_DA_PERSONA: "persona.md", revisor.CHAVE_DAS_FALAS: "ditas.md"})
        self.responder(respostas(), [])

    def configurar(self, dados):
        (self.casa / "config.json").write_text(json.dumps(dados), encoding="utf-8")

    def responder(self, ditas, achados, status="SUCCESS"):
        corpo = json.dumps({"respostas": ditas, "achados": achados})
        (self.casa / "bin" / "resposta.json").write_text(json.dumps({"status": status, "response": corpo}), encoding="utf-8")

    def rodar(self, *extras):
        saida = io.StringIO()
        with mock.patch("os.nice"), contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
            return cli.main(["escrita", str(self.post), "--tipo", "post", *extras]), saida.getvalue()

    def vistos(self):
        return [json.loads(linha) for linha in (self.casa / "bin" / "visto.jsonl").read_text(encoding="utf-8").splitlines()]

    def test_os_tres_lados_rodam_no_neon_em_sessoes_novas_e_cada_um_so_ve_o_seu(self):
        for nome, corpo in (("spec", "Precisa ter: o tempo do forno."), ("falas", "So, you wait, right?")):
            (self.casa / f"{nome}.md").write_text(corpo, encoding="utf-8")
        self.rodar("--spec", str(self.casa / "spec.md"), "--falas", str(self.casa / "falas.md"))
        da_spec, da_copy, da_funcao, da_volta = (v["pedido"] for v in self.vistos())
        for visto in self.vistos():
            argv = visto["argv"]
            self.assertEqual((visto["pasta"], argv[argv.index("--model") + 1]), ([], neon.MODELO))
            self.assertFalse({"--continue", "-c", "--conversation", "--dangerously-skip-permissions"} & set(argv))
        self.assertIn("<SPEC>\nPrecisa ter: o tempo do forno.\n</SPEC>", da_spec)
        self.assertNotIn(revisor.PADROES.read_text(encoding="utf-8"), da_spec)
        self.assertNotIn("o tempo do forno", da_copy + da_funcao + da_volta)
        self.assertIn("| `p-agora` |", da_volta)
        self.assertFalse([anexo for anexo in ("<PERSONA>", "<FALAS_REAIS>") if anexo in da_volta])
        self.assertIn(revisor.IDENTIDADE.read_text(encoding="utf-8"), da_funcao)
        self.assertNotIn(revisor.PADROES.read_text(encoding="utf-8"), da_funcao)
        for parte in (revisor.PADROES.read_text(encoding="utf-8"), "<FALAS_REAIS>\nSo, you wait, right?\n</FALAS_REAIS>", "frente a frente, com uma pessoa?", FRASE):
            self.assertIn(parte, da_copy)

    def test_sem_spec_o_lado_spec_nao_roda_e_a_falta_aparece(self):
        codigo, saida = self.rodar()
        self.assertEqual((codigo, len(self.vistos())), (0, 3))
        self.assertIn("lado spec: não rodou, falta --spec", saida)
        self.assertIn(f"{len(revisor.perguntas('copy'))} sim, 0 nao", saida)

    def test_mutante_sem_persona_ou_sem_falas_nao_ha_resultado_de_voz(self):
        inteira = {revisor.CHAVE_DA_PERSONA: "persona.md", revisor.CHAVE_DAS_FALAS: "ditas.md"}
        (self.casa / "vazio.md").write_text(" \n", encoding="utf-8")
        for chave in inteira:
            for dados in ({k: v for k, v in inteira.items() if k != chave}, {**inteira, chave: "nao-existe.md"}, {**inteira, chave: "vazio.md"}):
                with self.subTest(chave, dados=dados):
                    self.configurar(dados)
                    codigo, saida = self.rodar()
                    self.assertEqual(codigo, 2)
                    faltou = [parte for parte in ("não há resultado de voz", chave, "--falas", "só avisa, não barra") if parte not in saida]
                    self.assertEqual((faltou, "lado copy" in saida), ([], False))
        self.assertFalse((self.casa / "bin" / "visto.jsonl").exists())
        self.assertEqual(self.rodar("--so-codigo")[0], 0)

    def test_mutante_persona_falas_e_texto_vao_pela_entrada_e_nunca_no_argumento(self):
        self.rodar()
        self.assertEqual(["Baker, 61." in visto["pedido"] for visto in self.vistos()], [True, True, False])
        for visto in self.vistos():
            for parte in ("Baker, 61.", "Okay, you bake it.", FRASE):
                self.assertNotIn(parte, " ".join(visto["argv"]))

    def test_mutante_lado_sem_nenhuma_resposta_valida_e_revisao_incompleta(self):
        so_copy = [r for r in respostas() if r["pergunta"] in revisor.perguntas("copy")]
        for ditas, vazios in (([], 3), ([{**r, "frase": "Not in there."} for r in respostas()], 3), (so_copy, 2)):
            with self.subTest(ditas=len(ditas), vazios=vazios):
                self.responder(ditas, [{"regra": "unslop", "frase": FRASE, "porque": "soa a manual", "melhor": ""}])
                codigo, saida = self.rodar()
                self.assertEqual((codigo, saida.count("nenhuma pergunta teve resposta válida")), (2, vazios))
                self.assertIn("revisão incompleta", saida)
                self.assertIn(f"[unslop] {FRASE}", saida)

    def test_mutante_dois_nao_no_lado_volta_devolvem_o_post_e_um_so_nao(self):
        nao = {"resposta": "nao"}
        for trocas, esperado in (({}, 0), ({"p_agora": nao}, 0), ({"p_agora": nao, "p_espanto": nao}, 1), ({"p_voz": nao, "p_util": nao}, 0)):
            with self.subTest(trocas=list(trocas)):
                self.responder(respostas(**trocas), [])
                codigo, saida = self.rodar()
                self.assertEqual((codigo, "VOLTA: não leve ao dono" in saida), (esperado, bool(esperado)))

    def test_mutante_volta_com_pergunta_sem_resposta_e_revisao_incompleta(self):
        self.responder([r for r in respostas() if r["pergunta"] != "p-espanto"], [])
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 2)
        self.assertIn("faltou resposta válida", saida)

    def test_mutante_so_o_post_passa_pelo_lado_volta(self):
        self.responder(respostas(p_agora={"resposta": "nao"}, p_espanto={"resposta": "nao"}), [])
        codigo, saida = self.rodar("--tipo", "pagina")
        self.assertEqual((codigo, "lado volta" in saida), (0, False))

    def gravar_notas(self, dados):
        arquivo = self.casa / "notas.json"
        arquivo.write_text(dados if isinstance(dados, str) else json.dumps(dados), encoding="utf-8")
        return str(arquivo)

    def test_mutante_o_comando_entrega_as_notas_dele_as_regras(self):
        self.post.write_text("The bread is a rock.", encoding="utf-8")
        notas = self.gravar_notas({"pares": [{"id": "n-1", "trecho": "The bread is a rock.", "nota_do_dono": "Muda."}]})
        self.assertIn("[nota-atendida]", self.rodar("--so-codigo", "--revisoes", notas)[1])
        self.assertNotIn("[nota-atendida]", self.rodar("--so-codigo")[1])

    def test_mutante_o_comando_entrega_a_metafora_da_spec_as_regras(self):
        spec = self.casa / "spec.md"
        spec.write_text("## Metáfora\n\n- Palavras: wall\n- Última cena: The lamp\n", encoding="utf-8")
        self.post.write_text("### 1. The lamp\n\n**Fala**\n\n- The wall holds the bulb.\n\n### 2. The code\n\n**Fala**\n\n- You touch the wall.\n", encoding="utf-8")
        self.assertIn("linha 11: [metafora]", self.rodar("--so-codigo", "--tipo", "roteiro", "--spec", str(spec))[1])
        self.assertNotIn("[metafora]", self.rodar("--so-codigo", "--tipo", "roteiro")[1])

    def test_mutante_o_comando_separa_a_frase_que_ele_aprovou(self):
        self.responder(respostas(), [{"regra": "unslop", "frase": FRASE, "porque": "soa a manual", "melhor": ""}])
        saida = self.rodar("--revisoes", self.gravar_notas({"aprovados": [{"texto": [FRASE]}]}))[1]
        self.assertIn(f"[unslop] {revisor.FICA}: {FRASE}", saida)
        self.assertNotIn(revisor.FICA, self.rodar()[1])

    def test_mutante_notas_ilegiveis_sao_revisao_incompleta(self):
        codigo, saida = self.rodar("--revisoes", self.gravar_notas("{torto"))
        self.assertEqual(codigo, 2)
        self.assertIn("revisão incompleta", saida)

    def test_o_nao_e_o_achado_saem_com_a_linha_e_a_regra(self):
        self.responder(respostas(p_voz={"resposta": "nao"}), [{"regra": "unslop", "frase": FRASE, "porque": "soa a manual", "melhor": ""}])
        saida = self.rodar()[1]
        self.assertIn(f"linha 3: [p-voz: não] {FRASE}", saida)
        self.assertIn(f"linha 3: [unslop] {FRASE}", saida)

    def test_mutante_sim_sem_prova_e_pergunta_pulada_aparecem_como_recusados(self):
        ditas = [r for r in respostas(p_humano={"frase": "Never said."}) if r["pergunta"] != "p-voz"]
        self.responder(ditas, [])
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 0)
        self.assertIn("p-humano: “sim” sem uma frase do texto que prove", saida)
        self.assertIn("p-voz: ficou sem resposta", saida)

    def test_neon_fora_do_ar_ou_sem_cota_sai_com_2_e_nao_troca_de_modelo(self):
        self.responder([], [], status="ERROR")
        self.assertEqual(self.rodar()[0], 2)
        sem_cota = "RESOURCE_EXHAUSTED Resets in 1h2m3s"
        for dito in (sem_cota, " " + json.dumps({"event": "result", "result": {"status": "ERROR", "response": "", "error": sem_cota}})):
            (self.casa / "bin" / "resposta.json").write_text(dito, encoding="utf-8")
            with self.subTest(dito), mock.patch.object(agy_contas, "registrar"):
                codigo, saida = self.rodar()
                self.assertEqual(codigo, 2)
                self.assertIn("Gemini sem cota", saida)
                self.assertNotIn("claude", saida)

    def test_no_ci_nao_chama_e_pedido_grande_demais_diz_o_motivo(self):
        with mock.patch.dict(os.environ, {"CI": "true"}):
            self.assertIn("não roda no CI", self.rodar()[1])
        with mock.patch.object(neon, "BYTES_DO_PEDIDO", 10):
            self.assertIn("revise o texto em partes", self.rodar()[1])
        self.assertFalse((self.casa / "bin" / "visto.jsonl").exists())


class PastaDoRevisor(unittest.TestCase):
    def test_mutante_cada_um_dos_quatro_us_tem_a_sua_pergunta(self):
        self.assertLessEqual({"p-urgente", "p-util", "p-so-ele", "p-especifica"}, set(revisor.perguntas("funcao")))

    def test_mutante_as_duas_regras_da_identidade_tem_a_sua_pergunta(self):
        recebe = revisor.instrucao("funcao", revisor.Material("roteiro"))
        self.assertLessEqual({"p-so-ele", "p-certeza"}, set(revisor.perguntas("funcao")))
        for regra in ("mostrando por dentro a própria software factory", "Falar como quem já sabe tudo (regra dele"):
            with self.subTest(regra):
                self.assertIn(regra, recebe)

    def test_as_perguntas_tem_nome_unico_e_a_pasta_aponta_para_os_padroes(self):
        nomes = [*revisor.perguntas("spec"), *revisor.perguntas("copy")]
        self.assertEqual(revisor.perguntas("copy")[0], "p-voz")
        self.assertEqual((len(nomes), all(n.startswith("p-") for n in nomes)), (len(set(nomes)), True))
        ponteiro = (revisor.PERGUNTAS.parent / "padroes-de-copy.md").read_text(encoding="utf-8")
        self.assertIn("(../padroes-de-copy.md)", ponteiro)
        self.assertEqual(revisor.LINHA_DA_REGRA.findall(ponteiro), [])


if __name__ == "__main__":
    unittest.main()
