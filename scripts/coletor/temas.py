import re

from scripts.coletor.filtro import dobrar

TERMOS = {
    "saúde": (
        r"medic[oa]s?|remedios?|doencas?|doente|ansiedade|ansios[oa]|depress\w+|deprimid[oa]|terapia|terapeuta",
        r"psicolog\w+|psiquiatr\w+|hospital|internad[oa]|cirurgia|exames? de|insonia|tdah|autis\w+|panico|burnout",
        r"cancer|tumor|diabet\w+|gravid[ae]\w*|rivotril|ritalina|venvanse|sertralina|antidepressivos?|tarja preta",
        r"(?:minha|sua|nossa) saude|problemas? de saude|abort(?:o|os|ei|ou)|hiv|aids|dsts?|sifilis|suicid\w+|me matar",
        r"bebad[oa]s?|bebida|alcool\w*|embriagad\w+|bebendo (?:muito|demais)|maconha|cocaina|drogad[oa]|usando drogas?|vicio|viciad[oa]",
        r"pregnan\w+|abortion|drunk|embarazad\w*|embarazo|enferm[oa]s?|enfermedad\w*|borrachos?|(?:estoy|estaba) borracha",
        r"врач\w*|больниц\w+|болезн\w+|болен|больна|болею|депресси\w+|беремен\w+|аборт\w*|психолог\w*|психиатр\w*",
        r"таблетк\w+|операци\w+|пьян\w+|алкогол\w+|наркотик\w*|диагноз\w*|(?:мое|свое) здоровье",
    ),
    "família": (
        r"(?:meus?|nossos?) (?:pai|pais|filhos?|irmaos?|avos?|tios?|primos?|sogros?|sobrinhos?)|mamae|papai",
        r"(?:minhas?|nossas?) (?:mae|filhas?|irmas?|familia|avos?|tias?|primas?|sogras?|sobrinhas?)",
        r"my (?:mom|mother|dad|father|wife|husband|son|daughter|brother|sister|family)",
        r"mis? (?:madre|padres?|mama|papa|herman[oa]s?|hij[oa]s?|abuel[oa]s?|familia)",
        r"мам[аеуы]|мамои|пап[аеуы]|папои|отец|отца|отцу|матери?|матерью|сестр\w+|брат(?:а|у|ом|ья)?|сын(?:а|у|ом)?|доч(?:ь|ка|ки|ку|ери)",
        r"бабушк\w+|дедушк\w+|семь(?:я|и|е|ю|еи)",
    ),
    "relacionamento": (
        r"namor(?!al\b)\w+|noiv[oa]s?|esposa|meu marido|minha mulher|(?:minha|meu) ex|casamento|divorci\w+|divorce\w*",
        r"separacao|relacionamento|(?:termin|briguei|sai|fiquei)\w* com el[ae]|traicao|traiu|traind[oa]|me trai|chifre|amante",
        r"sexo|sexual\w*|trans(?:ar|ei|ou|ando)|tesao|camisinha|nudes?|(?:have|having|had) sex|girlfriend|boyfriend|cheat(?:ed|ing) on",
        r"novi[oa]s?|espos[oa]s|mi (?:mujer|marido)|infiel|me engano con",
        r"жен(?:а|е|у|ои)|муж(?:а|у|ем)?|девушк(?:а|и|е|у|ои)|развод\w*|измен(?:а|ил|ила|яет|ял|яла)|секс\w*|расстал\w+|люблю тебя",
    ),
    "dinheiro": (
        r"dinheiro|grana|salarios?|dividas?|endividad[oa]|falid[oa]|conta [^.]{0,12}no vermelho|aluguel|boletos?|minha renda",
        r"conta bancaria|emprestimo|usdt|(?:to|estou|estava|fiquei) devendo|(?:um|meu|o) pix|pix de|ganho [^ ]+ (?:mil|reais|k)",
        r"(?:conseguir|ganhar) [^ ]+ (?:dolar\w*|reais)|devo [^ ]+ (?:mil|reais|conto|k)|money|debts?|(?:am|m|was) broke",
        r"(?:perdi|perdeu|gastei|devo|devendo|dinheiro)[^.\n]{0,40}(?:apostas?|bets?|cassino|tigrinho)|cassino|tigrinho",
        r"dinero|deudas?|sueldo|prestamos?|деньг\w*|денег|долг(?:а|и|ов|ах)?|зарплат\w*|кредит\w*|заи?м(?:а|ы)?",
    ),
}
TEMAS = {tema: re.compile(rf"\b(?:{'|'.join(termos)})\b") for tema, termos in TERMOS.items()}


def temas_intimos(texto):
    simples = dobrar(texto)
    return [tema for tema, padrao in TEMAS.items() if padrao.search(simples)]
