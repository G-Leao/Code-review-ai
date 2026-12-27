"""Regras por AST para JavaScript e TypeScript (Fase 6).

O código revisado nunca é executado: o Tree-sitter só monta a árvore
sintática. JavaScript usa a gramática JavaScript (com JSX) e
TypeScript usa a gramática TSX, que aceita tipos e JSX no mesmo
arquivo, como nos projetos React com TypeScript.
"""
import re

import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language, Parser

from app.analyzers.common import finding

PARSERS = {
    "javascript": Parser(Language(tree_sitter_javascript.language())),
    "typescript": Parser(
        Language(tree_sitter_typescript.language_tsx())),
}
LABELS = {"javascript": "JavaScript", "typescript": "TypeScript"}
LOOP_TYPES = {
    "for_statement", "for_in_statement", "while_statement",
    "do_statement",
}
FUNCTION_TYPES = {
    "function_declaration", "function_expression", "arrow_function",
    "method_definition", "generator_function_declaration",
    "generator_function",
}
SENSITIVE_KEY_RE = re.compile(
    r"(?i)token|secret|senha|password|passwd|auth|credential|api[_-]?key")
TS_SUPPRESSION_RE = re.compile(r"@ts-(ignore|nocheck)\b")


def walk(node, ancestors=()):
    """Percorre a árvore sem recursão, carregando os ancestrais."""
    stack = [(node, ancestors)]
    while stack:
        current, parents = stack.pop()
        yield current, parents
        stack.extend(
            (child, (*parents, current))
            for child in reversed(current.children))


def text(node) -> str:
    return node.text.decode("utf-8", "replace") if node else ""


def _arguments(node):
    arguments = node.child_by_field_name("arguments")
    return arguments.named_children if arguments else []


def _member_parts(node):
    """(objeto, propriedade) de `objeto.propriedade`, ou (None, '')."""
    function = node.child_by_field_name("function")
    if not function or function.type != "member_expression":
        return None, ""
    return (function.child_by_field_name("object"),
            text(function.child_by_field_name("property")))


def _is_dynamic(node) -> bool:
    return node is not None and node.type not in ("string", "number")


