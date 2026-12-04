from pathlib import Path
from pypdf import PdfReader
from docx import Document
import io
import re
from .scoring import candidate_name, extract_experience, extract_skills

_EDUCATION_DATE_RANGE = re.compile(
    r"(?P<from>(?:19|20)\d{2})\s*(?:-|–|—|\uFFFD|to|until)\s*"
    r"(?P<to>(?:19|20)\d{2}|present|current|now)",
    re.I,
)
_EDUCATION_DEGREE = re.compile(
    r"\b(?:ph\.?d\.?|doctorate|master(?:'s)?|bachelor(?:'s)?|"
    r"b\.?\s?tech\.?|m\.?\s?tech\.?|b\.?\s?e\.?|m\.?\s?e\.?|"
    r"b\.?\s?sc\.?|m\.?\s?sc\.?|b\.?\s?a\.?|m\.?\s?a\.?|"
    r"bca|mca|bba|mba|bcom|mcom|associate(?:'s)?|diploma|"
    r"pre[- ]?university(?:\s+course)?|high school|matriculation|"
    r"h\.?s\.?c\.?|s\.?s\.?c\.?)\b",
    re.I,
)
def _has_education_degree(line: str) -> bool:
    if _EDUCATION_DEGREE.search(line):
        return True
    normalized = re.sub(r"[^a-z0-9]", "", line.lower())
    normalized = re.sub(r"^(?:19|20)\d{2}", "", normalized)
    return normalized.startswith((
        "masterof", "bachelorof", "hsc", "ssc", "btech", "mtech",
        "bachelor", "master", "bca", "mca", "bba", "mba", "bcom", "mcom",
    ))


def _education_institution(text: str) -> str:
    searchable_text = re.sub(
        r"\bpre[- ]?university(?:\s+course)?\b",
        "",
        text,
        flags=re.I,
    )
    full_university = re.search(
        r"\b(?!(?:Engineering)\s)(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,4})\s+University"
        r"(?:\s+of\s+[A-Z][\w.&'-]+(?:\s+[A-Z][\w.&'-]+)*)?"
        r"(?:\s+\([A-Z0-9]+\))?",
        searchable_text,
    )
    if full_university:
        return full_university.group(0).strip()

    patterns = (
        r"\bUniversity\s+of\s+[A-Z][\w.&'-]*(?:\s+[A-Z][\w.&'-]*){0,3}",
        r"\b[A-Z][\w.&'-]*\s+University\b",
        r"\b[A-Z][\w.&'-]*\s+(?:Institute|College|School|Polytechnic)"
        r"(?:\s+of\s+[A-Z][\w.&'-]+(?:\s+[A-Z][\w.&'-]+)*)?",
    )
    for pattern in patterns:
        match = re.search(pattern, searchable_text, re.I)
        if match:
            return match.group(0).strip()

    board = re.search(r"\b(?:GSHSEB|CBSE|ICSE|GSEB)\b", searchable_text, re.I)
    if board:
        school = re.search(r"[A-Z][\w.-]*School\b", searchable_text, re.I)
        return f"{school.group(0)} {board.group(0)}" if school else board.group(0)
    return ""


def _ocr_pdf_pages(content: bytes, native_pages: list[str], force_ocr: bool = False) -> list[str]:
    try:
        import pymupdf as fitz
        import pytesseract
        from PIL import Image
    except ImportError:
        return native_pages

    document = fitz.open(stream=content, filetype="pdf")
    ocr_pages = []
    for page_number, native_text in enumerate(native_pages):
        native_text = native_text.strip()
        if not force_ocr and len(native_text) >= 120:
            ocr_pages.append(native_text)
            continue

        page = document.load_page(page_number)
        pixmap = page.get_pixmap(matrix=fitz.Matrix(300 / 72, 300 / 72), alpha=False)
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        ocr_text = pytesseract.image_to_string(image, config="--psm 6").strip()
        if native_text and ocr_text:
            ocr_pages.append(native_text + "\n" + ocr_text)
        else:
            ocr_pages.append(native_text or ocr_text)
    document.close()
    return ocr_pages

