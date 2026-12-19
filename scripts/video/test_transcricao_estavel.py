import json
import os
import shutil
import subprocess
import sys
import unittest

from scripts.video import transcricao

MP3 = "/home/factory/video-dados/resgate-1512/pv-video/treino/audio/c4-t1-andrew.mp3"
MEMORIA_MAXIMA = "6G"
REDE_DO_FERRAMENTAL_IGNORADA = True
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROGRAMA = (
    "import sys\nsys.path.insert(0, sys.argv[2])\nimport json, sys, tempfile, os\n"
    "from scripts.video import audio, transcricao\n"
    "with tempfile.TemporaryDirectory() as pasta:\n"
    "    wav = audio.extrair(sys.argv[1], os.path.join(pasta, 'v.wav'), 0, (0, None))\n"
    "    palavras = transcricao.transcrever(transcricao.carregar_modelo(2), wav)\n"
    "print(json.dumps([[p['palavra'], p['inicio'], p['fim']] for p in palavras]))\n"
)


def contencao():
    nice = ["nice", "-n", "19"]
    if shutil.which("systemd-run"):
        return ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={MEMORIA_MAXIMA}", *nice]
    return nice


def transcrever_com(conjunto_de_instrucoes):
    ambiente = dict(os.environ)
    if conjunto_de_instrucoes:
        ambiente["CT2_FORCE_CPU_ISA"] = conjunto_de_instrucoes
    resposta = subprocess.run(
        [*contencao(), sys.executable, "-I", "-c", PROGRAMA, MP3, RAIZ],
        capture_output=True, text=True, check=True, env=ambiente, cwd=RAIZ,
    )
    return json.loads(resposta.stdout.strip().splitlines()[-1])


def modelo_no_cache():
    try:
        transcricao.carregar_modelo(1)
    except transcricao.ErroDeTranscricao:
        return False
    return True


class TranscricaoEstavel(unittest.TestCase):
    def test_o_tipo_de_conta_nao_depende_do_processador(self):
        self.assertEqual(transcricao.COMPUTE_TYPE, "float32")

    @unittest.skipIf(os.environ.get("CI") or os.environ.get("VIDEO_SEM_WHISPER") == "1", "carrega o Whisper e passa de 2 GB: pulado no CI e com VIDEO_SEM_WHISPER=1")
    @unittest.skipUnless(os.path.exists(MP3), "faltam as vozes modelo do treino nesta máquina")
    def test_mesma_tomada_mesmas_palavras_e_tempos_em_duas_rodadas_com_conjuntos_de_instrucoes_diferentes(self):
        if not modelo_no_cache():
            self.skipTest("falta o modelo do faster-whisper no cache local")
        padrao = transcrever_com(None)
        self.assertEqual(transcrever_com("GENERIC"), padrao)


if __name__ == "__main__":
    unittest.main()
