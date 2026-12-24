import hashlib
import json
import re

from scripts.coletor.guarda import momento

CONTEXTO = re.compile(r"\n+Context data:\s*\n(?P<json>\{.*)\Z", re.S)
TESTE = re.compile(r"teste do (?:worker|construtor|agente)|nota de teste|geral de teste", re.I)
MODELO = re.compile(
    r"(?:Respostas? do dono|DECISÃO|PERMISSÃO|Decis(?:ão tomada|ões tomadas)|The owner (?:reviewed|votes)|Owner votes"
    r"|Retro of|PROCESSO DO VÍDEO|Video review of|Benchmark da foto|#\d+)(?!\w)",
    re.I,
)
LINHA_DE_VOTO = re.compile(r"[\w .·-]{1,40}: \S{1,12}(?: |$)|[\w ]{1,40} · ")
NOTA_NO_TEXTO = re.compile(r"\((?:nota): (.+)\)$|\| (?:comentário|nota): (.+)$", re.M)
COMENTARIOS = ("comentario", "comentário", "comment", "nota", "note", "observacao", "recado", "livre", "geral")
PALAVRAS_DE_TEXTO_LIVRE = 8


def _comentarios(valor):
    if isinstance(valor, list):
        return [achado for item in valor for achado in _comentarios(item)]
    if not isinstance(valor, dict):
        return []
    achados = []
    for chave, item in valor.items():
        if chave in COMENTARIOS and isinstance(item, str):
            achados.append(item)
        elif chave == "answer" and isinstance(item, str) and "left_out" not in valor:
            achados += [parte for parte in item.split(" | ")[1:] if len(parte.split()) >= PALAVRAS_DE_TEXTO_LIVRE]
        else:
            achados += _comentarios(item)
    return achados


def _sem_repetir(textos):
    unicos = []
    for texto in sorted((" ".join(texto.split()) for texto in textos), key=len, reverse=True):
        if texto and not any(texto in unico for unico in unicos):
            unicos.append(texto)
    return unicos


def _so_votos(texto):
    linhas = [linha for linha in texto.splitlines() if linha.strip()]
    return all(LINHA_DE_VOTO.match(linha) for linha in linhas)


def _dados(contexto):
    try:
        return json.loads(contexto["json"]) if contexto else {}
    except json.JSONDecodeError:
        return {}


def classificar(registro):
    texto = registro["texto"]
    contexto = CONTEXTO.search(texto)
    visivel = texto[: contexto.start()].strip() if contexto else texto.strip()
    dados = _dados(contexto)
    resposta = dados.get("answer")
    livre = isinstance(resposta, str) and resposta.strip() and visivel.startswith(resposta.strip())
    escolha = MODELO.match(visivel) or (not livre if contexto else _so_votos(visivel))
    if not escolha:
        return "fala", visivel, []
    notas = [achado for par in NOTA_NO_TEXTO.findall(visivel) for achado in par]
    return "escolha", visivel, _sem_repetir([*_comentarios(dados), *notas])


def _registro(arquivo, mensagem):
    if mensagem.get("role") != "user":
        return {}
    texto, data = mensagem["text"], mensagem["at"]
    momento(data)
    if not texto.strip() or arquivo.startswith("/tmp/") or TESTE.search(texto):
        return {}
    marca = hashlib.sha256(f"{arquivo}\n{data}\n{texto}".encode()).hexdigest()[:20]
    return {"id": f"lavish:{marca}", "fonte": "lavish", "data": data, "texto": texto, "link": arquivo}


def _da_sessao(sessao):
    for mensagem in sessao.get("chat") or []:
        try:
            registro = _registro(sessao.get("file") or "", mensagem)
        except (ValueError, KeyError, TypeError, AttributeError):
            registro = None
        if registro != {}:
            yield registro


def coletar(caminho):
    sessoes = json.loads(caminho.read_text(encoding="utf-8")).get("sessions") or {}
    for sessao in sessoes.values() if isinstance(sessoes, dict) else sessoes:
        if isinstance(sessao, dict):
            yield from _da_sessao(sessao)
        else:
            yield None