def analyze(code: str, language: str = "javascript"):
    if language not in PARSERS:
        raise ValueError(f"Linguagem sem regras JS/TS: {language}")
    found = []
    root = PARSERS[language].parse(code.encode()).root_node
    label = LABELS[language]

    def add(node, title, category, severity, certainty, why, risk, fix,
            example=""):
        found.append(finding(language, node.start_point[0] + 1, title,
                             category, severity, certainty, why, risk,
                             fix, example))

    if root.has_error:
        bad = next((n for n, _ in walk(root)
                    if n.type == "ERROR" or n.is_missing), root)
        add(bad, f"Erro de sintaxe {label}", "bug", "critica",
            "confirmado", "O analisador não conseguiu ler este trecho.",
            "O script pode não rodar.",
            "Confira parênteses, chaves e vírgulas.")

    for node, ancestors in walk(root):
        operator = text(node.child_by_field_name("operator"))

        if node.type == "variable_declaration":
            add(node, "Uso de var", "boas_praticas", "baixa", "estilo",
                "var tem escopo de função.",
                "Pode causar confusão de escopo.",
                "Use const ou let.", "const total = 0;")

        elif node.type == "binary_expression" and operator in ("==", "!="):
            sides = (text(node.child_by_field_name("left")),
                     text(node.child_by_field_name("right")))
            if "null" not in sides and "undefined" not in sides:
                add(node, f"Comparação com {operator}", "bug", "media",
                    "possivel", "Há conversão automática de tipos.",
                    "Resultado inesperado.", f"Use {operator}=.",
                    f"if (a {operator}= b) {{}}")

        elif node.type == "assignment_expression":
            left = text(node.child_by_field_name("left"))
            right = node.child_by_field_name("right")
            if left.endswith((".innerHTML", ".outerHTML")) \
                    and _is_dynamic(right):
                add(node, "HTML injetado sem sanitização", "seguranca",
                    "alta", "possivel",
                    "O valor é interpretado como HTML.",
                    "Dados externos podem causar XSS.",
                    "Use textContent ou sanitize o HTML.",
                    "elemento.textContent = valor;")
            if left.endswith(".__proto__"):
                add(node, "Atribuição em __proto__", "seguranca", "alta",
                    "possivel",
                    "Alterar __proto__ muda a cadeia de protótipos.",
                    "Pode contaminar objetos do processo inteiro.",
                    "Use Object.create(null) ou um Map para dados externos.")
            parent = ancestors[-1] if ancestors else None
            if parent and parent.type == "parenthesized_expression" \
                    and len(ancestors) > 1 \
                    and ancestors[-2].type in ("if_statement",
                                               "while_statement",
                                               "do_statement"):
                add(node, "Atribuição dentro da condição", "bug", "media",
                    "possivel",
                    "A condição atribui um valor em vez de comparar.",
                    "O ramo executa pelo valor atribuído, não pela "
                    "comparação esperada.",
                    "Use === para comparar ou mova a atribuição para "
                    "antes da condição.")

        elif node.type == "catch_clause":
            body = node.child_by_field_name("body")
            if body and not body.named_children:
                add(node, "catch vazio", "boas_praticas", "media",
                    "possivel", "O erro é ignorado.",
                    "Falhas ficam escondidas.",
                    "Trate ou registre o erro.",
                    "catch (erro) { console.error(erro); }")

        elif node.type == "debugger_statement":
            add(node, "Depuração esquecida no código", "manutencao",
                "baixa", "confirmado",
                "debugger costuma ser resíduo de depuração.",
                "Pausa a execução com o DevTools aberto em produção.",
                "Remova antes de publicar.")

        elif node.type == "await_expression":
            for ancestor in reversed(ancestors):
                if ancestor.type in FUNCTION_TYPES:
                    break
                if ancestor.type in LOOP_TYPES:
                    add(node, "await dentro de laço", "desempenho",
                        "media", "possivel",
                        "Cada volta espera a anterior terminar.",
                        "Operações independentes viram uma fila lenta.",
                        "Se as voltas forem independentes, junte as "
                        "promises com Promise.all.",
                        "await Promise.all(itens.map(salvar));")
                    break

        elif node.type == "new_expression":
            constructor = text(node.child_by_field_name("constructor"))
            if constructor == "Function":
                add(node, "Execução dinâmica de código", "seguranca",
                    "alta", "possivel",
                    "new Function compila texto como código.",
                    "Com entrada externa, vira execução de comandos.",
                    "Evite; para dados, use um parser como JSON.parse.")

        elif node.type == "call_expression":
            function = text(node.child_by_field_name("function"))
            object_node, property = _member_parts(node)
            args = _arguments(node)

            if function == "eval" or function == "Function":
                add(node, "Execução dinâmica de código", "seguranca",
                    "alta", "possivel", "Executa texto como código.",
                    "Permite injeção de código.",
                    "Use JSON.parse para dados.",
                    "const dados = JSON.parse(texto);")
            elif function in ("setTimeout", "setInterval") and args \
                    and args[0].type == "string":
                add(node, "Timer executando texto como código",
                    "seguranca", "alta", "possivel",
                    "setTimeout/setInterval com texto funciona como eval.",
                    "Texto externo pode virar execução de código.",
                    "Passe uma função em vez de texto.",
                    "setTimeout(() => salvar(), 1000);")
            elif function == "parseInt" and len(args) == 1:
                add(node, "parseInt sem base", "bug", "baixa", "possivel",
                    "Sem a base, o resultado depende do formato do texto.",
                    "Valores como '08' ou '0x10' podem ser lidos de "
                    "forma inesperada.",
                    "Informe a base decimal.",
                    "const numero = parseInt(valor, 10);")
            elif property in ("write", "writeln") \
                    and text(object_node) == "document":
                add(node, "HTML injetado sem sanitização", "seguranca",
                    "alta", "possivel",
                    "document.write injeta HTML direto na página.",
                    "Conteúdo externo pode causar XSS e travar a "
                    "renderização.",
                    "Monte nós do DOM ou use textContent.")
            elif property == "insertAdjacentHTML" and len(args) > 1 \
                    and _is_dynamic(args[1]):
                add(node, "HTML injetado sem sanitização", "seguranca",
                    "alta", "possivel",
                    "O valor é interpretado como HTML.",
                    "Dados externos podem causar XSS.",
                    "Use textContent ou sanitize o HTML.")
            elif property == "setItem" and text(object_node) in (
                    "localStorage", "sessionStorage") and args \
                    and args[0].type == "string" \
                    and SENSITIVE_KEY_RE.search(text(args[0])):
                add(node, "Segredo guardado no navegador", "seguranca",
                    "media", "possivel",
                    "localStorage/sessionStorage é legível por qualquer "
                    "script da página.",
                    "Um XSS consegue roubar o valor guardado.",
                    "Prefira cookie httpOnly definido pelo servidor "
                    "para sessão e token.")
            elif property == "forEach" and args and args[0].type in (
                    "arrow_function", "function_expression") \
                    and text(args[0].children[0]) == "async":
                add(node, "forEach com função assíncrona", "bug", "media",
                    "possivel",
                    "O forEach não espera as promises de cada volta.",
                    "Erros assíncronos somem e o código seguinte roda "
                    "antes de terminar.",
                    "Use for...of com await ou Promise.all com map.",
                    "await Promise.all(itens.map(async (item) => {}));")
            elif property == "then" and len(args) < 2:
                parent = ancestors[-1] if ancestors else None
                # Só a chamada solta como instrução: se o resultado é
                # guardado, retornado ou encadeado com catch, o
                # tratamento pode estar em outro lugar.
                if parent and parent.type == "expression_statement":
                    add(node, "Promise sem tratamento de erro", "bug",
                        "media", "possivel",
                        "A promise tem then, mas nenhum catch.",
                        "Uma rejeição vira erro não tratado e some do "
                        "fluxo.",
                        "Adicione .catch ou trate com try/catch e await.")

        elif node.type == "jsx_attribute":
            name = text(node.children[0]) if node.children else ""
            if name == "dangerouslySetInnerHTML":
                add(node, "HTML injetado sem sanitização", "seguranca",
                    "alta", "possivel",
                    "O React injeta o valor como HTML sem escapar.",
                    "Conteúdo externo pode causar XSS.",
                    "Renderize texto ou sanitize com biblioteca "
                    "reconhecida antes.")

        elif node.type == "jsx_opening_element":
            attributes = {}
            for child in node.children:
                if child.type == "jsx_attribute" and child.children:
                    attributes[text(child.children[0])] = text(child)
            target = attributes.get("target", "")
            rel = attributes.get("rel", "")
            if "_blank" in target and "noopener" not in rel \
                    and "noreferrer" not in rel:
                add(node, "Link _blank sem rel seguro", "seguranca",
                    "media", "possivel",
                    "A página aberta recebe acesso ao window.opener.",
                    "Ela pode redirecionar a aba original para uma "
                    "página falsa.",
                    "Adicione rel=\"noopener noreferrer\".")

        elif language == "typescript" and node.type == "predefined_type" \
                and text(node) == "any" \
                and not (ancestors and ancestors[-1].type == "as_expression"):
            add(node, "Tipo any explícito", "boas_praticas", "media",
                "possivel",
                "any desliga a checagem de tipos naquele ponto.",
                "Erros de formato passam pelo compilador e aparecem "
                "em produção.",
                "Use um tipo concreto ou unknown com validação.")

        elif language == "typescript" and node.type == "non_null_expression":
            add(node, "Asserção de não nulo", "bug", "media", "possivel",
                "O ! promete ao compilador que o valor nunca é nulo.",
                "Se for nulo em produção, o erro aparece sem o "
                "TypeScript avisar.",
                "Trate o caso nulo ou valide antes de usar.")

        elif language == "typescript" and node.type == "as_expression":
            value = node.children[0] if node.children else None
            asserted = text(node.children[-1]) if node.children else ""
            if asserted == "any":
                add(node, "Conversão para any", "boas_praticas", "media",
                    "possivel",
                    "as any desliga a checagem de tipos naquele ponto.",
                    "Erros de formato passam pelo compilador.",
                    "Use um tipo concreto ou unknown com validação.")
            elif value is not None and value.type == "as_expression":
                add(node, "Conversão dupla de tipo", "boas_praticas",
                    "media", "possivel",
                    "Converter em duas etapas força um tipo que o "
                    "compilador recusou direto.",
                    "O formato real pode ser outro e o erro só aparece "
                    "em produção.",
                    "Valide o formato em tempo de execução antes de "
                    "assumir o tipo.")

        elif language == "typescript" and node.type == "comment" \
                and TS_SUPPRESSION_RE.search(text(node)):
            add(node, "Erro do TypeScript suprimido", "manutencao",
                "media", "possivel",
                "@ts-ignore/@ts-nocheck esconde o erro em vez de "
                "corrigir o tipo.",
                "O problema continua e some do radar do compilador.",
                "Corrija o tipo; se for inevitável, use "
                "@ts-expect-error com o motivo ao lado.")

    return found


def analyze_typescript(code: str):
    return analyze(code, "typescript")
