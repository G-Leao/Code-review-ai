"""Núcleo de revisão de diff: puro, sem rede e sem executar o código revisado.

Recebe um diff unificado (o formato de `git diff` e de um pull request),
aponta problemas apenas nas linhas adicionadas, calcula um veredito e
gera o relatório em Markdown. A IA é opcional e entra por cima daqui:
este módulo também sabe redigir segredos antes do envio e validar os
achados que ela devolver.
"""
import re
import unicodedata
from dataclasses import asdict, dataclass, field

SEVERITIES = ("critica", "alta", "media", "baixa")
PENALTIES = {"critica": 30, "alta": 20, "media": 10, "baixa": 3}
MAX_LINE_CHARS = 120
LARGE_FILE_LINES = 500

HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
SECRET_VALUE_RE = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|access[_-]?key|"
    r"private[_-]?key|client[_-]?secret)\b\s*[:=]\s*['\"][^'\"]{4,}['\"]")
KNOWN_TOKEN_RE = re.compile(
    r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|"
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)")
REDACT_RE = re.compile(
    r"(ghp_[A-Za-z0-9]+|github_pat_[A-Za-z0-9_]+|sk-[A-Za-z0-9_-]+|"
    r"AKIA[0-9A-Z]{16}|(?i:(password|passwd|secret|token|api[_-]?key)\s*[:=]\s*)"
    r"['\"][^'\"]*['\"])")


@dataclass
class AddedLine:
    number: int
    content: str


@dataclass
class FileDiff:
    old_path: str = ""
    new_path: str = ""
    status: str = "modified"  # added | modified | deleted | renamed
    binary: bool = False
    added: list[AddedLine] = field(default_factory=list)
    removed_count: int = 0

    @property
    def path(self) -> str:
        return self.new_path or self.old_path

    def summary(self) -> dict:
        return {"path": self.path, "status": self.status,
                "binary": self.binary, "added_lines": len(self.added),
                "removed_lines": self.removed_count}


@dataclass
class DiffFinding:
    title: str
    category: str
    severity: str
    certainty: str
    file: str
    line: int | None
    explanation: str
    consequence: str
    suggestion: str
    example: str = ""
    source: str = "estatica"
    snippet: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _clean_path(raw: str) -> str:
    path = raw.strip().split("\t")[0].strip('"')
    if path == "/dev/null":
        return ""
    return re.sub(r"^[ab]/", "", path)


def parse_unified_diff(text: str) -> list[FileDiff]:
    """Lê diff de `git diff`/PR e também diff unificado simples."""
    files: list[FileDiff] = []
    current: FileDiff | None = None
    new_line = 0
    in_hunk = False

    def start() -> FileDiff:
        nonlocal current
        current = FileDiff()
        files.append(current)
        return current

    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            current = start()
            parts = raw.split(" b/", 1)
            if len(parts) == 2:
                current.old_path = _clean_path(parts[0].removeprefix("diff --git "))
                current.new_path = _clean_path("b/" + parts[1])
            in_hunk = False
            continue
        if raw.startswith("--- "):
            if current is None or current.added or in_hunk:
                current = start()
            current.old_path = _clean_path(raw[4:])
            if not current.old_path:
                current.status = "added"
            in_hunk = False
            continue
        if raw.startswith("+++ "):
            if current is None:
                current = start()
            current.new_path = _clean_path(raw[4:])
            if not current.new_path:
                current.status = "deleted"
            continue
        if current is None:
            continue
        if raw.startswith("new file"):
            current.status = "added"
        elif raw.startswith("deleted file"):
            current.status = "deleted"
        elif raw.startswith("rename from "):
            current.old_path = raw.removeprefix("rename from ").strip()
            current.status = "renamed"
        elif raw.startswith("rename to "):
            current.new_path = raw.removeprefix("rename to ").strip()
            current.status = "renamed"
        elif raw.startswith(("Binary files", "GIT binary patch")):
            current.binary = True
        elif match := HUNK_RE.match(raw):
            new_line = int(match.group(1))
            in_hunk = True
        elif in_hunk:
            if raw.startswith("+"):
                current.added.append(AddedLine(new_line, raw[1:]))
                new_line += 1
            elif raw.startswith("-"):
                current.removed_count += 1
            elif raw.startswith("\\"):
                continue
            else:  # linha de contexto
                new_line += 1
    return [f for f in files if f.path]


