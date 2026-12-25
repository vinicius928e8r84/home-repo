import base64
import json
from pathlib import Path

from scripts.fabrica.ligar import com_o_repo
from scripts.freios.instalar import Falha, rodar

CHAMADA = ".github/workflows/agente.yml"
MODELO = Path(__file__).with_name("chamada-agente.yml")
LOGIN = "CLAUDE_CODE_OAUTH_TOKEN"
ROTULO = "ready-for-agent"
FALTA_LOGIN = f"o login do agente (segredo {LOGIN} do repositório)"
FALTA_PERMISSAO = ("a permissão para o Actions abrir PR (Settings, Actions, General, "
                   "\"Allow GitHub Actions to create and approve pull requests\")")
FALTA_ROTULO = f"a etiqueta {ROTULO} nas issues"


def texto_da_chamada(etiqueta):
    return MODELO.read_text(encoding="utf-8").replace("@v0\n", f"@{etiqueta}\n")


def ler(slug, caminho):
    return json.loads(rodar(["gh", "api", f"repos/{slug}/{caminho}"]))


def ler_se_existe(slug, caminho):
    try:
        return ler(slug, caminho)
    except Falha as erro:
        if "(HTTP 404)" in str(erro):
            return None
        raise


def chamada_atual(slug):
    achado = ler_se_existe(slug, f"contents/{CHAMADA}")
    return None if achado is None else base64.b64decode(achado["content"]).decode("utf-8")


def o_que_falta(slug):
    segredos = {s["name"] for s in ler(slug, "actions/secrets?per_page=100")["secrets"]}
    tem = {
        FALTA_PERMISSAO: ler(slug, "actions/permissions/workflow")["can_approve_pull_request_reviews"],
        FALTA_ROTULO: ler_se_existe(slug, f"labels/{ROTULO}"),
        FALTA_LOGIN: LOGIN in segredos,
    }
    return [nome for nome, valor in tem.items() if not valor]


def _ensaiar(slug, etiqueta, saida):
    novo, atual, faltas = texto_da_chamada(etiqueta), chamada_atual(slug), o_que_falta(slug)
    if atual == novo and not faltas:
        saida.write(f"em dia: o agente já está ligado em {slug}, nada mudou\n")
        return
    if atual == novo:
        saida.write(f"{CHAMADA} já está certo em {slug}\n")
    else:
        saida.write(f"{'entraria' if atual is None else 'trocaria'} {CHAMADA} em {slug}, com este texto:\n\n{novo}\n")
    saida.write("".join(f"falta: {falta}\n" for falta in faltas))
    if FALTA_LOGIN in faltas:
        raise Falha(f"parei aqui: não há login do agente guardado em {slug}. Sem ele o agente não roda. "
                    "O dono ainda decide qual login usar; foi só um ensaio e nada foi mudado")
    saida.write("foi só um ensaio: nada foi mudado\n")


def ensaiar_agente(slug, etiqueta, saida):
    return com_o_repo(slug, saida, lambda saida_: _ensaiar(slug, etiqueta, saida_))
