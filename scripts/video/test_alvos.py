import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import alvos

ED = "Then you learned the language, and the module was deepened."
SEM_CANDIDATO = "So we go on and on."


def entrada(frase, **mudancas):
    return {"frase": frase, "forte": [], "alvos": [{"palavra": "learned", "padrao": "grammatical-endings"}], **mudancas}


def regras(*entradas):
    return [a.regra for a in alvos.conferir(list(entradas))]


class CandidatosDoTexto(unittest.TestCase):
    def test_consoante_final_antes_de_pausa(self):
        self.assertIn(("final-consonants", "wait"), alvos.candidatos("It takes a few minutes, so I will cut the wait."))

    def test_palavra_que_acaba_em_vogal_antes_de_pausa_nao_e_candidata(self):
        self.assertNotIn("final-consonants", {p for p, _ in alvos.candidatos("So we go, and then we see.")})

    def test_final_ed_e_final_s(self):
        achados = alvos.candidatos("You learned that the agent opens files.")
        self.assertIn(("grammatical-endings", "learned"), achados)
        self.assertIn(("grammatical-endings", "opens"), achados)

    def test_palavras_que_so_parecem_ed_ou_s_nao_entram(self):
        achados = {p for _, p in alvos.candidatos("We need this speed now, it was always so.")}
        self.assertFalse(achados & {"need", "this", "speed", "was", "always"})

    def test_palavra_forte_da_entrada_e_candidata(self):
        self.assertIn(("sentence-stress", "callers"), alvos.candidatos("Look at the callers.", {"forte": ["callers"]}))

    def test_frase_sem_candidato(self):
        self.assertEqual(alvos.candidatos(SEM_CANDIDATO), [])


class Trava(unittest.TestCase):
    def test_frase_com_alvos_passa(self):
        self.assertEqual(regras(entrada(ED)), [])

    def test_frase_sem_candidato_passa_sem_alvos(self):
        self.assertEqual(regras(entrada(SEM_CANDIDATO, alvos=[])), [])

    def test_mutante_tirar_os_alvos_de_frase_com_ed_reprova(self):
        achados = alvos.conferir([{k: v for k, v in entrada(ED).items() if k != "alvos"}])
        self.assertEqual([a.regra for a in achados], [alvos.REGRA])
        self.assertIn("learned (grammatical-endings)", achados[0].detalhe)

    def test_mutante_alvos_vazios_reprovam(self):
        self.assertEqual(regras(entrada(ED, alvos=[])), [alvos.REGRA])

    def test_mutante_alvo_com_palavra_fora_da_frase_reprova(self):
        self.assertEqual(regras(entrada(ED, alvos=[{"palavra": "callers", "padrao": "vowel-precision"}])), [alvos.REGRA])

    def test_mutante_padrao_fora_dos_cinco_reprova(self):
        self.assertEqual(regras(entrada(ED, alvos=[{"palavra": "learned", "padrao": "fluency"}])), [alvos.REGRA])

    def test_mutante_alvo_que_nao_e_objeto_reprova(self):
        self.assertEqual(regras(entrada(ED, alvos=["learned"])), [alvos.REGRA])

    def test_os_cinco_padroes_do_dono(self):
        self.assertEqual(len(alvos.PADROES), 5)


class Proposta(unittest.TestCase):
    def test_proposta_traz_alvos_e_ligacoes_e_passa_na_trava(self):
        proposta = alvos.propor([{"frase": "Look at the files that changed.", "forte": ["files"]}])
        self.assertEqual(alvos.conferir(proposta), [])
        self.assertIn(["look", "at"], proposta[0]["ligacoes"])
        self.assertIn({"palavra": "files", "padrao": "sentence-stress"}, proposta[0]["alvos"])

    def test_proposta_nao_apaga_o_que_o_dono_ja_marcou(self):
        marcado = [{"palavra": "learned", "padrao": "vowel-precision"}]
        self.assertEqual(alvos.propor([{"frase": ED, "alvos": marcado}])[0]["alvos"], marcado)


