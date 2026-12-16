import unittest
from unittest import mock

from scripts.video import acustica, audio, medir, transcricao
from scripts.video.registro import validar


def falas(texto, comeco=0.0, tom=120.0):
    achadas = []
    for i, p in enumerate(texto.split()):
        inicio = comeco + i * 0.3
        achadas.append({"inicio": inicio, "fim": inicio + 0.3, "palavra": p, "certeza": 0.9})
    return achadas


def com_prosodia(palavras):
    for p in palavras:
        p.update(tom_hz=120.0, energia_db=60.0, duracao_s=0.3)
    return palavras


TEXTO = "Take one. but first but first I want to show something real"


def rodar(arquivos, opcoes=None, falar=None, anexar=None):
    falar = falar or (lambda motor, wav, deslocamento: falas(TEXTO))
    with mock.patch.object(transcricao, "carregar_modelo", return_value=object()), \
            mock.patch.object(transcricao, "transcrever", side_effect=falar), \
            mock.patch.object(audio, "extrair", return_value="voz.wav"), \
            mock.patch.object(acustica, "anexar", side_effect=anexar or (lambda p, w, d: com_prosodia(p))):
        return medir.medir(arquivos, opcoes or medir.Opcoes())


class MedirUmaGravacao(unittest.TestCase):
    def test_tira_o_anuncio_da_tomada_antes_de_contar(self):
        resultado = rodar(["a.mp4"])
        self.assertEqual(resultado["medidas"]["palavras"], 10)

    def test_traz_ppm_recomecos_pausas_e_gramatica(self):
        medidas = rodar(["a.mp4"])["medidas"]
        for campo in ("ppm", "recomecos", "pausas_05", "gramatica", "clareza_pct"):
            self.assertIsNotNone(medidas[campo], campo)
        self.assertEqual(medidas["recomecos_n"], 1)

    def test_palavras_saem_com_tom_energia_e_duracao(self):
        palavra = rodar(["a.mp4"])["arquivos"][0]["palavras"][0]
        self.assertEqual({"tom_hz", "energia_db", "duracao_s"} <= set(palavra), True)

    def test_varias_gravacoes_somam_palavras_e_tempo(self):
        resultado = rodar(["a.mp4", "b.mp4"])
        self.assertEqual(resultado["medidas"]["palavras"], 20)
        self.assertEqual([len(a["palavras"]) for a in resultado["arquivos"]], [10, 10])

    def test_o_trecho_pedido_vira_o_deslocamento_dos_tempos(self):
        chamadas = []
        rodar(["a.mp4"], medir.Opcoes(inicio=30.0, fim=60.0), falar=lambda m, w, d: chamadas.append(d) or falas(TEXTO))
        self.assertEqual(chamadas, [30.0])

    def test_medidas_servem_de_medidas_numa_linha_do_registro(self):
        medidas = rodar(["a.mp4"])["medidas"]
        linha = {
            "quando": "2026-12-12T20:31:07-03:00", "serie": "sf", "parte": 2, "etapa": "takes", "tipo": "candidata",
            "quem": "agente", "ferramenta": "video 0.1.0", "arquivo": "a.mp4", "medidas": medidas,
        }
        self.assertEqual(validar(linha), [])


    def test_gravacao_que_acaba_antes_da_anterior_nao_zera_as_medidas(self):
        textos = iter([falas(TEXTO, comeco=500.0), falas(TEXTO, comeco=0.0)])
        resultado = rodar(["a.mp4", "b.mp4"], falar=lambda m, w, d: next(textos))
        self.assertEqual(resultado["medidas"]["palavras"], 20)
        self.assertIsNotNone(resultado["medidas"]["ppm"])


class Enfase(unittest.TestCase):
    def test_sem_palavras_fortes_fica_nula_com_o_motivo(self):
        medidas = rodar(["a.mp4"])["medidas"]
        self.assertIsNone(medidas["enfase_pct"])
        self.assertEqual(medidas["erro"]["enfase_pct"], medir.SEM_FORTES)

    def test_com_palavras_fortes_mede(self):
        def realcar(palavras, wav, deslocamento):
            com_prosodia(palavras)
            palavras[-1].update(tom_hz=200.0, energia_db=70.0, duracao_s=0.9)
            return palavras
        medidas = rodar(["a.mp4"], medir.Opcoes(fortes=("real",)), anexar=realcar)["medidas"]
        self.assertEqual(medidas["enfase_pct"], 100)
        self.assertNotIn("enfase_pct", medidas["erro"])

    def test_falha_da_acustica_anula_so_a_enfase(self):
        def quebrar(palavras, wav, deslocamento):
            raise acustica.ErroAcustico("falta a parselmouth")
        medidas = rodar(["a.mp4"], medir.Opcoes(fortes=("real",)), anexar=quebrar)["medidas"]
        self.assertIsNone(medidas["enfase_pct"])
        self.assertEqual(medidas["erro"]["enfase_pct"], "falta a parselmouth")
        self.assertEqual(medidas["palavras"], 10)

    def test_palavra_forte_que_nao_foi_dita_diz_o_motivo(self):
        medidas = rodar(["a.mp4"], medir.Opcoes(fortes=("never",)))["medidas"]
        self.assertEqual(medidas["erro"]["enfase_pct"], medir.SEM_VIZINHAS)


class Falhas(unittest.TestCase):
    def test_sem_fala_tudo_vira_null_com_motivo(self):
        medidas = rodar(["a.mp4"], falar=lambda m, w, d: [])["medidas"]
        self.assertTrue(all(medidas[c] is None for c in medir.CAMPOS))
        self.assertEqual(set(medidas["erro"]), set(medir.CAMPOS))
        self.assertEqual(medidas["erro"]["ppm"], medir.SEM_FALA)

    def test_audio_que_nao_sai_vira_null_com_o_motivo(self):
        with mock.patch.object(transcricao, "carregar_modelo", return_value=object()), \
                mock.patch.object(audio, "extrair", side_effect=audio.ErroDeAudio("sem faixa 1")):
            resultado = medir.medir(["a.mp4"], medir.Opcoes())
        self.assertIsNone(resultado["medidas"]["ppm"])
        self.assertEqual(resultado["medidas"]["erro"]["ppm"], "sem faixa 1")

    def test_biblioteca_que_falta_vira_null_com_o_motivo(self):
        with mock.patch.object(transcricao, "carregar_modelo", side_effect=transcricao.ErroDeTranscricao("faltam as bibliotecas")):
            resultado = medir.medir(["a.mp4"], medir.Opcoes())
        self.assertEqual(resultado["medidas"]["erro"]["gramatica"], "faltam as bibliotecas")
        self.assertEqual(resultado["arquivos"], [])

    def test_medidas_nulas_passam_na_validacao_do_registro(self):
        medidas = rodar(["a.mp4"], falar=lambda m, w, d: [])["medidas"]
        linha = {
            "quando": "2026-12-12T20:31:07-03:00", "serie": "sf", "parte": 2, "etapa": "takes", "tipo": "candidata",
            "quem": "agente", "ferramenta": "video 0.1.0", "arquivo": "a.mp4", "medidas": medidas,
        }
        self.assertEqual(validar(linha), [])


if __name__ == "__main__":
    unittest.main()