def redact(text: str) -> str:
    return REDACT_RE.sub("[REDIGIDO]", text)


def redact_diff_for_ai(text: str) -> str:
    """Segredo nunca sai daqui: a IA recebe o diff já redigido."""
    return "\n".join(redact(line) for line in text.splitlines())


def _finding(file: FileDiff, line: AddedLine | None, title: str, category: str,
             severity: str, certainty: str, explanation: str,
             consequence: str, suggestion: str, example: str = "") -> DiffFinding:
    snippet = redact(line.content.strip())[:200] if line else ""
    return DiffFinding(
        title=title, category=category, severity=severity, certainty=certainty,
        file=file.path, line=line.number if line else None,
        explanation=explanation, consequence=consequence,
        suggestion=suggestion, example=example, snippet=snippet)


# (padrão, título, categoria, severidade, certeza, explicação, consequência, sugestão)
LINE_RULES = [
    (KNOWN_TOKEN_RE, "Possível credencial no código", "seguranca", "critica",
     "confirmado", "A linha contém algo com formato de token ou chave privada.",
     "Quem tiver acesso ao repositório pode usar essa credencial.",
     "Revogue a credencial, remova do histórico e use variável de ambiente."),
    (SECRET_VALUE_RE, "Segredo escrito direto no código", "seguranca", "critica",
     "possivel", "Senha, token ou chave atribuídos como texto literal.",
     "O segredo vaza para o histórico do Git e para quem clonar o projeto.",
     "Mova para variável de ambiente e leia com os.getenv/process.env."),
    (re.compile(r"\b(eval|exec)\s*\(|new Function\s*\("),
     "Execução dinâmica de código", "seguranca", "alta", "possivel",
     "eval/exec/Function executam texto como código.",
     "Com entrada externa, vira execução remota de comandos.",
     "Evite; para dados, use um parser (json, ast.literal_eval)."),
    (re.compile(r"shell\s*=\s*True|os\.system\s*\(|child_process.*exec\s*\("),
     "Comando de shell sem isolamento", "seguranca", "alta", "possivel",
     "O comando passa pelo shell, que interpreta caracteres especiais.",
     "Entrada externa pode injetar comandos extras.",
     "Passe os argumentos como lista, sem shell."),
    # SQL com valor dinâmico: f-string/template ({...}) ou texto
    # fechado seguido de +, % ou .format(. Query parametrizada
    # ("... WHERE id = %s", (id,)) não dispara: depois da aspa vem
    # vírgula, não operador.
    (re.compile(r"(?i)\b(select|insert|update|delete)\b[^'\"]*"
                r"(\{[^}]+\}|['\"]\s*(\+|%|\.format\())"),
     "SQL montado com concatenação", "seguranca", "alta", "possivel",
     "A consulta mistura texto fixo com valores dinâmicos.",
     "Abre espaço para SQL injection.",
     "Use parâmetros da biblioteca de banco (placeholders)."),
    (re.compile(r"innerHTML\s*=|dangerouslySetInnerHTML|document\.write\s*\("),
     "HTML injetado sem sanitização", "seguranca", "alta", "possivel",
     "Conteúdo dinâmico entra direto no DOM como HTML.",
     "Pode virar XSS se o conteúdo vier do usuário.",
     "Use textContent ou sanitize com uma biblioteca reconhecida."),
    (re.compile(r"verify\s*=\s*False|rejectUnauthorized\s*:\s*false"),
     "Verificação TLS desligada", "seguranca", "alta", "confirmado",
     "A conexão aceita qualquer certificado.",
     "Permite interceptação da comunicação (man-in-the-middle).",
     "Mantenha a verificação ligada e corrija o certificado."),
    (re.compile(r"pickle\.loads?\s*\(|yaml\.load\s*\((?![^)]*SafeLoader)"),
     "Desserialização insegura", "seguranca", "alta", "possivel",
     "pickle/yaml.load podem executar código ao ler dados.",
     "Arquivo malicioso vira execução de código.",
     "Use json ou yaml.safe_load."),
    (re.compile(r"^\s*except\s*:\s*$|^\s*except\s+Exception\s*:\s*$"),
     "Tratamento de exceção genérico", "boas_praticas", "media", "possivel",
     "O except captura erros demais.",
     "Bugs reais ficam escondidos atrás do tratamento genérico.",
     "Capture apenas as exceções esperadas."),
    (re.compile(r"def\s+\w+\([^)]*=\s*(\[\]|\{\}|set\(\))"),
     "Argumento padrão mutável", "bug", "media", "confirmado",
     "O valor padrão é criado uma vez e compartilhado entre chamadas.",
     "Alterações vazam de uma chamada para outra.",
     "Use None e crie o objeto dentro da função."),
    (re.compile(r"http://(?!localhost|127\.0\.0\.1)"),
     "URL sem HTTPS", "seguranca", "media", "possivel",
     "A comunicação vai sem criptografia.",
     "Dados podem ser lidos ou alterados no caminho.",
     "Use https://."),
    (re.compile(r"\b(console\.log|debugger)\b"),
     "Depuração esquecida no código", "manutencao", "baixa", "confirmado",
     "console.log/debugger costumam ser resíduo de depuração.",
     "Polui o console e pode expor dados em produção.",
     "Remova ou troque por um logger de verdade."),
    # Regras JS/TS por linha (Fase 6): só nos arquivos dessas
    # linguagens, para não disparar em texto de outro idioma. As
    # versões por AST rodam no código colado e no repositório inteiro.
    (re.compile(r"\b(setTimeout|setInterval)\s*\(\s*['\"]"),
     "Timer executando texto como código", "seguranca", "alta", "possivel",
     "setTimeout/setInterval com texto funciona como eval.",
     "Texto externo pode virar execução de código.",
     "Passe uma função em vez de texto.",
     (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")),
    (re.compile(r"insertAdjacentHTML\s*\("),
     "HTML injetado sem sanitização", "seguranca", "alta", "possivel",
     "O valor é interpretado como HTML.",
     "Dados externos podem causar XSS.",
     "Use textContent ou sanitize o HTML.",
     (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")),
    (re.compile(r"(localStorage|sessionStorage)\.setItem\s*\(\s*['\"]"
                r"[^'\"]*(token|secret|senha|password|auth|credential)"),
     "Segredo guardado no navegador", "seguranca", "media", "possivel",
     "localStorage/sessionStorage é legível por qualquer script da página.",
     "Um XSS consegue roubar o valor guardado.",
     "Prefira cookie httpOnly definido pelo servidor para sessão e token.",
     (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")),
    (re.compile(r"@ts-(ignore|nocheck)\b"),
     "Erro do TypeScript suprimido", "manutencao", "media", "possivel",
     "@ts-ignore/@ts-nocheck esconde o erro em vez de corrigir o tipo.",
     "O problema continua e some do radar do compilador.",
     "Corrija o tipo; se for inevitável, use @ts-expect-error com o motivo.",
     (".ts", ".tsx")),
    (re.compile(r"[:<,]\s*any\b|\bas\s+any\b"),
     "Tipo any explícito", "boas_praticas", "media", "possivel",
     "any desliga a checagem de tipos naquele ponto.",
     "Erros de formato passam pelo compilador e aparecem em produção.",
     "Use um tipo concreto ou unknown com validação.",
     (".ts", ".tsx")),
    (re.compile(r"\bas\s+unknown\s+as\b"),
     "Conversão dupla de tipo", "boas_praticas", "media", "possivel",
     "Converter em duas etapas força um tipo que o compilador recusou.",
     "O formato real pode ser outro e o erro só aparece em produção.",
     "Valide o formato em tempo de execução antes de assumir o tipo.",
     (".ts", ".tsx")),
    (re.compile(r"target\s*=\s*['\"]_blank['\"]"
                r"(?![^>]*rel\s*=\s*['\"][^'\"]*(noopener|noreferrer))"),
     "Link _blank sem rel seguro", "seguranca", "media", "possivel",
     "A página aberta recebe acesso ao window.opener.",
     "Ela pode redirecionar a aba original para uma página falsa.",
     "Adicione rel=\"noopener noreferrer\".",
     (".js", ".jsx", ".ts", ".tsx", ".html")),
    (re.compile(r"\b(TODO|FIXME|XXX)\b"),
     "Pendência marcada no código", "manutencao", "baixa", "estilo",
     "A linha marca trabalho inacabado.",
     "Sem dono nem prazo, a pendência tende a ficar para sempre.",
     "Resolva agora ou abra uma issue e referencie aqui."),
]

CODE_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rb",
                   ".php", ".c", ".cpp", ".cs", ".rs", ".vue", ".html", ".css"}
SKIP_LINE_RULES = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml",
                   "poetry.lock", ".min.js", ".min.css", ".map")


def _is_test(path: str) -> bool:
    lowered = path.lower()
    return ("test" in lowered or "spec" in lowered
            or "__tests__" in lowered)


def analyze_files(files: list[FileDiff]) -> list[DiffFinding]:
    findings: list[DiffFinding] = []
    for file in files:
        name = file.path.rsplit("/", 1)[-1]
        if name == ".env" or (name.startswith(".env.")
                             and not name.endswith(
                                 (".example", ".sample", ".template"))):
            if file.status != "deleted":
                findings.append(_finding(
                    file, file.added[0] if file.added else None,
                    "Arquivo de ambiente no repositório", "seguranca",
                    "critica", "confirmado",
                    "Arquivos .env guardam segredos e não devem ser versionados.",
                    "Todos os segredos dele ficam expostos no histórico.",
                    "Remova do Git, revogue os segredos e versione só o .env.example."))
            continue
        if name.startswith(".env.") and name.endswith(
                (".example", ".sample", ".template")):
            continue  # modelo sem segredo: não é achado nem vai p/ regras
        if file.binary and file.status != "deleted":
            findings.append(_finding(
                file, None, "Arquivo binário alterado", "manutencao", "baixa",
                "estilo", "Binários não dá para revisar linha a linha.",
                "Mudanças nele passam sem revisão de conteúdo.",
                "Confirme a origem do arquivo; se for gerado, considere não versionar."))
        if len(file.added) > LARGE_FILE_LINES:
            findings.append(_finding(
                file, None, f"Arquivo muito grande no diff ({len(file.added)} linhas)",
                "manutencao", "media", "estilo",
                "Diffs gigantes são difíceis de revisar com atenção.",
                "Problemas passam despercebidos no meio do volume.",
                "Divida em mudanças menores ou confirme que é código gerado."))
        if file.path.endswith(SKIP_LINE_RULES):
            continue
        for line in file.added:
            for pattern, title, category, severity, certainty, why, risk, fix, \
                    *scoped in LINE_RULES:
                if scoped and not file.path.lower().endswith(scoped[0]):
                    continue
                if pattern.search(line.content):
                    findings.append(_finding(file, line, title, category,
                                             severity, certainty, why, risk, fix))
            if len(line.content) > MAX_LINE_CHARS and "http" not in line.content:
                findings.append(_finding(
                    file, line, "Linha muito longa", "manutencao", "baixa",
                    "estilo", f"A linha passa de {MAX_LINE_CHARS} caracteres.",
                    "Prejudica a leitura e a revisão lado a lado.",
                    "Quebre a linha ou extraia parte para uma variável."))
    code_changed = [f for f in files
                    if f.status != "deleted" and not _is_test(f.path)
                    and any(f.path.endswith(ext) for ext in CODE_EXTENSIONS)]
    tests_changed = [f for f in files if _is_test(f.path)]
    if code_changed and not tests_changed:
        first = code_changed[0]
        findings.append(_finding(
            first, None, "Código alterado sem teste correspondente", "testes",
            "baixa", "possivel",
            "Nenhum arquivo de teste foi alterado junto com o código.",
            "Regressões nessa mudança não serão pegas automaticamente.",
            "Adicione ou ajuste um teste que cubra o comportamento novo."))
    return findings


def sanitize_ai_findings(raw: list[dict], files: list[FileDiff]) -> list[DiffFinding]:
    """Não confia cegamente na IA: só aceita achado em linha adicionada."""
    added = {(f.path, line.number): line for f in files for line in f.added}
    clean: list[DiffFinding] = []
    for item in raw:
        file = str(item.get("file", ""))
        line_number = item.get("line")
        if (file, line_number) not in added:
            continue
        severity = item.get("severity") if item.get("severity") in SEVERITIES else "media"
        certainty = item.get("certainty")
        if certainty not in {"possivel", "estilo"}:
            certainty = "possivel"  # IA nunca confirma sozinha
        line = added[(file, line_number)]
        clean.append(DiffFinding(
            title=str(item.get("title", "Achado da IA"))[:160],
            category=str(item.get("category", "geral"))[:40],
            severity=severity, certainty=certainty, file=file,
            line=line_number,
            explanation=str(item.get("explanation", "")),
            consequence=str(item.get("consequence", "")),
            suggestion=str(item.get("suggestion", "")),
            example=str(item.get("example", "")),
            source="ia", snippet=redact(line.content.strip())[:200]))
    return clean


def _dedupe(findings: list[DiffFinding]) -> list[DiffFinding]:
    seen: set[tuple] = set()
    unique: list[DiffFinding] = []
    for finding in findings:
        key = (finding.file, finding.line,
               re.sub(r"\W+", "", finding.title.lower()))
        if key not in seen:
            seen.add(key)
            unique.append(finding)
    return unique


EXTRA_RULES = [
    ("Arquivo de ambiente no repositório", "seguranca", "critica"),
    ("Arquivo binário alterado", "manutencao", "baixa"),
    ("Arquivo muito grande no diff", "manutencao", "media"),
    ("Linha muito longa", "manutencao", "baixa"),
    ("Código alterado sem teste correspondente", "testes", "baixa"),
    # Regras por AST de JS/TS (código colado e repositório inteiro),
    # configuráveis pelo mesmo catálogo.
    ("Uso de var", "boas_praticas", "baixa"),
    ("Comparação com ==", "bug", "media"),
    ("Comparação com !=", "bug", "media"),
    ("catch vazio", "boas_praticas", "media"),
    ("Atribuição dentro da condição", "bug", "media"),
    ("Atribuição em __proto__", "seguranca", "alta"),
    ("parseInt sem base", "bug", "baixa"),
    ("Promise sem tratamento de erro", "bug", "media"),
    ("forEach com função assíncrona", "bug", "media"),
    ("await dentro de laço", "desempenho", "media"),
    ("Asserção de não nulo", "bug", "media"),
    ("Conversão para any", "boas_praticas", "media"),
]


def rule_id(title: str) -> str:
    """Identificador estável da regra, derivado do título do achado."""
    normalized = unicodedata.normalize(
        "NFKD", re.sub(r"\(\d+ linhas\)", "", title.lower()))
    normalized = normalized.encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")


def rule_catalog() -> list[dict]:
    """Regras configuráveis por projeto, para a tela e para a API."""
    catalog = [{"id": rule_id(title), "title": title, "category": category,
                "severity": severity}
               for _pattern, title, category, severity, *_rest in LINE_RULES]
    catalog += [{"id": rule_id(title), "title": title, "category": category,
                 "severity": severity}
                for title, category, severity in EXTRA_RULES]
    return catalog


def filter_findings(findings: list[DiffFinding],
                    settings: dict | None) -> tuple[list[DiffFinding], int]:
    """Aplica severidade mínima e regras/categorias desligadas do projeto.

    Devolve os achados mantidos e quantos foram suprimidos — suprimir é
    escolha de configuração, nunca some em silêncio do relatório.
    """
    if not settings:
        return findings, 0
    min_severity = settings.get("min_severity", "baixa")
    if min_severity not in SEVERITIES:
        min_severity = "baixa"
    ceiling = SEVERITIES.index(min_severity)
    disabled_categories = set(settings.get("disabled_categories") or [])
    disabled_rules = set(settings.get("disabled_rules") or [])
    kept = [finding for finding in findings
            if SEVERITIES.index(finding.severity) <= ceiling
            and finding.category not in disabled_categories
            and rule_id(finding.title) not in disabled_rules]
    return kept, len(findings) - len(kept)


def build_report(files: list[FileDiff], findings: list[DiffFinding],
                 ai_status: str = "nao_configurada",
                 ai_summary: str | None = None,
                 project: str = "padrao", min_severity: str = "baixa",
                 suppressed_findings: int = 0) -> dict:
    findings = sorted(_dedupe(findings),
                        key=lambda f: (SEVERITIES.index(f.severity),
                                       f.file, f.line or 0))
    counts = {severity: sum(1 for f in findings if f.severity == severity)
              for severity in SEVERITIES}
    blockers = counts["critica"] + counts["alta"]
    verdict = ("request_changes" if blockers
               else "comment" if findings else "approve")
    score = max(0, 100 - sum(PENALTIES[f.severity] for f in findings
                             if f.source == "estatica"))
    report = {
        "verdict": verdict,
        "score": score,
        "blockers": blockers,
        "counts": counts,
        "ai_status": ai_status,
        "ai_summary": ai_summary,
        "files": [f.summary() for f in files],
        "findings": [f.to_dict() for f in findings],
        "project": project,
        "min_severity": min_severity,
        "suppressed_findings": suppressed_findings,
        "history_id": None,
    }
    report["markdown"] = to_markdown(report)
    return report


def analyze_diff(diff_text: str) -> dict:
    files = parse_unified_diff(diff_text)
    if not files:
        raise ValueError("Nenhum arquivo encontrado no diff.")
    return build_report(files, analyze_files(files))


VERDICT_LABEL = {
    "approve": "Aprovado",
    "comment": "Aprovado com comentários",
    "request_changes": "Mudanças solicitadas",
}
SEVERITY_LABEL = {"critica": "Crítica", "alta": "Alta",
                  "media": "Média", "baixa": "Baixa"}


def to_markdown(report: dict) -> str:
    counts = report["counts"]
    lines = [
        "# Revisão de código",
        "",
        (f"**Veredito:** {VERDICT_LABEL[report['verdict']]} · "
         f"**Nota:** {report['score']}/100 · "
         f"**Bloqueios:** {report['blockers']}"),
        "",
        (f"Achados: {counts['critica']} críticos, {counts['alta']} altos, "
         f"{counts['media']} médios, {counts['baixa']} baixos "
         f"em {len(report['files'])} arquivo(s)."),
    ]
    if report.get("suppressed_findings"):
        lines += ["", (f"_{report['suppressed_findings']} achado(s) "
                       "suprimido(s) pela configuração do projeto "
                       f"(severidade mínima: {report.get('min_severity')})._")]
    if report.get("ai_summary"):
        lines += ["", "## Resumo da IA", "", report["ai_summary"]]
    if not report["findings"]:
        lines += ["", "Nenhum problema encontrado nas linhas adicionadas."]
    for finding in report["findings"]:
        location = finding["file"]
        if finding["line"]:
            location += f":{finding['line']}"
        lines += [
            "",
            f"## [{SEVERITY_LABEL[finding['severity']]}] {finding['title']}",
            "",
            (f"`{location}` · {finding['category']} · "
             f"{finding['certainty']} · fonte: {finding['source']}"),
            "",
            finding["explanation"],
            "",
            f"**Consequência:** {finding['consequence']}",
            "",
            f"**Sugestão:** {finding['suggestion']}",
        ]
        if finding["snippet"]:
            lines += ["", "```", finding["snippet"], "```"]
        if finding["example"]:
            lines += ["", "Exemplo:", "", "```", finding["example"], "```"]
    lines += ["", "---", "Gerado pelo Code Review AI."]
    return "\n".join(lines) + "\n"
