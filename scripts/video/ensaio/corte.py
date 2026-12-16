from scripts.video.ensaio import config


def quadro_de(env, t):
    return min(max(int(round(t / env["passo_s"])), 0), len(env["db"]) - 1)


def tempo_de(env, quadro):
    return round(quadro * env["passo_s"] + env["janela_s"] / 2, 3)


def pico_do_audio(env):
    return max(env["db"])


def faixa_de_quadros(env, de, ate):
    return range(quadro_de(env, de), quadro_de(env, ate) + 1)


def menor_quadro(env, alvo, limites):
    candidatos = faixa_de_quadros(env, *limites)
    centro = quadro_de(env, alvo)
    return min(candidatos, key=lambda q: (env["db"][q], abs(q - centro)))


def pico_ao_lado(env, quadro, lado_s, direcao):
    t = quadro * env["passo_s"]
    de, ate = (t - lado_s, t) if direcao < 0 else (t, t + lado_s)
    return max(env["db"][q] for q in faixa_de_quadros(env, de, ate))


def extensao_do_silencio(env, quadro, limiar, limites):
    primeiro, ultimo = quadro_de(env, limites[0]), quadro_de(env, limites[1])
    de = ate = quadro
    while de > primeiro and env["db"][de - 1] <= limiar:
        de -= 1
    while ate < ultimo and env["db"][ate + 1] <= limiar:
        ate += 1
    cola_de, cola_ate = de == primeiro and de < quadro, ate == ultimo and ate > quadro
    return tempo_de(env, quadro if cola_de else de), tempo_de(env, quadro if cola_ate else ate)


def medir_corte(env, alvo, limites):
    corte = config.LIMIARES["corte"]
    quadro = menor_quadro(env, alvo, limites)
    nivel = env["db"][quadro]
    esquerda = pico_ao_lado(env, quadro, corte["lado_s"], -1)
    direita = pico_ao_lado(env, quadro, corte["lado_s"], 1)
    fundo = min(esquerda, direita) - nivel
    limiar = pico_do_audio(env) - corte["silencio_db_abaixo_do_pico"]
    silencio = nivel <= limiar
    de, ate = extensao_do_silencio(env, quadro, limiar, limites) if silencio else (tempo_de(env, quadro),) * 2
    return {
        "alvo": round(alvo, 3), "t": tempo_de(env, quadro), "nivel_db": round(nivel, 1), "fundo_db": round(fundo, 1),
        "silencio": silencio, "de": de, "ate": ate, "ok": silencio or fundo >= corte["vale_db"],
    }


def centro(palavra):
    return (palavra[1] + palavra[2]) / 2


def alvos_e_limites(palavras, duracao, busca):
    pontos = [(palavras[0][1], (max(0.0, palavras[0][1] - busca), centro(palavras[0])))]
    for a, b in zip(palavras, palavras[1:]):
        pontos.append(((a[2] + b[1]) / 2, (centro(a), centro(b))))
    pontos.append((palavras[-1][2], (centro(palavras[-1]), min(duracao, palavras[-1][2] + busca))))
    return pontos


def marcar_fora_de_ordem(cortes):
    for anterior, atual in zip(cortes, cortes[1:]):
        if atual["t"] <= anterior["t"]:
            atual["ok"] = False
            atual["motivo"] = "o corte caiu no mesmo ponto do anterior"
    return cortes


def cortar(env, palavras):
    busca = config.LIMIARES["corte"]["busca_s"]
    medidos = [medir_corte(env, alvo, limites) for alvo, limites in alvos_e_limites(palavras, env["duracao_s"], busca)]
    return marcar_fora_de_ordem(medidos)
