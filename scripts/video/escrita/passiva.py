import re

IRREGULARES = {
    "written": "wrote", "made": "made", "done": "did", "built": "built", "given": "gave", "taken": "took", "read": "read", "sent": "sent",
    "found": "found", "run": "ran", "broken": "broke", "chosen": "chose", "driven": "drove", "seen": "saw", "shown": "showed", "told": "told",
    "caught": "caught", "held": "held", "kept": "kept", "hidden": "hid", "known": "knew", "led": "led", "paid": "paid", "put": "put",
    "said": "said", "set": "set", "sold": "sold", "taught": "taught", "thrown": "threw", "won": "won", "bought": "bought", "brought": "brought",
}
FEITOS = {
    "feit": "fez fizeram", "escrit": "escreveu escreveram", "vist": "viu viram", "dit": "disse disseram", "abert": "abriu abriram",
    "pag": "pagou pagaram", "cobert": "cobriu cobriram", "post": "pôs puseram", "eleit": "elegeu elegeram",
    "impost": "impôs impuseram", "propost": "propôs propuseram", "compost": "compôs compuseram", "opost": "",
}
POR_SEM_AGENTE = (
    r"(?:dias?|m[eê]s|meses|anos?|horas?|semanas?|minutos?|segundos?|vez(?:es)?|isso|isto|aqui|ali|lá|causa|conta|meio|motivos?|razão|razões|falta|medo|amor|lei|ordem|segurança"
    r"|e-mail|telefone|engano|acaso|sorte|azar|exemplo|padrão|volta|fora|dentro|cima|baixo|trás|perto|fim|último|enquanto|completo|inteiro|escrito|favor|tod[oa]s?|pouco|muito|tanto|mais|menos"
    r"|\d\S*|(?!mulher)\w+[aei]r)"
)
OBJETO = {"i": "me", "he": "him", "she": "her", "we": "us", "they": "them"}
SUJEITO = {"me": "I", "him": "he", "her": "she", "us": "we", "them": "they"}
NAO_FEZ = {
    "en": r"(?:\w+ing|hand|default|design|accident|mistake|now|then|itself|themselves|far|chance|email|mail|name|its|keyboard|mouse|\d\S*|the (?:time|end|way|hour|day)|monday|friday|tomorrow|tonight)",
    "pt": r"(?:menos|mais|preço|valor|internet|celular|navegador|site|link|e-mail|telefone|nome|caminho|botão|teclado|fato|motivo|lado|metade|primeira|última)",
}
FIM_DO_AGENTE = {
    "en": r"(?=\s+(?:just|right|and|but|so|because|when|while|that|which|who|in|on|at|for|with|without|to|before|after|as|if|yesterday|today)\b|[,.;:?!…)]|$)",
    "pt": r"(?=\s+(?:e|mas|porque|quando|que|em|no|na|nos|nas|para|com|sem|antes|depois|se|ontem|hoje)\b|[,.;:?!…)]|$)",
}
VOZ = {
    "en": re.compile(
        rf"\b(?P<ser>is|are|was|were|been|being|be|gets?|got)\s+(?:(?P<modo>\w+ly)\s+)?(?P<feito>{'|'.join(IRREGULARES)}|(?!followed|accompanied)\w{{2,}}ed)\s+by\s+"
        rf"(?!{NAO_FEZ['en']}\b)(?P<agente>\w[\w'’-]*(?:\s+[\w'’-]+){{0,4}}?){FIM_DO_AGENTE['en']}",
        re.IGNORECASE,
    ),
    "pt": re.compile(
        rf"\b(?P<ser>foi|foram|é|são|era|eram|será|serão|ser|sendo|sido)\s+(?:(?P<modo>\w+mente)\s+)?(?P<feito>(?:{'|'.join(FEITOS)}|\w{{2,}}[ai]d)[oa]s?)\s+"
        rf"(?P<por>pel[oa]s?|por(?=\s+(?!{POR_SEM_AGENTE}\b)\w))\s+"
        rf"(?!{NAO_FEZ['pt']}\b)(?P<agente>\w[\w-]*(?:\s+[\w-]+){{0,4}}?){FIM_DO_AGENTE['pt']}",
        re.IGNORECASE,
    ),
}
COMECO = {
    "en": re.compile(r"^(?:.*[,;:]\s+)?(?:(?:and|but|so|because|when|then|okay)\s+)*", re.IGNORECASE),
    "pt": re.compile(r"^(?:.*[,;:]\s+)?(?:(?:e|mas|então|porque|quando)\s+)*", re.IGNORECASE),
}
PARTE_DE_FRASE = re.compile(r"\b(?:that|which|who|que|qual|onde|have|has|had|to|can|will|not|não)\b", re.IGNORECASE)
NAO_E_OBJETO = re.compile(
    r"^(?:no|none|nobody|nothing|neither|never|few|then|later|now|today|yesterday|once"
    r"|nenhum|nenhuma|ninguém|nada|nem|nunca|jamais|depois|antes|agora|hoje|ontem|já|também|só|aqui|ali|lá)\b",
    re.IGNORECASE,
)
SUJEITO_ATE = 6


