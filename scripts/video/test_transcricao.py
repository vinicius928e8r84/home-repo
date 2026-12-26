import sys
import types
import unittest
from unittest import mock

from scripts.video import medir, transcricao

REVISAO_FIXADA = "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"


def biblioteca_falsa(modelo):
    pacote = types.ModuleType("faster_whisper")
    pacote.WhisperModel = modelo
    return mock.patch.dict(sys.modules, {"faster_whisper": pacote})


class ModeloFixo(unittest.TestCase):
    def test_carrega_so_a_revisao_fixada_e_so_do_cache_local(self):
        modelo = mock.Mock()
        with biblioteca_falsa(modelo):
            transcricao.carregar_modelo(2)
        modelo.assert_called_once_with(
            "large-v3-turbo", device="cpu", compute_type="float32", cpu_threads=2,
            revision=REVISAO_FIXADA, local_files_only=True,
        )

    def test_modelo_fora_do_cache_diz_como_baixar_uma_vez(self):
        with biblioteca_falsa(mock.Mock(side_effect=OSError("não está no cache"))):
            with self.assertRaises(transcricao.ErroDeTranscricao) as contexto:
                transcricao.carregar_modelo(2)
        mensagem = str(contexto.exception)
        self.assertIn(REVISAO_FIXADA, mensagem)
        self.assertIn("download_model('large-v3-turbo', revision='" + REVISAO_FIXADA + "')", mensagem)

    def test_transcreve_sem_busca_em_feixe_e_sem_sorteio(self):
        motor = mock.Mock()
        motor.transcribe.return_value = ([], None)
        with mock.patch.object(transcricao, "ler_wav"):
            transcricao.transcrever(motor, "voz.wav")
        opcoes = motor.transcribe.call_args.kwargs
        self.assertEqual((opcoes["beam_size"], opcoes["temperature"]), (1, 0.0))

    def test_o_resultado_grava_modelo_e_revisao(self):
        resultado = medir.resultado([], medir.Opcoes())
        self.assertEqual((resultado["modelo"], resultado["modelo_revisao"]), ("large-v3-turbo", REVISAO_FIXADA))


if __name__ == "__main__":
    unittest.main()
