from scripts.video.mapa import formas

NOMEADOS = ("titulo", "sub", "rotulo")
MOSTRA = 3


def defeitos_de_paleta(forma, estilo):
    props, cores = forma["props"], ", ".join(estilo["cores"])
    escrito = bool(formas.texto(forma))
    exames = [
        (props.get("color") not in estilo["cores"], f"cor '{props.get('color')}' fora da paleta. Conserto: use uma de {cores}"),
        (forma["type"] != "text" and formas.cor_da_letra(forma) not in estilo["cores"], f"letra na cor '{formas.cor_da_letra(forma)}', fora da paleta. Conserto: use uma de {cores}"),
        (props.get("fill", "none") not in estilo["recheios_aceitos"],
         f"recheio '{props.get('fill')}' fora do padrão. Conserto: use um de {', '.join(estilo['recheios_aceitos'])}"),
        (escrito and props.get("font", estilo["fonte"]) != estilo["fonte"],
         f"letra '{props.get('font')}'. Conserto: use a letra à mão do tldraw ('{estilo['fonte']}')"),
        (forma["type"] == "geo" and props.get("dash") != "draw", f"traço '{props.get('dash')}' numa caixa. Conserto: use o traço à mão ('draw')"),
        (props.get("size") not in estilo["letra_px"], f"tamanho '{props.get('size')}' fora da lista. Conserto: use um de {', '.join(estilo['letra_px'])}"),
    ]
    return [f"{formas.nome(forma)}: {defeito}" for ruim, defeito in exames if ruim]


def cores_dos_titulos(pecas, estilo):
    achados, cores = [], {}
    for forma in pecas:
        meta, cor = forma.get("meta", {}), forma["props"].get("color")
        if meta.get("papel") != "titulo":
            continue
        if cor not in estilo["cores_de_parte"]:
            achados.append(f"{formas.nome(forma)}: título em '{cor}'. Conserto: dê à parte uma cor de {', '.join(estilo['cores_de_parte'])}")
        elif cor in cores.values():
            achados.append(f"{formas.nome(forma)}: a cor '{cor}' já é de outra parte. Conserto: uma cor por parte")
        cores[meta.get("parte")] = cor
    return achados, cores


def cores_de_parte(pecas, estilo):
    achados, cores = cores_dos_titulos(pecas, estilo)
    for forma in pecas:
        meta, cor = forma.get("meta", {}), forma["props"].get("color")
        quer = {"etiqueta": cores.get(meta.get("parte")), "sub": estilo["subtitulo"]["cor"], "rotulo": estilo["etiqueta"]["letra"]}.get(meta.get("papel"))
        if quer and cor != quer and cor in estilo["cores"]:
            achados.append(f"{formas.nome(forma)}: {meta['papel']} em '{cor}'. Conserto: use '{quer}', a cor do padrão para {meta['papel']} desta parte")
    return achados


def paleta(documento, estilo):
    pecas = formas.pecas(documento)
    return [d for forma in pecas for d in defeitos_de_paleta(forma, estilo)] + cores_de_parte(pecas, estilo)


def traco_e_letra(documento, estilo):
    achados, minimos = [], estilo["minimos"]
    for forma in formas.pecas(documento):
        traco, letra = formas.traco_px(forma, estilo), formas.letra_px(forma, estilo)
        if traco is not None and traco < minimos["traco_px"]:
            achados.append(f"{formas.nome(forma)}: traço de {traco:.1f} px. Conserto: o mínimo é {minimos['traco_px']} px; aumente o tamanho ou a escala")
        if letra is not None and letra < minimos["letra_px"]:
            achados.append(f"{formas.nome(forma)}: letra de {letra:.1f} px. Conserto: o mínimo é {minimos['letra_px']} px; aumente o tamanho ou a escala")
    return achados


def contraste(documento, estilo):
    achados, minimos, pecas = [], estilo["minimos"], formas.pecas(documento)
    for forma in pecas:
        letra, cor = formas.letra_px(forma, estilo), estilo["cores"].get(formas.cor_da_letra(forma))
        if letra is None or cor is None:
            continue
        titulo = letra >= minimos["titulo_px"]
        minimo = minimos["contraste_titulo"] if titulo else minimos["contraste_leitura"]
        razao = formas.contraste(cor, formas.atras(forma, pecas, estilo))
        if razao < minimo:
            achados.append(f"{formas.nome(forma)}: contraste de {razao:.2f} com o que está atrás. "
                           f"Conserto: o mínimo é {minimo} para {'título' if titulo else 'texto'}; troque a cor da letra ou o recheio")
    return achados


def seta(forma):
    props = forma["props"]
    return forma["type"] == "arrow" and (props.get("arrowheadStart", "none"), props.get("arrowheadEnd", "arrow")) != ("none", "none")


def barra_lateral(documento, estilo):
    achados, barra = [], estilo["barra"]
    for forma in formas.pecas(documento):
        _, _, w, h = formas.caixa(forma, estilo)
        if forma["type"] != "text" and not seta(forma) and h >= barra["altura_minima"] and w <= h * barra["razao"]:
            achados.append(f"{formas.nome(forma)}: barra de {round(w)} x {round(h)} px ao lado de uma parte. Conserto: tire a barra; a cor da parte fica no título e nas etiquetas")
    return achados