def extract_text(filename: str, content: bytes, force_ocr: bool = False) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        native_pages = [""] * len(reader.pages) if force_ocr else [
            page.extract_text() or "" for page in reader.pages
        ]
        extracted_pages = _ocr_pdf_pages(content, native_pages, force_ocr=force_ocr)
        return "\n".join(extracted_pages).strip()
    if suffix == ".docx":
        doc = Document(io.BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs).strip()
    if suffix in {".txt", ".md"}:
        return content.decode("utf-8", errors="ignore").strip()
    raise ValueError("Unsupported file type. Upload PDF, DOCX, TXT or MD.")


def _parse_education_details(lines: list[str]) -> list[dict[str, str]]:
    groups: list[list[str]] = []
    for line in lines:
        starts_degree = _has_education_degree(line)
        current_has_degree = groups and any(_has_education_degree(item) for item in groups[-1])
        line_institution = _education_institution(line)
        current_institution = _education_institution(" ".join(groups[-1])) if groups else ""
        starts_new_institution = (
            line_institution
            and current_has_degree
            and current_institution
            and line_institution.casefold() != current_institution.casefold()
        )
        if (starts_degree and current_has_degree) or starts_new_institution:
            groups.append([])
        elif (
            current_has_degree
            and not starts_degree
            and not line_institution
            and re.fullmatch(
                r"[A-Z][\w.'-]*(?:\s+[A-Z][\w.'-]*)*,\s*"
                r"[A-Z][\w.'-]*(?:\s+[A-Z][\w.'-]*)*",
                line,
            )
        ):
            continue
        if not groups:
            groups.append([])
        groups[-1].append(line)

    records = []
    for group in groups:
        combined = " ".join(group)
        date_match = _EDUCATION_DATE_RANGE.search(combined)
        labeled_grade = re.search(
            r"\b(?:grade|gpa|cgpa|percentage|score)\s*[:=-]?\s*"
            r"([\w.%+-]+(?:\s*/\s*[\w.%+-]+)?)",
            combined,
            re.I,
        )
        ratio_grade = re.search(
            r"(?<!\w)(\d+(?:\.\d+)?\s*/\s*\d+(?:\.\d+)?)(?!\w)",
            combined,
        )
        percent_grade = re.search(r"(?<!\w)(\d{1,3}(?:\.\d+)?)\s*%", combined)
        if labeled_grade:
            grade = labeled_grade.group(1)
        elif ratio_grade:
            grade = ratio_grade.group(1)
        elif percent_grade:
            grade_line = next(line for line in group if percent_grade.group(0) in line)
            if re.match(r"^\s*(?:19|20)\d{2}\b", grade_line):
                grade = percent_grade.group(0).replace(" ", "")
            else:
                grade = percent_grade.group(1)
        else:
            grade = ""

        start_year = next(
            (
                match.group(1)
                for line in group if _has_education_degree(line)
                for match in [re.match(r"^\s*((?:19|20)\d{2})\s+", line)]
                if match
            ),
            "",
        )
        end_years = [
            match.group(1)
            for line in group if not _has_education_degree(line)
            for match in [re.match(r"^\s*((?:19|20)\d{2})\b", line)]
            if match
        ]
        from_year = date_match.group("from") if date_match else start_year
        to_year = date_match.group("to").title() if date_match else (
            end_years[-1] if end_years and end_years[-1] != from_year else ""
        )

        institution_segment = _education_institution(combined)
        if not institution_segment and records:
            institution_segment = records[-1]["university"]
        degree_text = _EDUCATION_DATE_RANGE.sub("", combined)
        if institution_segment:
            degree_text = re.sub(re.escape(institution_segment), "", degree_text, flags=re.I)
        degree_text = re.sub(
            r"\b(?:grade|gpa|cgpa|percentage|score)\s*[:=-]?\s*"
            r"[\w.%+-]+(?:\s*/\s*[\w.%+-]+)?"
            r"|(?<!\w)\d+(?:\.\d+)?\s*/\s*\d+(?:\.\d+)?(?!\w)"
            r"|(?<!\w)\d{1,3}(?:\.\d+)?\s*%"
            r"|(?<!\w)(?:19|20)\d{2}(?!\w)",
            "",
            degree_text,
            flags=re.I,
        )
        degree_segment = re.sub(r"\s+", " ", degree_text).strip(" ,;|:-()[]")

        record = {
            "from": from_year,
            "to": to_year,
            "degree": degree_segment,
            "university": institution_segment,
            "grade": grade,
        }
        if any(record.values()):
            records.append(record)
        print(f"Extracted education record: {record}")
    return records


