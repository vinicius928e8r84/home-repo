import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import aprovado, candidatas_entrada


class Leitor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = self.tmp.name
        self.addCleanup(self.tmp.cleanup)
        self.escrever("resposta.md", "ok")
        self.video = self.escrever("corte.mp4", "video")
        self.sha = aprovado.sha256_do_arquivo(self.video)

    def escrever(self, nome, texto):
        caminho = os.path.join(self.pasta, nome)
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)
        return caminho

    def fonte(self):
        return {"arquivo": "resposta.md", "quando": "2026-12-16"}

    def base(self):
        return {
            "edicao_aprovada": {"arquivo": self.video, "sha256": self.sha, "falas": "falas.json", "fonte": self.fonte()},
            "soltas": [{"id": "a", "cena": 1, "texto": "so what the hell", "fonte": self.fonte()}],
            "animacoes": [],
            "visuais": [],
            "remocoes": [],
        }

    def congelar(self, sha=None):
        falas = {"sha256": sha or self.sha, "falas": [{"n": 1, "texto": "one two three", "de": 1.0, "ate": 2.0}]}
        self.escrever("falas.json", json.dumps(falas))

    def ler(self, dados):
        return aprovado.ler(self.escrever("aprovado.json", json.dumps(dados)))

    def test_arquivo_completo_nao_tem_problema_e_traz_as_falas(self):
        self.congelar()
        lido = self.ler(self.base())
        self.assertEqual(lido.problemas, [])
        self.assertEqual([f["n"] for f in lido.falas], [1])
        self.assertEqual(lido.soltas[0]["id"], "a")

    def test_mutante_entrada_sem_fonte_ou_com_fonte_inexistente_reprova(self):
        self.congelar()
        dados = self.base()
        del dados["soltas"][0]["fonte"]
        self.assertEqual(self.ler(dados).problemas, ["soltas/a: sem fonte: diga o arquivo com a resposta do dono e a data"])
        dados["soltas"][0]["fonte"] = {"arquivo": "nao-existe.md", "quando": "2026-12-16"}
        self.assertEqual(self.ler(dados).problemas, ["soltas/a: a fonte nao-existe.md não existe"])
        dados = self.base()
        dados["animacoes"] = [{"id": "x", "fonte": {"arquivo": "nao-existe.md"}}]
        self.assertEqual(self.ler(dados).problemas_de("animacoes"), ["animacoes/x: a fonte nao-existe.md não existe"])
        dados = self.base()
        del dados["edicao_aprovada"]["fonte"]
        self.assertTrue(any(p.startswith("edicao_aprovada: sem fonte") for p in self.ler(dados).problemas))

    def test_falas_nao_congeladas_ou_de_outro_video_reprovam(self):
        self.assertTrue(any("ainda não foram congeladas" in p for p in self.ler(self.base()).problemas))
        self.congelar(sha="0" * 64)
        self.assertTrue(any("outro vídeo" in p for p in self.ler(self.base()).problemas))

    def test_video_que_mudou_depois_de_aprovado_reprova(self):
        self.congelar()
        self.escrever("corte.mp4", "outro")
        self.assertTrue(any("mudou depois de aprovada" in p for p in self.ler(self.base()).problemas))

    def test_mutante_caminho_com_til_como_no_exemplo_nao_desliga_a_trava(self):
        self.congelar()
        dados = self.base()
        dados["edicao_aprovada"].update(arquivo="~/corte.mp4", fonte={"arquivo": "~/resposta.md"})
        with mock.patch.dict(os.environ, HOME=self.pasta, USERPROFILE=self.pasta):
            self.assertEqual(self.ler(dados).problemas, [])
            self.escrever("corte.mp4", "outro")
            self.assertTrue(any("mudou depois de aprovada" in p for p in self.ler(dados).problemas))

    def test_remocao_com_alvo_que_nao_existe_reprova(self):
        self.congelar()
        dados = self.base()
        dados["remocoes"] = [{"alvo": "soltas/a", "fonte": self.fonte()}, {"alvo": "falas/1", "fonte": self.fonte()}]
        lido = self.ler(dados)
        self.assertEqual(lido.problemas, [])
        self.assertEqual(lido.removidos(), {"soltas/a", "falas/1"})
        dados["remocoes"] = [{"alvo": "soltas/b", "fonte": self.fonte()}, {"alvo": "falas/9", "fonte": self.fonte()}]
        self.assertEqual(len(self.ler(dados).problemas), 2)

    def test_lista_que_nao_e_lista_de_objetos_e_id_repetido_reprovam(self):
        self.congelar()
        dados = self.base()
        dados["visuais"] = ["texto solto"]
        self.assertEqual(self.ler(dados).problemas, ["visuais/: precisa ser uma lista de objetos"])
        dados = self.base()
        dados["soltas"].append(dict(dados["soltas"][0]))
        self.assertEqual(self.ler(dados).problemas, ["soltas/a: id repetido"])

    def test_arquivo_que_nao_e_json_levanta_erro_com_o_caminho(self):
        caminho = self.escrever("ruim.json", "[1")
        with self.assertRaises(ValueError) as erro:
            aprovado.ler(caminho)
        self.assertIn("ruim.json", str(erro.exception))

    def test_candidatas_recebe_as_soltas_depois_das_frases_do_roteiro(self):
        self.congelar()
        caminho = self.escrever("aprovado.json", json.dumps(self.base()))
        frases = [{"id": 1, "cena": 1, "titulo": "Abertura", "frase": "Everybody talks."}]
        juntas = candidatas_entrada.juntar_soltas(frases, caminho)
        self.assertEqual([(f["id"], f["frase"]) for f in juntas], [(1, "Everybody talks."), (2, "so what the hell")])
        self.assertEqual(juntas[1]["titulo"], "solta a")

    def test_candidatas_nao_aceita_solta_sem_fonte(self):
        dados = self.base()
        del dados["soltas"][0]["fonte"]
        caminho = self.escrever("aprovado.json", json.dumps(dados))
        with self.assertRaises(ValueError) as erro:
            candidatas_entrada.juntar_soltas([], caminho)
        self.assertIn("sem fonte", str(erro.exception))


if __name__ == "__main__":
    unittest.main()
