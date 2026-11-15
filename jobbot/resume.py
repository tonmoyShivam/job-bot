import re
from pathlib import Path

# Skills commonly seen in tech job posts. Matching on a fixed list keeps the
# score explainable ("matched: python, sql, react").
SKILLS = [
    # languages
    "python", "java", "c", "c++", "c#", "javascript", "typescript", "go", "rust", "kotlin", "swift",
    "scala", "r", "matlab", "php", "ruby", "dart", "solidity", "bash",
    # web
    "html", "css", "sass", "tailwind", "react", "next.js", "angular", "vue.js", "svelte", "redux",
    "node.js", "express", "django", "flask", "fastapi", "spring boot", ".net", "laravel", "rails",
    "rest", "graphql", "grpc", "microservices",
    # data stores
    "sql", "mysql", "postgresql", "mongodb", "redis", "sqlite", "oracle", "cassandra", "dynamodb",
    "firebase", "elasticsearch",
    # cloud / devops
    "aws", "azure", "google cloud", "docker", "kubernetes", "terraform", "ansible", "jenkins",
    "ci/cd", "github actions", "linux", "git", "kafka", "rabbitmq",
    # ML / data
    "machine learning", "deep learning", "nlp", "computer vision", "tensorflow", "pytorch", "keras",
    "scikit-learn", "pandas", "numpy", "matplotlib", "opencv", "hugging face", "transformers", "llm",
    "langchain", "generative ai", "rag", "data analysis", "data science", "data engineering", "spark",
    "hadoop", "airflow", "etl", "power bi", "tableau", "excel", "statistics",
    # other
    "blockchain", "ethereum", "web3", "smart contracts", "android", "ios", "flutter", "react native",
    "selenium", "playwright", "cypress", "jest", "pytest", "junit", "figma", "ui/ux", "agile", "jira",
    "data structures", "algorithms", "oop", "operating systems", "dbms", "computer networks",
    "system design",
]

# Other spellings -> canonical skill
ALIASES = {
    "reactjs": "react", "react.js": "react", "nodejs": "node.js", "golang": "go",
    "postgres": "postgresql", "sklearn": "scikit-learn", "nextjs": "next.js", "vue": "vue.js",
    "gcp": "google cloud", "dsa": "data structures", "spring": "spring boot", "k8s": "kubernetes",
    "js": "javascript", "ts": "typescript", "ml": "machine learning", "ai/ml": "machine learning",
}

# Skills that are also ordinary words / letters: only count them in a list-like context
_STRICT = {"c", "r", "go", "rest", "express", "excel", "oracle", "spring", "js", "ts", "ml", "rag"}


def _pattern(term):
    core = re.escape(term)
    if term in _STRICT:
        # e.g. "C, C++", "Languages: C / Python", "Go (Golang)"
        return r"(?:(?<=[\s,:/|(])|^)" + core + r"(?=\s*[,/|)]|\s+(?:programming|language|developer|and|or)\b)"
    return r"(?<![a-z0-9+#])" + core + r"(?![a-z0-9+#])"


_ALL_TERMS = sorted(set(SKILLS) | set(ALIASES), key=len, reverse=True)
_COMPILED = [(t, re.compile(_pattern(t))) for t in _ALL_TERMS]


def read_resume(path):
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"Resume not found: {path}\nSet resume_path in config.yaml.")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)
    if suffix == ".docx":
        import docx
        d = docx.Document(str(path))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                parts.extend(c.text for c in row.cells)
        return "\n".join(parts)
    return path.read_text(encoding="utf-8", errors="ignore")


def extract_skills(text):
    low = re.sub(r"\s+", " ", (text or "").lower())
    found = set()
    for term, rx in _COMPILED:
        if rx.search(low):
            found.add(ALIASES.get(term, term))
    return found
