import base64
import io
import unittest

from scripts.video.gravar import ambiente, base, obs
from scripts.video.gravar.obs import ErroDoObs
from scripts.video.montar.exige_numpy import exige_numpy

MIC = {"inputName": "Mic", "inputKind": "wasapi_input_capture"}
CAMERA = {"inputName": "Celular", "inputKind": "dshow_input"}
PADRAO = base.LIMITES["ambiente"]["nome_do_arquivo"]


def png(preenchimento):
    import numpy
    from PIL import Image

    imagem = Image.fromarray(numpy.asarray(preenchimento, dtype=numpy.uint8))
    destino = io.BytesIO()
    imagem.save(destino, format="PNG")
    return "data:image/png;base64," + base64.b64encode(destino.getvalue()).decode()


def quadro_com_imagem():
    import numpy

    return png(numpy.random.default_rng(3).integers(0, 255, (90, 160)))


def quadro_liso(valor):
    import numpy

    return png(numpy.full((90, 160), valor))


def obs_certo(**mudancas):
    respostas = {
        "GetCurrentProgramScene": {"currentProgramSceneName": base.LIMITES["ambiente"]["cena"]},
        "GetVideoSettings": {"outputWidth": 1920, "outputHeight": 1080, "fpsNumerator": 30, "fpsDenominator": 1},
        "GetProfileParameter": {"parameterValue": PADRAO},
        "GetInputList": {"inputs": [MIC, CAMERA]},
        "GetInputMute": {"inputMuted": False},
        "GetInputVolume": {"inputVolumeDb": -6.0},
        "GetStats": {"availableDiskSpace": 200000.0},
    }
    respostas.update(mudancas)

    def pedir(tipo, dados=None):
        if tipo == "GetSourceScreenshot":
            return {"imageData": respostas.get("imagem", quadro_com_imagem())}
        valor = respostas[tipo]
        if isinstance(valor, Exception):
            raise valor
        return valor

    return pedir


def estados(achados):
    return {a.nome: a.estado for a in achados}


@exige_numpy
class AmbienteCerto(unittest.TestCase):
    def test_tudo_certo_passa_nas_seis_checagens(self):
        achados = ambiente.todas(obs_certo())
        self.assertEqual(estados(achados), {n: "ok" for n in ("cena", "video", "nome_do_arquivo", "microfone", "camera", "disco")})


