import re

import tinycss2

from app.analyzers.common import finding


def rules(code: str):
    return tinycss2.parse_stylesheet(code, skip_comments=True, skip_whitespace=True)


def analyze(code: str):
    found, seen = [], set()

    def add(line, title, category, severity, certainty, why, risk, fix):
        found.append(finding("css", line, title, category, severity, certainty,
                             why, risk, fix))

    clean = re.sub(r"""/\*.*?\*/|"(\\.|[^"\\])*"|'(\\.|[^'\\])*'""", "", code, flags=re.DOTALL)
    if clean.count("{") != clean.count("}"):
        add(None, "Chaves desbalanceadas", "estrutura", "alta", "confirmado",
            "Há chave aberta ou fechada sobrando.", "Regras podem ser ignoradas.",
            "Confira os pares de chaves.")
    for rule in rules(code):
        if rule.type == "error":
            add(rule.source_line, "Erro de sintaxe CSS", "estrutura", "alta",
                "confirmado", rule.message, "A regra é ignorada.", "Corrija a regra.")
        if rule.type != "qualified-rule":
            continue
        selector = tinycss2.serialize(rule.prelude).strip()
        if selector in seen:
            add(rule.source_line, f"Seletor repetido: {selector}", "manutencao",
                "baixa", "estilo", "O seletor aparece mais de uma vez.",
                "Estilos podem se sobrescrever.", "Una as regras.")
        seen.add(selector)
        props = set()
        for item in tinycss2.parse_blocks_contents(rule.content, True, True):
            if item.type != "declaration":
                continue
            if item.important:
                add(item.source_line, f"Uso de !important em {item.name}",
                    "especificidade", "baixa", "estilo", "Força a prioridade.",
                    "Fica difícil sobrescrever.", "Ajuste o seletor.")
            if item.name in props:
                add(item.source_line, f"Propriedade repetida: {item.name}",
                    "manutencao", "baixa", "possivel",
                    "Repetida na mesma regra (pode ser um fallback proposital).",
                    "Um valor pode anular o outro.", "Mantenha só o necessário.")
            props.add(item.name)
    return found
