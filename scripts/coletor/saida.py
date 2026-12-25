import json
import re
from datetime import timedelta

from scripts.coletor import dia, guarda
from scripts.coletor.filtro import dobrar
from scripts.coletor.temas import temas_intimos

JANELA = timedelta(days=7)
CAMPOS = ("id", "fonte", "tipo", "dia", "hora", "texto", "repo", "comentarios")
PROIBIDOS = "fora-da-saida.txt"
COM_WHATSAPP = "whatsapp-na-saida"
ENTREGUES = "entregues.txt"
USUARIO_DO_PC = re.compile(r"(?i)[\\/]+users[\\/]+([^\\/\s\"'<>:;,)\]]{3,})")
PASTAS_DE_TODOS = {"public", "shared", "default"}
NA_DUVIDA_FORA = re.compile(
    r"[\\/](?:users|home)[\\/]|\[(?:segredo|documento|conta|endereco|numero|telefone|email|ficha de pessoa)\]"
    r"|\b(?:client[es]?|clientes|clients|freela\w*|contratante|contratos?|orcamentos?|proposta comercial)\b"
    r"|(?:r|us)\$|\$ ?\d|\b(?:reais|dolar\w*|usd|brl|precos?|custos?|custa\w*|gastos?|gastei|car[oa]s?|barat\w+"
    r"|pag(?:o|os|a|ou|uei|ar|ando|amentos?)|cobr(?:a|o|ar|ei|ou|ando|anca)|fatur\w+|receita|lucr\w+|monetiz\w+"
    r"|vend(?:a|as|er|i|eu|endo)|assinaturas?|prices?|pricing|costs?|paid|pay\w*|revenue|mrr)\b"
    r"|\b(?:seguranca|security|vulnerab\w*|exploit\w*|vaza\w+|vazou|brechas?|invasao|invadi\w+|injecao|injection"
    r"|xss|csrf|ssrf|cve-\d\w*|sem autenticacao|leak\w*|hack\w*)\b"
)


def _item(registro):
    campos = (*CAMPOS, "link") if registro["fonte"] in dia.PUBLICAS else CAMPOS
    publico = registro["fonte"] == "x" or (registro["fonte"] == "github" and registro.get("publico") is True)
    return {**{campo: registro[campo] for campo in campos if campo in registro}, "publico": publico}


def usuarios_do_pc(brutos):
    nomes = {nome for registro in brutos for nome in USUARIO_DO_PC.findall(registro["texto"])}
    return {nome for nome in nomes if dobrar(nome) not in PASTAS_DE_TODOS}


def _passa(item, proibidos):
    texto = "\n".join([item["texto"], *item.get("comentarios", []), item.get("repo", "")])
    simples = dobrar(texto)
    if NA_DUVIDA_FORA.search(simples) or temas_intimos(texto):
        return False
    return not any(re.search(rf"(?<![^\W_]){re.escape(nome)}(?![^\W_])", simples) for nome in proibidos)


def do_dono(abertos, proibidos, com_whatsapp):
    proibidos = {dobrar(nome.strip()) for nome in proibidos if nome.strip()}
    passam, retidos = {}, {}
    for registro in abertos:
        if registro["tipo"] not in dia.DE_OUTROS and (com_whatsapp or registro["fonte"] != "whatsapp"):
            item = _item(registro)
            (passam if _passa(item, proibidos) else retidos)[item["id"]] = item
    return passam, retidos


def arquivo(pasta, hoje):
    return pasta / "saida" / f"{hoje}.json"


def _anteriores(pasta):
    return [(caminho, json.loads(caminho.read_text(encoding="utf-8"))) for caminho in sorted((pasta / "saida").glob("*.json"))]


def _gravar(caminho, conteudo):
    guarda.trocar(caminho, json.dumps(conteudo, ensure_ascii=False, indent=1) + "\n")


def revisar(pasta, passam):
    for caminho, conteudo in _anteriores(pasta):
        itens = [passam[item["id"]] for item in conteudo["itens"] if item["id"] in passam]
        if itens != conteudo["itens"]:
            _gravar(caminho, {**conteudo, "itens": itens})


def ja_rodou(pasta, hoje):
    caminho = arquivo(pasta, hoje)
    return caminho.exists() and not json.loads(caminho.read_text(encoding="utf-8"))["falhas"]


def escrever(pasta, hoje, separados, falhas):
    passam, retidos = separados
    anteriores = _anteriores(pasta)
    livro = pasta / "saida" / ENTREGUES
    entregues = set(livro.read_text(encoding="utf-8").split()) if livro.exists() else set()
    entregues |= {item["id"] for _, conteudo in anteriores for item in conteudo["itens"]}
    de_hoje = [item for caminho, conteudo in anteriores if caminho == arquivo(pasta, hoje) for item in conteudo["itens"]]
    desde = f"{hoje - JANELA}"
    novos = [item for chave, item in passam.items() if chave not in entregues and item["dia"] >= desde]
    fora = sum(item["dia"] >= desde for item in retidos.values())
    conteudo = {"versao": 1, "dia": f"{hoje}", "falhas": falhas, "fora": fora, "itens": de_hoje + novos}
    _gravar(arquivo(pasta, hoje), conteudo)
    entregues |= {item["id"] for item in novos}
    guarda.trocar(livro, "".join(f"{numero}\n" for numero in sorted(entregues)))
    return len(novos), fora
