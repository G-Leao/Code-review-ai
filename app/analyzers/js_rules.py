import tree_sitter_javascript
from tree_sitter import Language, Parser

from app.analyzers.common import finding

PARSER = Parser(Language(tree_sitter_javascript.language()))


def walk(node):
    stack = [node]
    while stack:  # sem recursão, para aguentar árvores profundas
        current = stack.pop()
        yield current
        stack.extend(reversed(current.children))


def text(node) -> str:
    return node.text.decode() if node else ""


def analyze(code: str):
    found = []
    root = PARSER.parse(code.encode()).root_node

    def add(node, title, category, severity, certainty, why, risk, fix, example=""):
        found.append(finding("javascript", node.start_point[0] + 1, title, category,
                             severity, certainty, why, risk, fix, example))

    if root.has_error:
        bad = next((n for n in walk(root) if n.type == "ERROR" or n.is_missing), root)
        add(bad, "Erro de sintaxe JavaScript", "bug", "critica", "confirmado",
            "O analisador não conseguiu ler este trecho.", "O script pode não rodar.",
            "Confira parênteses, chaves e vírgulas.")
    for node in walk(root):
        operator = text(node.child_by_field_name("operator"))
        if node.type == "variable_declaration":
            add(node, "Uso de var", "boas_praticas", "baixa", "estilo",
                "var tem escopo de função.", "Pode causar confusão de escopo.",
                "Use const ou let.", "const total = 0;")
        elif operator in ("==", "!=") and "null" not in (
                text(node.child_by_field_name("left")),
                text(node.child_by_field_name("right"))):
            add(node, f"Comparação com {operator}", "bug", "media", "possivel",
                "Há conversão automática de tipos.", "Resultado inesperado.",
                f"Use {operator}=.", f"if (a {operator}= b) {{}}")
        elif node.type == "call_expression" and text(
                node.child_by_field_name("function")) == "eval":
            add(node, "Uso de eval", "seguranca", "alta", "possivel",
                "Executa texto como código.", "Permite injeção de código.",
                "Use JSON.parse para dados.", "const dados = JSON.parse(texto);")
        elif node.type == "assignment_expression":
            left = text(node.child_by_field_name("left"))
            right = node.child_by_field_name("right")
            if left.endswith(".innerHTML") and right.type != "string":
                add(node, "innerHTML com valor dinâmico", "seguranca", "alta",
                    "possivel", "O valor é interpretado como HTML.",
                    "Dados externos podem causar XSS.", "Use textContent.",
                    "elemento.textContent = valor;")
        elif node.type == "catch_clause":
            body = node.child_by_field_name("body")
            if body and not body.named_children:
                add(node, "catch vazio", "boas_praticas", "media", "possivel",
                    "O erro é ignorado.", "Falhas ficam escondidas.",
                    "Trate ou registre o erro.", "catch (erro) { console.error(erro); }")
    return found
