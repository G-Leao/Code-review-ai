"""Checagens que cruzam HTML, CSS e JavaScript."""
import re

import tinycss2

from app.analyzers import css_rules
from app.analyzers.common import finding
from app.analyzers.html_rules import Page

NAMES = {"css": "style.css", "javascript": "script.js"}


def analyze(files: dict[str, str]):
    html, css, js = (files.get(k, "") for k in ("html", "css", "javascript"))
    if not html.strip():
        return []
    found, tags = [], Page(html).tags
    ids = {a["id"] for _, a, _ in tags if "id" in a}
    classes = {c for _, a, _ in tags for c in a.get("class", "").split()}

    def add(file, line, title, certainty, why, fix):
        found.append(finding(file, line, title, "integracao", "media", certainty, why,
                             "Estilo ou comportamento pode não funcionar.", fix))

    refs = []
    for tag, attrs, line in tags:
        is_css = tag == "link" and "stylesheet" in attrs.get("rel", "")
        ref = attrs.get("href" if is_css else "src", "")
        if (is_css or tag == "script") and ref and not ref.startswith(("http", "//", "data:")):
            name = ref.split("?")[0].removeprefix("./")
            refs.append(name)
            if name != NAMES["css" if is_css else "javascript"]:
                add("html", line, f"Referência não enviada: {name}", "possivel",
                    "O arquivo não é um dos três analisados.", "Confira o caminho.")
    for key, name in NAMES.items():
        if files.get(key, "").strip() and name not in refs:
            add("html", None, f"{name} não está ligado ao HTML", "confirmado",
                "Não há referência a esse nome no HTML.", f"Referencie {name}.")
    for match in re.finditer(r"""(getElementById|querySelector(?:All)?)\(\s*['"]([#.]?)([\w-]+)['"]""", js):
        method, mark, name = match.groups()
        kind = "#" if method == "getElementById" else mark
        if (kind == "#" and name not in ids) or (kind == "." and name not in classes):
            line = js.count("\n", 0, match.start()) + 1
            add("javascript", line, f"Elemento não encontrado: {kind}{name}", "possivel",
                "Não existe no HTML (pode ser criado em execução).", "Confira o nome.")
    for rule in css_rules.rules(css):
        if rule.type != "qualified-rule":
            continue
        selector = re.sub(r"\[.*?\]", "", tinycss2.serialize(rule.prelude))
        for mark, name in re.findall(r"([.#])(-?[_a-zA-Z][\w-]*)", selector):
            if name not in (ids if mark == "#" else classes) and name not in js:
                add("css", rule.source_line, f"Seletor sem elemento: {mark}{name}",
                    "possivel", "Nenhum elemento do HTML usa esse nome.",
                    "Corrija o nome ou remova a regra.")
    return found
