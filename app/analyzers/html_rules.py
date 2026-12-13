from html.parser import HTMLParser

from app.analyzers.common import finding


class Page(HTMLParser):
    """Guarda cada tag com atributos e linha."""

    def __init__(self, code: str):
        super().__init__()
        self.tags: list[tuple[str, dict, int]] = []
        self.feed(code)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, {k: v or "" for k, v in attrs}, self.getpos()[0]))


def analyze(code: str):
    page, found, ids, level = Page(code), [], set(), 0

    def add(line, title, category, severity, certainty, why, risk, fix, example=""):
        found.append(finding("html", line, title, category, severity, certainty,
                             why, risk, fix, example))

    for tag, attrs, line in page.tags:
        if tag == "img" and "alt" not in attrs:
            add(line, "Imagem sem alt", "acessibilidade", "media", "confirmado",
                "Falta o atributo alt.", "Leitores de tela não a descrevem.",
                "Descreva a imagem ou use alt vazio se for decorativa.",
                '<img src="foto.jpg" alt="Equipe reunida">')
        if tag == "html" and not attrs.get("lang"):
            add(line, "Página sem idioma", "acessibilidade", "media", "confirmado",
                "A tag html não tem lang.", "A pronúncia pode sair errada.",
                "Informe o idioma.", '<html lang="pt-BR">')
        if "id" in attrs:
            if attrs["id"] in ids:
                add(line, f"ID repetido: {attrs['id']}", "estrutura", "alta",
                    "confirmado", "IDs devem ser únicos.",
                    "CSS e JavaScript podem agir no elemento errado.",
                    "Renomeie ou use class.")
            ids.add(attrs["id"])
        if len(tag) == 2 and tag[0] == "h" and tag[1].isdigit():
            if level and int(tag[1]) > level + 1:
                add(line, f"Salto de título para {tag}", "semantica", "baixa",
                    "estilo", "Um nível de título foi pulado.",
                    "A navegação fica confusa.", "Siga a ordem h1, h2, h3.")
            level = int(tag[1])
    names = {t[0] for t in page.tags}
    if "html" in names:
        if not any(t == "meta" and a.get("name") == "viewport" for t, a, _ in page.tags):
            add(None, "Falta a meta viewport", "responsividade", "media", "confirmado",
                "A página não define a largura para celulares.",
                "O layout aparece reduzido no celular.", "Adicione no head.",
                '<meta name="viewport" content="width=device-width, initial-scale=1">')
        if "title" not in names:
            add(None, "Página sem title", "estrutura", "media", "confirmado",
                "Falta o título do documento.", "A aba fica sem nome útil.",
                "Adicione no head.", "<title>Minha página</title>")
    return found
