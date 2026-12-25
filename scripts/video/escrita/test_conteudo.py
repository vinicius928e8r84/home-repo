import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import pessoal
from scripts.video import cli
from scripts.video.escrita import conteudo, revisor

PAO = "### Bread (Pão)\n\n**Fala**\n\n- Bake the bread now.  \n  *Asse o pão agora.*\n\n**Pedido ao agente**\n\n> Set up MyOven in this kitchen.\n"
MEL = "### Honey (Mel)\n\n**Fala**\n\n- Open the jar with your hand.  \n  *Abra o pote com a mão.*\n"
TEXTO = f"# Kitchen\n\n{PAO}\n{MEL}"
NO_PAO = {"pergunta": "p-qualquer-projeto", "resposta": "nao", "frase": "Set up MyOven in this kitchen.", "porque": "nem todos têm", "melhor": ""}
NO_MEL = {"regra": "p-obvio", "frase": "Open the jar with your hand.", "porque": "todos sabem", "melhor": ""}
DO_CONTEUDO = json.dumps({"respostas": [NO_PAO], "achados": [NO_MEL]})


def modelo_de_mentira(_modelo, sistema, _texto):
    if "## Lado conteudo" in sistema:
        return DO_CONTEUDO
    return json.dumps({"respostas": [{"pergunta": p, "resposta": "nao-se-aplica", "frase": "", "porque": "", "melhor": ""} for p in ("p-voz", "p-certeza", "p-promessa", "p-pedido-normal")], "achados": []})


class LadoConteudo(unittest.TestCase):
    def rodar(self, nome="roteiro.md", tipo="roteiro", antes=None, spec=None):
        saida = io.StringIO()
        with tempfile.TemporaryDirectory() as pasta, mock.patch("os.nice"), mock.patch.dict("os.environ", {"CI": "", pessoal.VARIAVEL: pasta}), mock.patch.object(revisor, "chamar", side_effect=modelo_de_mentira) as chamar:
            Path(pasta, nome).write_text(TEXTO, encoding="utf-8")
            Path(pasta, "dele.md").write_text("Okay, you bake it.", encoding="utf-8")
            Path(pasta, "config.json").write_text(json.dumps({revisor.CHAVE_DA_PERSONA: "dele.md", revisor.CHAVE_DAS_FALAS: "dele.md"}), encoding="utf-8")
            opcoes = []
            for opcao, texto in (("--antes", antes), ("--spec", spec)):
                if texto is not None:
                    Path(pasta, f"{opcao[2:]}.md").write_text(texto, encoding="utf-8")
                    opcoes += [opcao, str(Path(pasta, f"{opcao[2:]}.md"))]
            with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
                codigo = cli.main(["escrita", str(Path(pasta, nome)), "--tipo", tipo, *opcoes])
        return codigo, saida.getvalue(), [c.args for c in chamar.call_args_list if "## Lado conteudo" in c.args[1]]

    def test_ve_o_pedido_e_a_spec_sem_a_traducao_e_diz_a_cena(self):
        codigo, saida, chamadas = self.rodar(spec="Ele quer pão.")
        (_modelo, sistema, texto), = chamadas
        self.assertEqual(codigo, 0)
        self.assertIn("> Set up MyOven", texto)
        self.assertNotIn("Asse o pão", texto)
        self.assertIn("<SPEC>\nEle quer pão.\n</SPEC>", sistema)
        self.assertNotIn("Okay, you bake it.", sistema)
        self.assertIn("cena “Bread (Pão)”: [p-qualquer-projeto: não]", saida)
        self.assertIn("cena “Honey (Mel)”: [p-obvio]", saida)

    def test_mutante_com_antes_so_avisa_na_cena_que_mudou(self):
        _codigo, saida, _chamadas = self.rodar(antes=TEXTO.replace("MyOven", "an oven"))
        self.assertIn("[p-qualquer-projeto: não]", saida)
        self.assertNotIn("[p-obvio]", saida)
        _codigo, saida, _chamadas = self.rodar(antes=TEXTO.replace("jar", "pot"))
        self.assertNotIn("[p-qualquer-projeto: não]", saida)
        self.assertIn("[p-obvio]", saida)

    def test_sem_cena_mudada_nem_chama_o_modelo(self):
        so_a_traducao = TEXTO.replace("*Asse o pão agora.*", "*Asse já.*")
        codigo, saida, chamadas = self.rodar(antes=so_a_traducao)
        self.assertEqual((codigo, chamadas), (0, []))
        self.assertIn("nenhuma cena mudou", saida)

    def test_so_vale_para_roteiro_em_markdown(self):
        self.assertEqual(self.rodar(tipo="post")[2], [])
        self.assertTrue(conteudo.vale("a.md", "roteiro"))
        self.assertFalse(conteudo.vale("a.json", "roteiro"))


if __name__ == "__main__":
    unittest.main()
