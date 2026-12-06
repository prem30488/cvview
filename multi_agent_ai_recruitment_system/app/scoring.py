import re

SKILL_TERMS = [
    "python", "java", "javascript", "typescript", "c++", "sql", "postgresql",
    "mysql", "mongodb", "fastapi", "flask", "django", "spring boot", "react",
    "node.js", "rest api", "graphql", "docker", "kubernetes", "aws", "azure",
    "gcp", "git", "linux", "machine learning", "deep learning", "nlp",
    "computer vision", "langchain", "langgraph", "rag", "pytorch", "tensorflow",
    "scikit-learn", "pandas", "numpy", "html", "css", "redis", "microservices",
    "hibernate", "jpa", "jenkins", "ci/cd", "agile"
]

def extract_skills(text: str) -> list[str]:
    lower = text.lower()
    found = []
    for skill in SKILL_TERMS:
        pattern = r"(?<![a-z0-9])" + re.escape(skill.lower()) + r"(?![a-z0-9])"
        if re.search(pattern, lower):
            found.append(skill)
    return sorted(set(found))

def extract_experience(text: str):
    patterns = [
        r"(\d+(?:\.\d+)?)\s*\+?\s*years?\s+(?:of\s+)?experience",
        r"experience\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*years?"
    ]
    for pattern in patterns:
        m = re.search(pattern, text, re.I)
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                pass
    return None

def extract_required_experience(text: str):
    range_match = re.search(
        r"\b(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*\d+(?:\.\d+)?\s*(?:years?|yrs?)\b",
        text,
        re.I,
    )
    if range_match:
        return float(range_match.group(1))

    patterns = [
        r"\b(?:at least|minimum(?: of)?|more than|over)\s+(\d+(?:\.\d+)?)\s*(?:\+|plus)?\s*(?:years?|yrs?)\b",
        r"\b(\d+(?:\.\d+)?)\s*(?:\+|plus)?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:(?:relevant|professional|hands-on)\s+)?experience\b",
        r"\bexperience\s*(?:of|:|-)?\s*(\d+(?:\.\d+)?)\s*(?:\+|plus)?\s*(?:years?|yrs?)\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            return float(match.group(1))
    return None

def candidate_name(text: str):
    for line in [x.strip() for x in text.splitlines() if x.strip()][:8]:
        if len(line) <= 60 and not any(ch.isdigit() for ch in line) and "@" not in line:
            words = line.split()
            if 1 < len(words) <= 4 and all(w.replace("-", "").isalpha() for w in words):
                return line
    return None

def score_candidate(resume_skills: list[str], job_text: str):
    required = extract_skills(job_text)
    matched = sorted(set(resume_skills) & set(required))
    missing = sorted(set(required) - set(resume_skills))
    score = round((len(matched) / len(required)) * 100, 1) if required else 0.0
    return score, matched, missing, required
