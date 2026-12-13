"""Regras com AST. O código é lido, nunca executado."""
import ast

from app.config import MAX_FUNCTION_LINES
from app.schemas.review import Certainty, Finding, Severity


def check_long_function(node: ast.AST) -> Finding | None:
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return None
    size = node.end_lineno - node.lineno + 1
    if size <= MAX_FUNCTION_LINES:
        return None
    return Finding(
        title=f"Função longa: {node.name} ({size} linhas)",
        category="manutencao", severity=Severity.BAIXA,
        certainty=Certainty.ESTILO, line=node.lineno,
        explanation=f"A função passa de {MAX_FUNCTION_LINES} linhas.",
        consequence="Fica mais difícil entender e testar.",
        suggestion="Divida em funções menores.",
        example="def validar(dados): ...\ndef salvar(dados): ...",
    )


def check_broad_except(node: ast.AST) -> Finding | None:
    if not isinstance(node, ast.ExceptHandler):
        return None
    is_bare = node.type is None
    is_broad = isinstance(node.type, ast.Name) and node.type.id == "Exception"
    if not (is_bare or is_broad):
        return None
    return Finding(
        title="Tratamento de exceção genérico",
        category="boas_praticas", severity=Severity.MEDIA,
        certainty=Certainty.POSSIVEL, line=node.lineno,
        explanation="O except captura erros demais.",
        consequence="Bugs podem ficar escondidos.",
        suggestion="Capture apenas as exceções esperadas.",
        example="except ValueError:\n    ...",
    )


def check_mutable_default(node: ast.AST) -> Finding | None:
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return None
    defaults = node.args.defaults + node.args.kw_defaults
    if not any(isinstance(d, ast.List | ast.Dict | ast.Set) for d in defaults):
        return None
    return Finding(
        title=f"Argumento padrão mutável em {node.name}",
        category="bug", severity=Severity.MEDIA,
        certainty=Certainty.CONFIRMADO, line=node.lineno,
        explanation="O valor padrão é criado uma vez e compartilhado.",
        consequence="Alterações podem vazar de uma chamada para outra.",
        suggestion="Use None e crie o objeto dentro da função.",
        example="def add(item, lista=None):\n    lista = [] if lista is None else lista",
    )


def check_eval(node: ast.AST) -> Finding | None:
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
        return None
    if node.func.id not in {"eval", "exec"}:
        return None
    return Finding(
        title=f"Uso de {node.func.id}",
        category="seguranca", severity=Severity.ALTA,
        certainty=Certainty.POSSIVEL, line=node.lineno,
        explanation="Executa texto como código.",
        consequence="Com entrada externa, permite executar comandos.",
        suggestion="Evite; para literais, use ast.literal_eval.",
        example="valor = ast.literal_eval(texto)",
    )


def check_name(node: ast.AST) -> Finding | None:
    if not isinstance(node, ast.FunctionDef) or node.name == node.name.lower():
        return None
    return Finding(
        title=f"Nome fora do padrão PEP 8: {node.name}",
        category="semantica", severity=Severity.BAIXA,
        certainty=Certainty.ESTILO, line=node.lineno,
        explanation="Funções usam snake_case.",
        consequence="Reduz a consistência do código.",
        suggestion="Renomeie e atualize as chamadas.",
        example="def calcular_total(): ...",
    )


# Para criar uma regra: escreva a função e adicione-a aqui.
RULES = [check_long_function, check_broad_except, check_mutable_default,
         check_eval, check_name]


def analyze(tree: ast.AST) -> list[Finding]:
    results = (rule(node) for node in ast.walk(tree) for rule in RULES)
    return [finding for finding in results if finding]
