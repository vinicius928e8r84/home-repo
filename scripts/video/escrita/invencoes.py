import re

NUMERO = re.compile(
    r"\d+(?:[.,]\d+)*|\b(?:two|three|four|five|six|seven|eight|nine|ten"
    r"|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|dozens?|hundreds?|thousands?|millions?|half|twice|double|triple"
    r"|dois|duas|três|quatro|cinco|seis|sete|oito|nove|dez"
    r"|onze|doze|treze|quatorze|catorze|quinze|dezesseis|dezessete|dezoito|dezenove|vinte|trinta|quarenta|cinquenta|sessenta|setenta|oitenta|noventa|dúzias?|cem|centenas?|mil|milhares|milhões|metade|dobro|triplo)\b",
    re.IGNORECASE,
)
URGENCIA = re.compile(
    r"\b(?:now|today|tonight|tomorrow|hurry|last chance|limited|only until|before it's too late|deadline|soon|immediately|instantly"
    r"|agora|hoje|amanhã|já|corra|última chance|últimas?|limitad[oa]s?|só até|prazo|antes que|imediatamente|na hora)\b",
    re.IGNORECASE,
)
PROMESSA = re.compile(
    r"\b(?:guaranteed?|always|never|every time|free|best|fastest|zero|no effort|100%|forever"
    r"|garantid[oa]s?|garante|garantimos|sempre|nunca|grátis|de graça|gratuit[oa]s?|melhor|mais rápid[oa]|sem esforço|para sempre)\b",
    re.IGNORECASE,
)


def _achados(padrao, texto):
    return {a.lower() for a in padrao.findall(texto)}


def invencoes(troca, base):
    return sorted(a for padrao in (NUMERO, URGENCIA, PROMESSA) for a in _achados(padrao, troca) - _achados(padrao, base))
