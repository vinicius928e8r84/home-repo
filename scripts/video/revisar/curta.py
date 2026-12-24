from html import escape

ACHADOS = {"falha": "failed", "aviso": "to look at"}


def linha(item):
    return f"<li>{escape(item['nome'])}: {escape('; '.join(item['detalhes']) or item['texto'])}</li>"


def resumo(conferir):
    partes = [f"{len(itens)} {nome}" for itens, nome in ((conferir["falhas"], ACHADOS["falha"]), (conferir["avisos"], ACHADOS["aviso"])) if itens]
    if conferir["sem_medida"]:
        partes.append(f"{conferir['sem_medida']} not measured")
    return ", ".join(partes) or "nothing found"


def html(dados):
    if not dados.get("rascunho"):
        return ""
    conferir = dados.get("conferir")
    if conferir is None:
        return '<p id="curta" class="curta">This draft was not checked.</p>'
    achados = "".join(linha(i) for i in conferir["falhas"] + conferir["avisos"])
    lista = f"<ul>{achados}</ul>" if achados else ""
    return f'<div id="curta" class="curta">Quick check of this draft (sound and flashes): {resumo(conferir)}.{lista}</div>'