class ComPalavrasDificeis(unittest.TestCase):
    def test_palavra_dificil_da_frase_vira_alvo_de_vogal(self):
        proposta = alvos.propor([{"frase": "If I delete it, the callers are here."}], {"callers"})
        self.assertIn({"palavra": "callers", "padrao": "vowel-precision"}, proposta[0]["alvos"])

    def test_mutante_palavra_dificil_que_a_frase_nao_diz_nao_vira_alvo(self):
        proposta = alvos.propor([{"frase": "So we go on."}], {"callers"})
        self.assertNotIn("callers", [a["palavra"] for a in proposta[0]["alvos"]])

    def test_conferir_reprova_palavra_dificil_sem_alvo(self):
        frase = "If I delete it, the callers are here."
        achados = alvos.conferir([entrada(frase, alvos=[{"palavra": "delete", "padrao": "final-consonants"}])], {"callers"})
        self.assertEqual([a.detalhe[:34] for a in achados], ["palavra difícil 'callers' sem alvo"])

    def test_conferir_reprova_frase_so_com_palavra_dificil_e_sem_alvos(self):
        achados = alvos.conferir([{"frase": "Look at the callers", "alvos": []}], {"callers"})
        self.assertIn("callers (vowel-precision)", achados[0].detalhe)

    def test_mutante_conferir_com_alvo_da_palavra_dificil_passa(self):
        alvo = [{"palavra": "callers", "padrao": "vowel-precision"}]
        self.assertEqual(alvos.conferir([entrada("If I delete it, the callers are here.", alvos=alvo)], {"callers"}), [])

    def test_mutante_sem_a_lista_a_palavra_dificil_nao_reprova(self):
        alvo = [{"palavra": "delete", "padrao": "final-consonants"}]
        self.assertEqual(alvos.conferir([entrada("If I delete it, the callers are here.", alvos=alvo)]), [])

    def test_propor_le_a_lista_do_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            lista = os.path.join(pasta, "lista.json")
            with open(lista, "w", encoding="utf-8") as arquivo:
                json.dump({"palavras": [{"palavra": "callers"}]}, arquivo)
            self.assertEqual(alvos._dificeis(lista), {"callers"})
            self.assertEqual(alvos._dificeis(None), set())


class Ponta(unittest.TestCase):
    def rodar(self, entradas, *extra):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "prosodia.json")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                json.dump(entradas, arquivo)
            with mock.patch("sys.stdout") as tela:
                codigo = alvos.main([caminho, *(a.replace("PASTA", pasta) for a in extra)])
            return codigo, "".join(c.args[0] for c in tela.write.call_args_list), pasta, [p for p in os.listdir(pasta)]

    def test_sai_com_1_e_diz_a_frase(self):
        codigo, texto, *_ = self.rodar([{"frase": ED}])
        self.assertEqual(codigo, 1)
        self.assertIn("[alvos-de-pronuncia]", texto)

    def test_sai_com_0_com_alvos(self):
        self.assertEqual(self.rodar([entrada(ED)])[0], 0)

    def test_dificeis_na_linha_de_comando_faz_a_conferencia_reprovar(self):
        frase = "If I delete it, the callers are here."
        entradas = [entrada(frase, alvos=[{"palavra": "delete", "padrao": "final-consonants"}])]
        with tempfile.TemporaryDirectory() as pasta:
            lista = os.path.join(pasta, "lista.json")
            with open(lista, "w", encoding="utf-8") as arquivo:
                json.dump({"palavras": [{"palavra": "callers"}]}, arquivo)
            self.assertEqual(self.rodar(entradas)[0], 0)
            codigo, texto, *_ = self.rodar(entradas, "--dificeis", lista)
        self.assertEqual(codigo, 1)
        self.assertIn("palavra difícil 'callers' sem alvo", texto)

    def test_propor_grava_o_arquivo(self):
        *_, arquivos = self.rodar([{"frase": ED}], "--propor", "PASTA/proposta.json")
        self.assertIn("proposta.json", arquivos)

    def test_arquivo_que_nao_existe_sai_com_2(self):
        with mock.patch("sys.stderr"):
            self.assertEqual(alvos.main(["/nao/existe.json"]), 2)


if __name__ == "__main__":
    unittest.main()