def parse_resume_details(text: str) -> dict:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    full_name = candidate_name(text)
    name_parts = full_name.split() if full_name else []

    email_match = re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", text, re.I)
    phone_match = re.search(r"(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?){2,4}\d{3,4}", text)

    address = None
    for line in lines[:12]:
        if re.search(r"\b(address|location|city|street|road|avenue|district)\b", line, re.I):
            address = re.sub(r"^\s*(address|location)\s*[:\-]?\s*", "", line, flags=re.I)
            break

    def section_values(
        section_names: tuple[str, ...],
        stop_names: tuple[str, ...] = (),
        max_lines: int = 12,
    ):
        found = []
        collecting = False
        for line in lines:
            lower = line.lower().strip(" :-")
            if lower in section_names:
                collecting = True
                continue
            if lower in stop_names:
                collecting = False
                continue
            if collecting and len(found) < max_lines:
                found.append(line)
        return found

    experience_lines = section_values(
        (
            "experience", "work experience", "professional experience", "employment",
            "employment history", "work history", "career history", "professional background",
        ),
        (
            "education", "education details", "education qualifications", "education & qualifications",
            "education and qualifications", "educational details", "educational qualifications",
            "academic qualifications", "academic background", "qualifications", "summary",
            "professional summary", "profile", "objective", "skills", "technical skills", "projects",
            "certifications", "licenses", "languages", "publications", "awards", "interests", "references",
        ),
        max_lines=100,
    )
    education_lines = section_values(
        (
            "education", "education details", "educational details", "educational qualifications",
            "education qualifications", "education & qualifications", "education and qualifications",
            "academic qualifications", "academic background", "qualifications",
        ),
        ("experience", "work experience", "skills", "projects", "certifications"),
        max_lines=100,
    )

    summary_lines = section_values(
        ("summary", "professional summary", "profile", "objective"),
        (
            "experience", "education", "skills", "work experience", "professional experience",
            "employment", "projects", "certifications", "languages", "publications", "awards",
            "interests", "references",
        ),
        max_lines=100,
    )
    project_lines = section_values(
        ("projects", "personal projects", "academic projects"),
        ("experience", "education", "skills", "certifications", "work experience"),
    )
    certification_lines = section_values(
        ("certifications", "licenses", "licenses and certifications"),
        ("experience", "education", "skills", "projects", "work experience"),
    )
    language_lines = section_values(
        ("languages", "language skills"),
        ("experience", "education", "skills", "projects", "certifications"),
    )

    linkedin = sorted(set(re.findall(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/[^\s),]+", text, re.I)))
    github = sorted(set(re.findall(r"https?://(?:www\.)?github\.com/[^\s),]+", text, re.I)))
    urls = sorted(set(re.findall(r"https?://[^\s<>)]+", text, re.I)))

    return {
        "name": name_parts[0] if name_parts else None,
        "middlename": " ".join(name_parts[1:-1]) if len(name_parts) > 2 else None,
        "surname": name_parts[-1] if len(name_parts) > 1 else None,
        "address": address,
        "email": email_match.group(0) if email_match else None,
        "phone": phone_match.group(0).strip() if phone_match else None,
        "job_experience_details": {
            "experience_years": extract_experience(text),
            "details": experience_lines,
            "projects": project_lines,
        },
        "education_details": _parse_education_details(education_lines),
        "certifications": certification_lines,
        "languages": language_lines,
        "skills": extract_skills(text),
        "summary": " ".join(summary_lines) if summary_lines else None,
        "linkedin": linkedin,
        "github": github,
        "websites": [url for url in urls if not re.search(r"(linkedin\.com|github\.com)", url, re.I)],
    }


def extract_resume_details(filename: str, content: bytes) -> tuple[str, dict]:
    text = extract_text(filename, content)
    parsed_profile = parse_resume_details(text)
    records = parsed_profile["education_details"]

    if Path(filename).suffix.lower() == ".pdf" and (
        not records or any(not record.get("degree") or not record.get("university") for record in records)
    ):
        ocr_text = extract_text(filename, content, force_ocr=True)
        ocr_profile = parse_resume_details(ocr_text)
        ocr_records = ocr_profile["education_details"]
        if len(ocr_records) > len(records) or sum(
            bool(record.get("degree")) + bool(record.get("university")) for record in ocr_records
        ) > sum(bool(record.get("degree")) + bool(record.get("university")) for record in records):
            return ocr_text, ocr_profile

    return text, parsed_profile