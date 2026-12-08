"""Gera o README do perfil a partir dos dados públicos do GitHub.

Nada aqui é escrito à mão: nome, bio, links, projetos, tecnologias e commits
vêm da API do GitHub. Para mudar a apresentação, edite a bio do perfil; para
um projeto aparecer, basta ele ser público e ter commit nos últimos 12 meses.

Uso: GITHUB_TOKEN=... python scripts/gerar_readme.py [usuario]
Só usa a biblioteca padrão do Python.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

USUARIO = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("GITHUB_REPOSITORY_OWNER", "guidesiderio")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
API = "https://api.github.com"
FUSO = timezone(timedelta(hours=-3))  # Teresina, sem horário de verão
RAIZ = Path(__file__).resolve().parent.parent

MAX_PROJETOS = 6
JANELA_PROJETOS = timedelta(days=365)
MAX_COMMITS = 5
MAX_LINGUAGENS = 8

# Tipos que o GitHub conta como linguagem mas que aqui viram ferramenta ou somem.
NAO_SAO_LINGUAGENS = {"Jupyter Notebook", "Dockerfile", "Makefile", "Procfile", "Batchfile"}

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]

# Pacote (requirements, pyproject ou package.json) -> nome exibido.
# Pacote fora da lista é ignorado, para a seção não virar uma lista de dependências.
PACOTES = {
    # Python: dados
    "pandas": "Pandas", "numpy": "NumPy", "polars": "Polars", "duckdb": "DuckDB",
    "pyspark": "Spark", "pyarrow": "Apache Arrow", "dbt-core": "dbt",
    "apache-airflow": "Airflow", "prefect": "Prefect", "dagster": "Dagster",
    "sqlalchemy": "SQLAlchemy", "psycopg2": "PostgreSQL", "psycopg2-binary": "PostgreSQL",
    "psycopg": "PostgreSQL", "asyncpg": "PostgreSQL", "pymysql": "MySQL",
    "mysql-connector-python": "MySQL", "pymongo": "MongoDB", "redis": "Redis",
    "matplotlib": "Matplotlib", "seaborn": "Seaborn", "plotly": "Plotly",
    "streamlit": "Streamlit", "dash": "Dash", "jupyter": "Jupyter", "notebook": "Jupyter",
    "jupyterlab": "Jupyter", "openpyxl": "Excel (openpyxl)",
    # Python: IA e visão
    "scikit-learn": "scikit-learn", "tensorflow": "TensorFlow", "torch": "PyTorch",
    "keras": "Keras", "opencv-python": "OpenCV", "opencv-contrib-python": "OpenCV",
    "opencv-python-headless": "OpenCV", "ultralytics": "YOLO", "transformers": "Hugging Face",
    "langchain": "LangChain", "langchain-core": "LangChain", "langchain-openai": "LangChain",
    "langgraph": "LangGraph", "openai": "OpenAI API", "anthropic": "Claude API",
    "google-genai": "Gemini API", "google-generativeai": "Gemini API",
    # Python: web, coleta e testes
    "flask": "Flask", "fastapi": "FastAPI", "django": "Django", "requests": "Requests",
    "httpx": "HTTPX", "beautifulsoup4": "BeautifulSoup", "selenium": "Selenium",
    "playwright": "Playwright", "scrapy": "Scrapy", "pytest": "pytest", "pydantic": "Pydantic",
    "boto3": "AWS", "google-cloud-storage": "Google Cloud", "google-cloud-bigquery": "BigQuery",
    # JavaScript
    "react": "React", "next": "Next.js", "vue": "Vue", "svelte": "Svelte",
    "express": "Express", "tailwindcss": "Tailwind CSS", "typescript": "TypeScript",
    "vite": "Vite", "@supabase/supabase-js": "Supabase", "@neondatabase/serverless": "Neon",
    "prisma": "Prisma", "@prisma/client": "Prisma", "drizzle-orm": "Drizzle",
    "chart.js": "Chart.js", "d3": "D3.js", "puppeteer": "Puppeteer",
    "@playwright/test": "Playwright", "ai": "AI SDK", "jspdf": "jsPDF",
    "@vercel/sandbox": "Vercel Sandbox", "neon": "Neon",
}


def chamar(caminho: str, aceitar: str = "application/vnd.github+json"):
    url = caminho if caminho.startswith("http") else f"{API}{caminho}"
    pedido = urllib.request.Request(url, headers={
        "Accept": aceitar,
        "User-Agent": "readme-automatico",
        "X-GitHub-Api-Version": "2022-11-28",
        **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
    })
    for tentativa in range(3):
        try:
            with urllib.request.urlopen(pedido, timeout=30) as resposta:
                corpo = resposta.read()
            break
        except urllib.error.HTTPError as erro:
            if erro.code in (404, 409):  # repositório vazio ou arquivo ausente
                return None
            if erro.code < 500 or tentativa == 2:
                raise
        except (TimeoutError, urllib.error.URLError):
            if tentativa == 2:
                raise
        time.sleep(5 * (tentativa + 1))
    if aceitar.endswith("raw"):
        return corpo.decode("utf-8", errors="replace")
    return json.loads(corpo)


def data_local(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(FUSO)


def mes_ano(iso: str) -> str:
    d = data_local(iso)
    return f"{MESES[d.month - 1]}/{d.year}"


def limpar_markdown(texto: str) -> str:
    texto = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", texto)          # imagens
    texto = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", texto)       # links
    texto = re.sub(r"[*_`]", "", texto)
    texto = re.sub(r"<[^>]+>", "", texto)
    return re.sub(r"\s+", " ", texto).strip()


def resumo_do_readme(repo: dict) -> str:
    """Primeira frase do primeiro parágrafo de texto do README do repositório."""
    readme = chamar(f"/repos/{repo['full_name']}/readme", "application/vnd.github.raw")
    if not readme:
        return ""
    for paragrafo in re.split(r"\n\s*\n", readme):
        p = paragrafo.strip()
        if not p or p[0] in "#|<!>-`[" or p.startswith("```"):
            continue
        texto = limpar_markdown(p)
        if len(texto) < 20:
            continue
        frase = re.split(r"(?<=[.!?])\s", texto, maxsplit=1)[0]
        return frase if len(frase) <= 200 else frase[:197].rstrip() + "..."
    return ""


def nomes_python(texto: str, nome_arquivo: str) -> list[str]:
    nomes = []
    if nome_arquivo == "pyproject.toml":
        try:
            dados = tomllib.loads(texto)
        except tomllib.TOMLDecodeError:
            return []
        linhas = list(dados.get("project", {}).get("dependencies", []))
        for grupo in dados.get("project", {}).get("optional-dependencies", {}).values():
            linhas += grupo
        for grupo in dados.get("dependency-groups", {}).values():
            linhas += [x for x in grupo if isinstance(x, str)]
        linhas += list(dados.get("tool", {}).get("poetry", {}).get("dependencies", {}))
    else:
        linhas = texto.splitlines()
    for linha in linhas:
        linha = linha.split("#")[0].strip()
        if not linha or linha.startswith("-"):
            continue
        nome = re.split(r"[\s\[<>=!~;@,]", linha, maxsplit=1)[0]
        nomes.append(nome.lower().replace("_", "-"))
    return nomes


def tecnologias_do_repo(repo: dict) -> set[str]:
    nome = repo["full_name"]
    arvore = chamar(f"/repos/{nome}/git/trees/{repo['default_branch']}?recursive=1")
    if not arvore:
        return set()
    caminhos = [item["path"] for item in arvore.get("tree", []) if item["type"] == "blob"]
    encontradas: set[str] = set()
    for caminho in caminhos:
        base = caminho.rsplit("/", 1)[-1].lower()
        partes = caminho.lower().split("/")
        if "node_modules" in partes or ".venv" in partes:
            continue
        if base.endswith(".sql"):
            encontradas.add("SQL")
        if base == "dockerfile" or re.fullmatch(r"(docker-)?compose(\.[\w-]+)?\.ya?ml", base):
            encontradas.add("Docker")
        if caminho.startswith(".github/workflows/"):
            encontradas.add("GitHub Actions")
        if base == "vercel.json":
            encontradas.add("Vercel")
        if "dags" in partes[:-1] and base.endswith(".py"):
            encontradas.add("Airflow")
        if base in ("neon.ts", "neon.json"):
            encontradas.add("Neon")
        if base.endswith(".ipynb"):
            encontradas.add("Jupyter")
        if base.endswith(".qvs"):
            encontradas.add("Qlik Sense")
        if base.endswith(".tex"):
            encontradas.add("LaTeX")
        if base in ("requirements.txt", "pyproject.toml") or re.fullmatch(r"requirements[\w.-]*\.txt", base):
            texto = chamar(f"/repos/{nome}/contents/{urllib.parse.quote(caminho)}", "application/vnd.github.raw")
            for pacote in nomes_python(texto or "", "pyproject.toml" if base == "pyproject.toml" else "txt"):
                if pacote in PACOTES:
                    encontradas.add(PACOTES[pacote])
        if base == "package.json":
            texto = chamar(f"/repos/{nome}/contents/{urllib.parse.quote(caminho)}", "application/vnd.github.raw")
            try:
                pacote_json = json.loads(texto or "{}")
            except json.JSONDecodeError:
                continue
            for chave in ("dependencies", "devDependencies"):
                for pacote in pacote_json.get(chave, {}):
                    if pacote in PACOTES:
                        encontradas.add(PACOTES[pacote])
    return encontradas


def ultimos_commits(repos: list[dict]) -> list[dict]:
    """Commits mais recentes dos repositórios listados, sem merges e sem robôs."""
    commits = []
    for r in repos:
        for item in chamar(f"/repos/{r['full_name']}/commits?per_page=10") or []:
            autor = (item.get("author") or {}).get("login", "")
            if autor.endswith("[bot]") or len(item.get("parents", [])) > 1:
                continue
            mensagem = item["commit"]["message"].splitlines()[0]
            commits.append({
                "quando": item["commit"]["committer"]["date"],
                "repo": r["name"],
                "url_repo": r["html_url"],
                "mensagem": mensagem if len(mensagem) <= 90 else mensagem[:87].rstrip() + "...",
                "url": item["html_url"],
            })
    commits.sort(key=lambda c: c["quando"], reverse=True)
    for c in commits:
        c["data"] = data_local(c["quando"]).strftime("%d/%m/%Y")
    return commits[:MAX_COMMITS]


def montar_readme() -> str:
    perfil = chamar(f"/users/{USUARIO}")
    repos = chamar(f"/users/{USUARIO}/repos?per_page=100&type=owner&sort=pushed")
    proprios = [
        r for r in repos
        if not r["fork"] and r["name"].lower() != USUARIO.lower()
        and not r["name"].lower().endswith(".github.io")
    ]
    agora = datetime.now(timezone.utc)

    # Projetos: ativos, com commit nos últimos 12 meses, do mais recente ao mais antigo.
    ativos = [
        r for r in proprios
        if not r["archived"] and agora - data_local(r["pushed_at"]) <= JANELA_PROJETOS
    ]
    ativos.sort(key=lambda r: r["pushed_at"], reverse=True)
    projetos = []
    for r in ativos[:MAX_PROJETOS]:
        descricao = (r["description"] or "").strip() or resumo_do_readme(r)
        projetos.append({
            "nome": r["name"], "url": r["html_url"], "descricao": descricao,
            "linguagem": r["language"] or "", "atualizado": mes_ano(r["pushed_at"]),
        })

    # Tecnologias: de todos os repositórios públicos próprios, inclusive arquivados.
    # Linguagens ordenadas pelo número de repositórios em que aparecem.
    repos_por_linguagem: Counter[str] = Counter()
    bytes_por_linguagem: Counter[str] = Counter()
    contagem: Counter[str] = Counter()
    for r in proprios:
        for linguagem, quantidade in (chamar(f"/repos/{r['full_name']}/languages") or {}).items():
            if linguagem in NAO_SAO_LINGUAGENS:
                continue
            repos_por_linguagem[linguagem] += 1
            bytes_por_linguagem[linguagem] += quantidade
        contagem.update(tecnologias_do_repo(r))
    if "SQL" in contagem:
        repos_por_linguagem["SQL"] = max(repos_por_linguagem["SQL"], contagem.pop("SQL"))
    linguagens = sorted(repos_por_linguagem, key=lambda n: (-repos_por_linguagem[n], -bytes_por_linguagem[n]))
    linguagens = linguagens[:MAX_LINGUAGENS]
    ferramentas = [nome for nome, _ in sorted(contagem.items(), key=lambda kv: (-kv[1], kv[0].lower()))
                   if nome not in linguagens]

    commits = ultimos_commits(ativos)

    # Montagem
    nome = perfil.get("name") or USUARIO
    linhas = ['<div align="center">', "", f"# {nome}", ""]
    if perfil.get("bio"):
        linhas += [perfil["bio"].strip(), ""]
    detalhes = [x for x in (perfil.get("location"), perfil.get("company")) if x]
    if detalhes:
        linhas += [" · ".join(detalhes), ""]
    links = []
    blog = (perfil.get("blog") or "").strip()
    if blog:
        if not blog.startswith("http"):
            blog = "https://" + blog
        rotulo = "LinkedIn" if "linkedin.com" in blog else "Site"
        links.append(f"[{rotulo}]({blog})")
    for conta in chamar(f"/users/{USUARIO}/social_accounts") or []:
        if conta["url"].rstrip("/") != blog.rstrip("/"):
            links.append(f"[{conta['provider'].capitalize()}]({conta['url']})")
    if perfil.get("email"):
        links.append(f"[E-mail](mailto:{perfil['email']})")
    if links:
        linhas += [" · ".join(links), ""]
    linhas += ["</div>", ""]

    if projetos:
        linhas += ["## Projetos recentes", "", "| Projeto | Descrição | Linguagem | Último commit |", "|---|---|---|---|"]
        for p in projetos:
            descricao = p["descricao"].replace("|", "\\|")
            linhas.append(f"| [{p['nome']}]({p['url']}) | {descricao} | {p['linguagem']} | {p['atualizado']} |")
        linhas.append("")

    if linguagens or ferramentas:
        linhas += ["## Tecnologias nos meus repositórios", ""]
        if linguagens:
            linhas += [f"**Linguagens:** {' · '.join(linguagens)}", ""]
        if ferramentas:
            linhas += [f"**Bibliotecas e ferramentas:** {' · '.join(ferramentas)}", ""]

    if commits:
        linhas += ["## Últimos commits públicos", ""]
        for c in commits:
            linhas.append(f"- {c['data']} · [{c['repo']}]({c['url_repo']}) · [{c['mensagem']}]({c['url']})")
        linhas.append("")

    linhas += [
        "## Atividade", "",
        '<div align="center">', "",
        '<img height="165" src="profile/stats.svg" />',
        '<img height="165" src="profile/top-langs.svg" />', "",
        "<picture>",
        '  <source media="(prefers-color-scheme: dark)" srcset="profile/github-contribution-grid-snake-dark.svg" />',
        '  <source media="(prefers-color-scheme: light)" srcset="profile/github-contribution-grid-snake.svg" />',
        '  <img alt="Cobrinha comendo o gráfico de contribuições" src="profile/github-contribution-grid-snake.svg" />',
        "</picture>", "",
        "</div>", "",
        "<sub>Este README se atualiza sozinho uma vez por dia, a partir do meu perfil e dos meus repositórios públicos.</sub>",
        "",
    ]
    return "\n".join(linhas)


if __name__ == "__main__":
    conteudo = montar_readme()
    destino = RAIZ / "README.md"
    anterior = destino.read_text(encoding="utf-8") if destino.exists() else ""
    if conteudo != anterior:
        destino.write_text(conteudo, encoding="utf-8", newline="\n")
        print("README.md atualizado")
    else:
        print("README.md sem mudanças")
