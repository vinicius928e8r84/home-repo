import json
import shutil
import subprocess
import unittest
from pathlib import Path

FOTOS = Path(__file__).resolve().parent / "pagina_mudou" / "fotos.mjs"
RODAR = """
import { comFotos, faltaAqui, motivo, mudouNota, olhar, vazia } from %s;
const [nota, passos, aqui, pronta] = JSON.parse(process.argv[1]);
let agora = passos[0];
const esta = { nota, pronta, vistas: new Set(), viu: false, fotos: { ids: () => agora[0], pendentes: () => agora[1] } };
for (agora of passos) { olhar(esta); esta.nota = comFotos(esta, aqui); }
const n = esta.nota;
console.log(JSON.stringify({ nota: n, aqui: faltaAqui(n, aqui), vazia: vazia(n), mudou: mudouNota(n, nota), subindo: motivo(n, aqui, { temAlgo: true }), recusada: motivo(n, aqui, { recusa: "não abri.", temAlgo: true }), sumiu: motivo(n, aqui, {}) }));
"""


@unittest.skipUnless(shutil.which("node"), "precisa do node")
class Fotos(unittest.TestCase):
    def rodar(self, nota, *passos, aqui="celular", pronta=True):
        programa = RODAR % json.dumps(FOTOS.as_uri())
        r = subprocess.run(["node", "--input-type=module", "-e", programa, json.dumps([nota, passos, aqui, pronta])], capture_output=True, text=True, timeout=30, check=True)
        return json.loads(r.stdout)

    def test_a_imagem_entra_na_nota_enquanto_sobe_e_quando_chega(self):
        subindo = self.rodar({}, [[], 1])
        self.assertEqual((subindo["nota"], subindo["vazia"], subindo["mudou"]), ({"imagens": [], "faltaEm": ["celular"], "faltaImagem": True}, False, True))
        self.assertEqual(self.rodar({}, [[], 1], [["f"], 0])["nota"], {"imagens": ["f"], "faltaEm": [], "faltaImagem": False})

    def test_outro_aparelho_nao_da_baixa_na_imagem_que_nao_tem(self):
        nota = {"imagens": ["a"], "faltaEm": ["celular"], "faltaImagem": True}
        self.assertFalse(self.rodar(nota, [["a"], 0], aqui="pc")["mudou"])
        self.assertEqual(self.rodar(nota, [["a", "b"], 0], aqui="pc")["nota"], {**nota, "imagens": ["a", "b"]})
        self.assertIn("outro aparelho", self.rodar(nota, [["a"], 0], aqui="pc")["subindo"])

    def test_sem_ver_a_imagem_ninguem_da_baixa(self):
        for nota in ({"faltaImagem": True}, {"faltaImagem": True, "faltaEm": ["celular"]}):
            fim = self.rodar(nota, [[], 0])
            self.assertEqual((fim["nota"], fim["aqui"]), (nota, True))
            self.assertIn("não está mais neste aparelho", fim["sumiu"])

    def test_tirar_a_imagem_tira_da_nota_e_guarda_a_do_outro_aparelho(self):
        self.assertEqual(self.rodar({"imagens": ["a", "pc"]}, [["a"], 1], [[], 0])["nota"], {"imagens": ["pc"], "faltaEm": [], "faltaImagem": False})
        self.assertTrue(self.rodar({"imagens": ["a"], "texto": " "}, [["a"], 0], [[], 0])["vazia"])

    def test_so_a_imagem_ja_e_nota_e_ja_e_mudanca(self):
        fim = self.rodar({"faltaImagem": False}, [["a"], 0])
        self.assertEqual((fim["vazia"], fim["mudou"]), (False, True))
        cheia = {"imagens": ["a"], "faltaEm": ["pc"], "faltaImagem": True}
        self.assertTrue(self.rodar(cheia, [["a"], 1])["mudou"])

    def test_antes_de_carregar_as_salvas_nada_muda(self):
        self.assertFalse(self.rodar({"imagens": ["a"]}, [["velha"], 1], pronta=False)["mudou"])

    def test_diz_por_que_a_imagem_nao_subiu(self):
        fim = self.rodar({}, [[], 1])
        self.assertEqual(fim["subindo"], "ainda está subindo")
        self.assertEqual(fim["recusada"], "foi recusada: não abri. Abra a nota e tire a imagem")


if __name__ == "__main__":
    unittest.main()