@exige_numpy
class AmbienteComDefeito(unittest.TestCase):
    def reprova(self, nome, **mudancas):
        achados = ambiente.todas(obs_certo(**mudancas))
        self.assertEqual(estados(achados)[nome], "falhou", [a.detalhe for a in achados])
        self.assertTrue(next(a for a in achados if a.nome == nome).conserto)
        outras = {n: e for n, e in estados(achados).items() if n != nome}
        self.assertEqual(set(outras.values()), {"ok"})

    def test_cena_errada(self):
        self.reprova("cena", GetCurrentProgramScene={"currentProgramSceneName": "Cena 2"})

    def test_cena_pedida_na_linha_de_comando(self):
        achados = ambiente.todas(obs_certo(GetCurrentProgramScene={"currentProgramSceneName": "VS Code"}), cena_esperada="VS Code")
        self.assertEqual(estados(achados)["cena"], "ok")

    def test_resolucao_de_saida_errada(self):
        self.reprova("video", GetVideoSettings={"outputWidth": 1280, "outputHeight": 720, "fpsNumerator": 30, "fpsDenominator": 1})

    def test_fps_errado(self):
        self.reprova("video", GetVideoSettings={"outputWidth": 1920, "outputHeight": 1080, "fpsNumerator": 60, "fpsDenominator": 1})

    def test_fps_fracionado_de_ntsc_nao_passa_por_30(self):
        self.reprova("video", GetVideoSettings={"outputWidth": 1920, "outputHeight": 1080, "fpsNumerator": 30000, "fpsDenominator": 1001})

    def test_padrao_do_nome_errado(self):
        self.reprova("nome_do_arquivo", GetProfileParameter={"parameterValue": "%CCYY-%MM-%DD %hh-%mm-%ss"})

    def test_nome_com_padrao_de_fabrica_quando_nao_ha_valor_do_perfil(self):
        self.reprova("nome_do_arquivo", GetProfileParameter={"defaultParameterValue": "%CCYY-%MM-%DD %hh-%mm-%ss"})

    def test_microfone_mudo(self):
        self.reprova("microfone", GetInputMute={"inputMuted": True})

    def test_microfone_com_volume_no_chao(self):
        self.reprova("microfone", GetInputVolume={"inputVolumeDb": -100.0})

    def test_microfone_inexistente(self):
        self.reprova("microfone", GetInputList={"inputs": [CAMERA]})

    def test_dois_microfones_sem_dizer_qual(self):
        extra = {"inputName": "Mic 2", "inputKind": "wasapi_input_capture"}
        self.reprova("microfone", GetInputList={"inputs": [MIC, extra, CAMERA]})

    def test_dois_microfones_com_o_nome_dito(self):
        extra = {"inputName": "Mic 2", "inputKind": "wasapi_input_capture"}
        achados = ambiente.todas(obs_certo(GetInputList={"inputs": [MIC, extra, CAMERA]}), microfone_nome="Mic 2")
        self.assertEqual(estados(achados)["microfone"], "ok")

    def test_camera_com_imagem_preta(self):
        self.reprova("camera", imagem=quadro_liso(0))

    def test_camera_com_imagem_lisa(self):
        self.reprova("camera", imagem=quadro_liso(120))

    def test_camera_do_celular_e_achada_pelo_nome(self):
        celular = {"inputName": "DroidCam", "inputKind": "droidcam_obs"}
        achados = ambiente.todas(obs_certo(GetInputList={"inputs": [MIC, celular]}))
        self.assertEqual(estados(achados)["camera"], "ok")

    def test_sem_camera(self):
        self.reprova("camera", GetInputList={"inputs": [MIC]})

    def test_disco_quase_cheio(self):
        self.reprova("disco", GetStats={"availableDiskSpace": 500.0})

    def test_disco_sem_informacao(self):
        self.reprova("disco", GetStats={})

    def test_o_obs_que_cai_no_meio_reprova_so_aquela_checagem(self):
        achados = ambiente.todas(obs_certo(GetStats=ErroDoObs("GetStats: a conversa com o OBS caiu")))
        self.assertEqual(estados(achados)["disco"], "falhou")
        self.assertEqual(estados(achados)["cena"], "ok")

    def test_resposta_fora_do_formato_nao_derruba_a_checagem(self):
        achados = ambiente.todas(obs_certo(GetVideoSettings={"outputWidth": 1920}))
        self.assertEqual(estados(achados)["video"], "falhou")


class PonteDoObs(unittest.TestCase):
    def test_sem_o_arquivo_do_cliente_diz_onde_procurou(self):
        with self.assertRaisesRegex(ErroDoObs, "/nao/existe/obs.py"):
            obs.carregar_cliente("/nao/existe/obs.py")

    def test_sem_senha_diz_a_variavel(self):
        import os
        import tempfile
        from unittest import mock

        with tempfile.NamedTemporaryFile("w", suffix=".py") as arquivo, mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ErroDoObs, "OBSPW"):
                obs.carregar_cliente(arquivo.name)

    def test_cliente_que_nao_importa_diz_o_que_instalar(self):
        import os
        import tempfile
        from unittest import mock

        with tempfile.NamedTemporaryFile("w", suffix=".py") as arquivo, mock.patch.dict(os.environ, {"OBSPW": "x"}):
            arquivo.write("import modulo_que_nao_existe_aqui\n")
            arquivo.flush()
            with self.assertRaisesRegex(ErroDoObs, "websockets"):
                obs.carregar_cliente(arquivo.name)

    def test_pedido_recusado_pelo_obs_vira_erro_com_o_motivo(self):
        ponte = obs.Ponte("/x")

        class Cliente:
            @staticmethod
            async def req(conexao, tipo, dados):
                return {"requestStatus": {"result": False, "code": 600, "comment": "sem fonte"}}

        ponte.cliente = Cliente()
        with self.assertRaisesRegex(ErroDoObs, "sem fonte"):
            ponte.pedir("GetInputMute", {"inputName": "x"})
        ponte.laco.close()

    def test_resposta_boa_devolve_os_dados(self):
        ponte = obs.Ponte("/x")

        class Cliente:
            @staticmethod
            async def req(conexao, tipo, dados):
                return {"requestStatus": {"result": True}, "responseData": {"a": 1}}

        ponte.cliente = Cliente()
        self.assertEqual(ponte.pedir("GetStats"), {"a": 1})
        ponte.laco.close()


if __name__ == "__main__":
    unittest.main()
