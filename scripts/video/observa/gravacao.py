import json

from scripts.video import inventario

ALVOS = {
    "tomadas_por_frase": ("<=", 1.5),
    "tomadas_usaveis_pct": (">=", 70),
    "gravacao_por_minuto_final": ("<=", 4.0),
    "tropecos_por_minuto": ("<=", 1.0),
}
NOMES = {
    "tomadas_por_frase": "tomadas por frase gravada",
    "tomadas_usaveis_pct": "% de tomadas usáveis (completa e sem tropeço)",
    "gravacao_por_minuto_final": "minutos gravados por minuto do vídeo final",
    "tropecos_por_minuto": "tropeços por minuto gravado",
}


class ErroDaGravacao(ValueError):
    pass


def ler(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
    except (OSError, ValueError) as erro:
        raise ErroDaGravacao(f"não consegui ler {caminho}: {erro}") from erro
    if not isinstance(dados, dict) or not isinstance(dados.get("cenas"), list):
        raise ErroDaGravacao(f"{caminho} não é a saída do candidatas --saida (falta a lista cenas)")
    return dados


def segundos_da_gravacao(resultado, sondar=None):
    arquivo = resultado.get("arquivo")
    if not arquivo:
        raise ErroDaGravacao("a saída do candidatas não diz o arquivo gravado: rode candidatas com --arquivo <o mp4>")
    sonda = (sondar or inventario.sondar)(arquivo)
    if sonda["duracao_s"] is None:
        raise ErroDaGravacao(f"sem duração de {arquivo}: {sonda['erro']}")
    return sonda["duracao_s"]


def tentativas_por_frase(resultados):
    por_frase = {}
    for resultado in resultados:
        for frase in resultado["cenas"]:
            chave = (frase.get("cena"), frase["frase"])
            por_frase.setdefault(chave, []).extend(frase["tentativas"])
    return por_frase


def usavel(tentativa):
    return bool(tentativa.get("completa")) and not tentativa.get("sujeira")


def razao(cima, baixo, casas):
    return round(cima / baixo, casas) if baixo else None


def medir(resultados, segundos_gravados, segundos_finais=None):
    por_frase = tentativas_por_frase(resultados)
    tentativas = [t for lista in por_frase.values() for t in lista]
    gravadas = {chave: lista for chave, lista in por_frase.items() if lista}
    tropecos = sum(len(t.get("sujeira") or []) for t in tentativas)
    sem_usavel = sorted(f"cena {c}: {f}" for (c, f), lista in gravadas.items() if not any(usavel(t) for t in lista))
    return {
        "frases_do_roteiro": len(por_frase),
        "frases_gravadas": len(gravadas),
        "tentativas": len(tentativas),
        "usaveis": sum(1 for t in tentativas if usavel(t)),
        "tropecos": tropecos,
        "segundos_gravados": round(segundos_gravados, 1),
        "segundos_finais": segundos_finais,
        "tomadas_por_frase": razao(len(tentativas), len(gravadas), 2),
        "tomadas_usaveis_pct": razao(100 * sum(1 for t in tentativas if usavel(t)), len(tentativas), 0),
        "gravacao_por_minuto_final": razao(segundos_gravados, segundos_finais, 1),
        "tropecos_por_minuto": razao(tropecos * 60, segundos_gravados, 2),
        "frases_sem_tomada_usavel": sem_usavel,
        "frases_nao_gravadas": sorted(f"cena {c}: {f}" for (c, f), lista in por_frase.items() if not lista),
    }


def no_alvo(nome, valor):
    if valor is None:
        return None
    sinal, alvo = ALVOS[nome]
    return valor <= alvo if sinal == "<=" else valor >= alvo


def linhas(medida):
    saida = [
        f"{medida['frases_gravadas']} de {medida['frases_do_roteiro']} frases gravadas, {medida['tentativas']} tentativas,"
        f" {medida['usaveis']} usáveis, {medida['tropecos']} tropeços em {medida['segundos_gravados'] / 60:.1f} min gravados",
    ]
    for nome, (sinal, alvo) in ALVOS.items():
        valor, certo = medida[nome], no_alvo(nome, medida[nome])
        marca = "sem medida" if certo is None else ("no alvo" if certo else "fora do alvo")
        saida.append(f"{NOMES[nome]}: {'—' if valor is None else valor} (alvo {sinal} {alvo:g}; {marca})")
    if medida["frases_sem_tomada_usavel"]:
        saida.append(f"sem tomada usável ({len(medida['frases_sem_tomada_usavel'])}): " + " | ".join(medida["frases_sem_tomada_usavel"]))
    return saida