def etiqueta_arredondada(documento, estilo):
    achados, padrao = [], estilo["etiqueta"]
    for forma in formas.pecas(documento):
        _, _, _, h = formas.caixa(forma, estilo)
        if not formas.fechada(forma) or h > padrao["altura_maxima"]:
            continue
        medido = formas.raio(forma, estilo)
        if abs(medido - padrao["raio"]) > padrao["tolerancia_do_raio"]:
            achados.append(f"{formas.nome(forma)}: canto de {round(100 * medido)}% da altura da etiqueta. Conserto: o padrão é {round(100 * padrao['raio'])}%, "
                           "com o contorno arredondado de scripts.video.mapa.desenho; o retângulo do tldraw sai quadrado")
    return achados


def para_fora(forma, estilo):
    x, y, w, h = formas.caixa(forma, estilo)
    return max(-x, -y, x + w - estilo["quadro"]["largura"], y + h - estilo["quadro"]["altura"])


def nomes(lista):
    resto = f" e mais {len(lista) - MOSTRA}" if len(lista) > MOSTRA else ""
    return ", ".join(lista[:MOSTRA]) + resto


def fora_da_pagina(documento, estilo):
    q, molduras, soltas = estilo["quadro"], formas.molduras(documento), [formas.nome(forma) for forma in formas.soltas(documento)]
    achados = []
    if molduras:
        achados.append(f"{len(molduras)} frame(s) no mapa: o frame do tldraw tem a cor dele e a tela outra, e depois do zoom aparecem as duas. "
                       f"Conserto: tire o frame; as peças ficam direto na página, na caixa de {q['largura']} x {q['altura']} a partir de (0, 0)")
    if soltas:
        achados.append(f"{len(soltas)} peça(s) dentro de um frame ou de um grupo: {nomes(soltas)}. Conserto: ponha cada peça direto na página")
    return achados


def quadro_tela_cheia(documento, estilo):
    q, achados = estilo["quadro"], fora_da_pagina(documento, estilo)
    for pagina in formas.quadros(documento):
        for forma in formas.pecas(documento, pagina):
            sobra = para_fora(forma, estilo)
            if sobra > 0:
                achados.append(f"{formas.nome(forma)}: {round(sobra)} px para fora da tela de {q['largura']} x {q['altura']}. Conserto: traga a peça para dentro")
    return achados


def fora_da_camera(documento, estilo):
    achados = []
    for forma in formas.pecas(documento):
        x, y, w, h = formas.caixa(forma, estilo)
        for x0, y0, x1, y1 in estilo["canto_da_camera"]:
            largo, alto = min(x + max(w, 1), x1) - max(x, x0), min(y + max(h, 1), y1) - max(y, y0)
            if largo > 0 and alto > 0:
                achados.append(f"{formas.nome(forma)}: {round(largo)} x {round(alto)} px embaixo da câmera do rosto. "
                               f"Conserto: o recorte do dono começa em ({x0}, {y0}); traga a peça para a esquerda de x {x0} ou para cima de y {y0}")
    return achados


def passos_do_quadro(pecas):
    sem_passo, passos = [], {}
    for forma in pecas:
        passo = forma.get("meta", {}).get("passo")
        if isinstance(passo, bool) or not isinstance(passo, int) or passo < 1:
            sem_passo.append(formas.nome(forma))
        elif formas.texto(forma):
            passos.setdefault(passo, []).append(formas.nome(forma))
    if not sem_passo:
        return [], passos
    return [f"{len(sem_passo)} peça(s) sem passo de revelação: {nomes(sem_passo)}. "
            "Conserto: dê a cada peça o passo (meta.passo, de 1 para cima) em que ela entra"], passos


def um_passo_por_revelacao(documento, estilo):
    achados = []
    for quadro in formas.quadros(documento):
        sem_passo, passos = passos_do_quadro(formas.pecas(documento, quadro))
        achados += sem_passo
        for passo, nomes in sorted(passos.items()):
            if len(nomes) > 1:
                achados.append(f"passo {passo}: revela {len(nomes)} peças com nome ({', '.join(nomes)}). "
                               "Conserto: um nome novo por revelação; as outras entram em outro passo, ou como marcador sem rótulo")
    return achados


TRAVAS = {
    "quadro-tela-cheia": quadro_tela_cheia,
    "peca-fora-da-camera": fora_da_camera,
    "paleta-do-mapa": paleta,
    "mapa-traco-e-letra": traco_e_letra,
    "mapa-contraste": contraste,
    "mapa-sem-barra-lateral": barra_lateral,
    "etiqueta-arredondada": etiqueta_arredondada,
    "um-passo-por-revelacao": um_passo_por_revelacao,
}


def conferir(documento, estilo):
    return [f"{trava}: {achado}" for trava, exame in TRAVAS.items() for achado in exame(documento, estilo)]
