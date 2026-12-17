import contextlib
import io
import json
import os
import tempfile
import unittest

from scripts.video import voz_perfil_medir as medir


def palavras(texto, comeco=0.0, passo=0.4, salto=None):
    saida, tempo = [], comeco
    for n, palavra in enumerate(texto.split()):
        if salto and n in salto:
            tempo += salto[n]
        saida.append({"s": round(tempo, 2), "e": round(tempo + 0.3, 2), "w": palavra, "p": 0.9})
        tempo += passo
    return saida


def gravar(pasta, nome, dados):
    caminho = os.path.join(pasta, nome)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo)
    return caminho


def whisper(*frases):
    return {"frases": [{"inicio": 0, "fim": 1, "texto": "x", "palavras": [{"inicio": s, "fim": e, "palavra": w} for s, e, w in frase]} for frase in frases]}


class MedirAFala(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)

    def frases(self, texto, **opcoes):
        caminho = gravar(self.pasta.name, "p.json", palavras(texto, **opcoes))
        return [" ".join(p for _i, _f, p in frase) for frase in medir.frases_limpas([caminho])]

    def test_a_frase_fecha_na_pontuacao_ou_numa_pausa_de_um_segundo(self):
        self.assertEqual(self.frases("So look here. Now open it?"), ["So look here.", "Now open it?"])
        self.assertEqual(self.frases("So look here now open it", salto={3: 1.0}), ["So look here", "now open it"])
        self.assertEqual(self.frases("So look here now open it", salto={3: 0.8}), ["So look here now open it"])

    def test_a_frase_suja_fica_fora_da_conta(self):
        self.assertEqual(self.frases("Take one."), [])
        self.assertEqual(self.frases("Take 2."), [])
        self.assertEqual(self.frases("Eu não sou muito fã."), [])
        self.assertEqual(self.frases("and the file and the file is big."), [])
        self.assertEqual(self.frases("So open the file. So open the file."), ["So open the file."])
        self.assertEqual(self.frases("So the file is a file."), ["So the file is a file."])

    def test_o_recomeco_so_conta_dentro_da_janela_de_dez_palavras(self):
        longe = "so the file is big and I have one more thing here the file is big"
        self.assertEqual(self.frases(longe + "."), [longe + "."])
        self.assertEqual(self.frases("so the file is big so the file is big."), [])

    def test_trechos_sem_pausa_contam_palavras_ate_cada_pausa_de_tres_decimos(self):
        frase = [(0, 0.3, "a"), (0.3, 0.6, "b"), (0.9, 1.2, "c"), (1.2, 1.5, "d"), (1.5, 1.8, "e")]
        self.assertEqual(medir.trechos_sem_pausa(frase), [2, 3])
        justo = [(0, 0.3, "a"), (0.59, 0.9, "b")]
        self.assertEqual(medir.trechos_sem_pausa(justo), [2])

    def test_percentil_pega_o_valor_da_posicao(self):
        self.assertEqual([medir.percentil(list(range(1, 11)), q) for q in (0.1, 0.5, 0.9)], [2, 6, 10])
        self.assertEqual(medir.percentil([5], 0.9), 5)

    def test_contracoes_contam_a_forma_curta_e_a_cheia(self):
        self.assertEqual(medir.contracoes(["we don't know", "we do not know it", "i am sure i'm here"]), (2, 2))
        self.assertEqual(medir.contracoes(["we go"]), (0, 0))

    def test_o_perfil_sai_com_os_numeros_da_fala(self):
        a = gravar(self.pasta.name, "a.json", palavras("So look here? Now you see it. Okay it's fine."))
        b = gravar(self.pasta.name, "b.json", whisper(
            [(0, 0.3, "So"), (0.3, 0.6, "just"), (0.6, 0.9, "do"), (0.9, 1.2, "you"), (1.2, 1.5, "see?")],
            [(3, 3.3, "Right"), (3.3, 3.6, "now"), (3.6, 3.9, "I"), (3.9, 4.2, "don't"), (4.2, 4.5, "know.")],
        ))
        perfil = medir.perfil_da_fala([a, b], {"estado": "e", "parte": {"x": 1}})
        self.assertEqual((perfil["estado"], perfil["parte"]), ("e", {"x": 1}))
        fala = perfil["fala"]
        self.assertEqual(fala["frases"], 5)
        self.assertEqual(fala["palavras"], 5 * 0 + len("So look here? Now you see it. Okay it's fine.".split()) + 10)
        self.assertEqual(fala["pergunta"], 0.4)
        self.assertEqual(fala["com_you"], 0.4)
        self.assertEqual(fala["contracao"], 1.0)
        self.assertEqual(set(fala["apoio_por_mil"]), set(medir.PALAVRAS_DE_APOIO))
        self.assertGreater(fala["apoio_por_mil"]["so"], 0)
        self.assertEqual(fala["frase"]["p50"], 4)

    def test_o_vocabulario_guarda_so_a_palavra_dita_cinco_vezes_ou_mais(self):
        arquivo = gravar(self.pasta.name, "v.json", palavras(" ".join(f"So open the file {n}." for n in "abcde") + " Then close the door."))
        perfil = medir.perfil_da_fala([arquivo], {})
        self.assertEqual(perfil["vocabulario"], ["file", "open", "so", "the"])

    def test_o_comando_grava_o_perfil_e_mostra_a_fala(self):
        arquivo = gravar(self.pasta.name, "v.json", palavras("So open the file now. Do you see it?"))
        perfil = gravar(self.pasta.name, "perfil.json", {"estado": "e"})
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            codigo = medir.main([perfil, arquivo])
        self.assertIn('"frases": 2', saida.getvalue())
        self.assertEqual(codigo, 0)
        with open(perfil, encoding="utf-8") as lido:
            gravado = json.load(lido)
        self.assertEqual((gravado["estado"], gravado["fala"]["frases"]), ("e", 2))


if __name__ == "__main__":
    unittest.main()
