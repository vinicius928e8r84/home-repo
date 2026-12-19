import asyncio
import importlib.util
import os

from scripts.video.gravar.base import ErroDaGravacao

CAMINHO_PADRAO = "/tmp/chief-scr/obsws/obs.py"
VARIAVEL_DO_CAMINHO = "GRAVAR_OBS_PY"
VARIAVEL_DA_SENHA = "OBSPW"


class ErroDoObs(ErroDaGravacao):
    pass


def carregar_cliente(caminho):
    if not os.path.isfile(caminho):
        raise ErroDoObs(f"não achei o cliente do obs-websocket em {caminho}; aponte {VARIAVEL_DO_CAMINHO} para o obs.py")
    if VARIAVEL_DA_SENHA not in os.environ:
        raise ErroDoObs(f"falta a senha do obs-websocket na variável {VARIAVEL_DA_SENHA}")
    especificacao = importlib.util.spec_from_file_location("gravar_obs_cliente", caminho)
    modulo = importlib.util.module_from_spec(especificacao)
    try:
        especificacao.loader.exec_module(modulo)
    except ImportError as erro:
        raise ErroDoObs(f"o cliente {caminho} não carregou ({erro}); instale websockets no venv: pip install -r scripts/video/requirements.txt") from erro
    return modulo


class Ponte:
    def __init__(self, caminho=None):
        self.caminho = caminho or os.environ.get(VARIAVEL_DO_CAMINHO, CAMINHO_PADRAO)
        self.laco = asyncio.new_event_loop()
        self.cliente = None
        self.conexao = None

    def abrir(self):
        self.cliente = carregar_cliente(self.caminho)
        try:
            self.conexao = self.laco.run_until_complete(self.cliente.conectar())
        except Exception as erro:
            raise ErroDoObs(
                f"não consegui falar com o OBS pelo túnel ({type(erro).__name__}: {erro}); "
                "o OBS do PC precisa estar aberto, com o obs-websocket ligado e o túnel de pé"
            ) from erro
        return self

    def pedir(self, tipo, dados=None):
        try:
            resposta = self.laco.run_until_complete(self.cliente.req(self.conexao, tipo, dados))
        except Exception as erro:
            raise ErroDoObs(f"{tipo}: a conversa com o OBS caiu ({type(erro).__name__}: {erro})") from erro
        estado = resposta.get("requestStatus", {})
        if not estado.get("result"):
            raise ErroDoObs(f"{tipo}: o OBS recusou ({estado.get('comment') or estado.get('code')})")
        return resposta.get("responseData") or {}

    def fechar(self):
        if self.conexao is not None:
            self.laco.run_until_complete(self.conexao.close())
        self.laco.close()