def achar(frase, idioma):
    return VOZ[idioma].search(frase)


def _agente(achado, idioma):
    agente = achado["agente"]
    if idioma == "en":
        return SUJEITO.get(agente.lower(), agente)
    por = achado["por"].lower()
    return agente if por == "por" else f"{por[3:]} {agente}"


def _ativo_pt(achado):
    feito = re.sub(r"[oa]s?$", "", achado["feito"].lower())
    plural = achado["por"].lower().endswith("s") or achado["por"].lower() == "por" and achado["agente"].split()[0].lower().endswith("s")
    if achado["agente"].lower() in ("mim", "nós"):
        return None
    if feito in FEITOS:
        return FEITOS[feito].split()[plural] if FEITOS[feito] else None
    return feito[:-2] + ("aram" if plural else "ou") if feito.endswith("ad") else None


def _verbo(achado, idioma):
    if achado["ser"].lower() not in ("was", "were", "foi", "foram"):
        return None
    if idioma == "pt":
        return _ativo_pt(achado)
    feito = achado["feito"].lower()
    return IRREGULARES.get(feito, feito)


def _com_a_caixa(texto, maiuscula):
    return texto[:1].upper() + texto[1:] if maiuscula else texto


def _objeto(sujeito, idioma):
    primeira = sujeito.split(" ")[0]
    if idioma == "en" and sujeito.lower() in OBJETO:
        return OBJETO[sujeito.lower()]
    comum = primeira.lower() in {"the", "a", "an", "this", "that", "my", "your", "our", "it", "you", "every", "each", "o", "os", "as", "um", "uma", "este", "esta", "esse", "essa", "cada"}
    return sujeito[:1].lower() + sujeito[1:] if comum else sujeito


def ativa(frase, idioma):
    achado = achar(frase, idioma)
    agente, verbo = _agente(achado, idioma), _verbo(achado, idioma)
    comeco = COMECO[idioma].match(frase).end()
    sujeito = frase[comeco:achado.start()].strip()
    if comeco > achado.start() or verbo is None or not sujeito or len(sujeito.split()) > SUJEITO_ATE or PARTE_DE_FRASE.search(sujeito) or NAO_E_OBJETO.match(sujeito):
        return f"comece por quem faz: “{_com_a_caixa(agente, True)} …”"
    if achado["modo"]:
        verbo = f"{achado['modo']} {verbo}" if idioma == "en" else f"{verbo} {achado['modo']}"
    nova = f"{_com_a_caixa(agente, comeco == 0)} {verbo} {_objeto(sujeito, idioma)}"
    return frase[:comeco] + nova + frase[achado.end():]
