from pathlib import Path
from datetime import date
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
_MONTH_WORD = r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
_WORK_DATE = (
    rf"(?:(?:{_MONTH_WORD})\.?\s+(?:\d{{1,2}},?\s+)?(?:19|20)\d{{2}}"
    rf"|\d{{1,2}}\s+(?:{_MONTH_WORD})\.?\s+(?:19|20)\d{{2}}"
    rf"|(?:19|20)\d{{2}}(?:[./-]\d{{1,2}}(?:[./-]\d{{1,2}})?)?"
    rf"|\d{{1,2}}[./-](?:19|20)\d{{2}}"
    r"|present|current|now)"
)
_WORK_DATE_RANGE = re.compile(
    rf"(?<!\w)(?P<start>{_WORK_DATE})\s*(?:-|–|—|\uFFFD|to|until)\s*"
    rf"(?P<end>{_WORK_DATE})(?!\w)",
    re.I,
)
_MONTH_INDEX = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
_EDUCATION_DEGREE = re.compile(
    r"\b(?:ph\.?d\.?|doctorate|master(?:'s)?|bachelor(?:'s)?|"
    r"b\.?\s?tech\.?|m\.?\s?tech\.?|b\.?\s?e\.?|m\.?\s?e\.?|"
    r"b\.?\s?sc\.?|m\.?\s?sc\.?|b\.?\s?a\.?|m\.?\s?a\.?|"
    r"bca|mca|bba|mba|bcom|mcom|associate(?:'s)?|diploma|"
    r"pre[- ]?university(?:\s+course)?|high school|matriculation|"
    r"h\.?s\.?c\.?|s\.?s\.?c\.?)\b",
    re.I,
)
_EDUCATION_LOCATION = re.compile(
    r"[A-Z][\w.'-]*(?:\s+[A-Z][\w.'-]*)*,\s*"
    r"[A-Z][\w.'-]*(?:\s+[A-Z][\w.'-]*)*"
    r"(?:,\s*[A-Z][\w.'-]*(?:\s+[A-Z][\w.'-]*)*)?"
)
_PERSONAL_INFORMATION_HEADING = re.compile(
    r"\b(?:personal\s+(?:information|info|details|profile)|"
    r"contact\s+(?:information|details))\b",
    re.I,
)
_PAGE_NUMBER_MARKER = re.compile(
    r"\bpage(?:\s*(?:no\.?|number))?\s*[:#-]?\s*\d{1,3}"
    r"(?:\s*(?:of|/|\|)\s*\d{1,3})?\b",
    re.I,
)
_PAGE_NUMBER_LINE = re.compile(
    r"^(?:page(?:\s*(?:no\.?|number))?\s*[:#-]?\s*)?"
    r"\d{1,3}(?:\s*(?:of|/)\s*\d{1,3})?$",
    re.I,
)
_EXPERIENCE_SECTION_NAMES = (
    "experience", "work experience", "professional experience", "employment",
    "employment history", "work history", "career history", "professional background",
)
_EXPERIENCE_STOP_NAMES = (
    "education", "education details", "education qualifications", "education & qualifications",
    "education and qualifications", "educational details", "educational qualifications",
    "academic qualifications", "academic background", "qualifications", "summary",
    "professional summary", "profile", "objective", "skills", "technical skills", "projects",
    "certifications", "certificates", "licenses", "languages", "publications", "awards", "interests",
    "references", "personal information", "personal info", "personal details",
    "contact information", "contact details",
)
_ACHIEVEMENT_SECTION_NAMES = (
    "achievements and awards", "achievements/awards", "awards and achievements",
    "awards & achievements", "achievements", "awards", "honors", "honours",
    "accomplishments",
)
_SKILL_CATEGORY_WORD = (
    r"(?:backend|frontend|programming\s+languages?|languages?|frameworks?|libraries|tools?|technologies|"
    r"technical\s+skills?|skills|databases?|cloud(?:\s+platforms?)?|platforms?|"
    r"operating\s+systems?|methodologies|soft\s+skills?|concepts?)"
)
_SKILL_CATEGORY_LABEL = re.compile(
    rf"^{_SKILL_CATEGORY_WORD}(?:\s*(?:/|&|and)\s*{_SKILL_CATEGORY_WORD})*$",
    re.I,
)
_SKILL_CATEGORY_PREFIX = re.compile(
    rf"^{_SKILL_CATEGORY_WORD}(?:\s*(?:/|&|and)\s*{_SKILL_CATEGORY_WORD})*\s*[:\-]\s*",
    re.I,
)
_SKILL_SECTION_HEADING = re.compile(
    r"^(?:[\w.+/#&-]+\s+){0,3}"
    r"(?:skills?|libraries|frameworks?|tools?|technologies|competencies|expertise)"
    r"(?:\s*[-:–—]\s*part(?:\s*\d+)?)?$",
    re.I,
)
_SKILL_COLUMN_STOP_NAMES = frozenset(
    _EXPERIENCE_SECTION_NAMES
    + _EXPERIENCE_STOP_NAMES
    + (
        "achievements", "achievements and awards", "certifications", "certificates",
        "language skills", "languages", "recruiter corner",
    )
)
_PROJECT_SECTION_NAMES = ("projects", "personal projects", "academic projects")
_PROJECT_STOP_SECTION_NAMES = frozenset(
    _EXPERIENCE_SECTION_NAMES
    + _EXPERIENCE_STOP_NAMES
    + _ACHIEVEMENT_SECTION_NAMES
    + ("certifications", "certificates", "recruiter corner")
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
        line_institution = _education_institution(line)
        if line_institution:
            institution_match = re.search(re.escape(line_institution), line, re.I)
            if institution_match and institution_match.start() == 0:
                location_suffix = line[institution_match.end():].strip(" ,|;:-")
                if _EDUCATION_LOCATION.fullmatch(location_suffix):
                    line = line[:institution_match.end()].strip()
        current_has_degree = groups and any(_has_education_degree(item) for item in groups[-1])
        current_institution = _education_institution(" ".join(groups[-1])) if groups else ""
        starts_new_institution = (
            line_institution
            and current_has_degree
            and current_institution
            and line_institution.casefold() != current_institution.casefold()
        )
        is_location_line = (
            not starts_degree
            and not line_institution
            and _EDUCATION_LOCATION.fullmatch(line)
        )
        if is_location_line:
            continue
        if (starts_degree and current_has_degree) or starts_new_institution:
            groups.append([])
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


def _extract_resume_skills(text: str, skill_lines: list[str]) -> list[str]:
    found = {skill.casefold(): skill for skill in extract_skills(text)}
    for line in skill_lines:
        cleaned = re.sub(r"^\s*[•*\-\u2022]\s*", "", line).strip()
        cleaned = _SKILL_CATEGORY_PREFIX.sub("", cleaned, count=1).strip()
        if not cleaned or _SKILL_CATEGORY_LABEL.fullmatch(cleaned):
            continue
        for item in re.split(r"[,;|•\u2022]+", cleaned):
            skill = re.sub(r"^(?:and|&)\s+", "", item.strip(" \t:-"), flags=re.I)
            if skill and not _SKILL_CATEGORY_LABEL.fullmatch(skill):
                found.setdefault(skill.casefold(), skill)
    return sorted(found.values(), key=str.casefold)


def _clean_experience_lines(lines: list[str]) -> list[str]:
    cleaned_lines = []
    for line in lines:
        line = _PAGE_NUMBER_MARKER.sub("", line)
        if _PAGE_NUMBER_LINE.fullmatch(line.strip()):
            continue
        line = re.sub(r"^[\s.]+", "", line).strip(" \t|")
        if line:
            cleaned_lines.append(line)
    return cleaned_lines


def _experience_date_index(value: object) -> int | None:
    text = str(value or "").strip().strip(",;|()[]")
    if not text:
        return None
    if text.casefold() in {"present", "current", "now"}:
        current = date.today()
        return current.year * 12 + current.month

    named_month = re.search(
        rf"\b(?P<month>{_MONTH_WORD})\.?\s+(?:\d{{1,2}},?\s+)?(?P<year>(?:19|20)\d{{2}})\b",
        text,
        re.I,
    )
    if not named_month:
        named_month = re.search(
            rf"\b(?:\d{{1,2}}\s+)?(?P<month>{_MONTH_WORD})\.?\s+(?P<year>(?:19|20)\d{{2}})\b",
            text,
            re.I,
        )
    if named_month:
        return int(named_month.group("year")) * 12 + _MONTH_INDEX[named_month.group("month")[:3].lower()]

    year_first = re.fullmatch(r"((?:19|20)\d{2})(?:[./-](\d{1,2})(?:[./-]\d{1,2})?)?", text)
    if year_first:
        month = int(year_first.group(2) or 1)
        if 1 <= month <= 12:
            return int(year_first.group(1)) * 12 + month

    month_first = re.fullmatch(r"(\d{1,2})[./-]((?:19|20)\d{2})", text)
    if month_first:
        month = int(month_first.group(1))
        if 1 <= month <= 12:
            return int(month_first.group(2)) * 12 + month

    year_only = re.fullmatch(r"((?:19|20)\d{2})", text)
    if year_only:
        return int(year_only.group(1)) * 12 + 1
    return None


def _duration_months(value: object) -> int:
    text = str(value or "")
    years = re.search(r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\b", text, re.I)
    months = re.search(r"(\d+(?:\.\d+)?)\s*months?\b", text, re.I)
    total = (float(years.group(1)) * 12 if years else 0) + (
        float(months.group(1)) if months else 0
    )
    return round(total)


def calculate_experience_years(experience_details: object) -> float | None:
    if not isinstance(experience_details, dict):
        experience_details = {"details": experience_details}

    intervals: list[tuple[int, int]] = []
    duration_months = 0
    entries = experience_details.get("entries") or experience_details.get("experiences") or []
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            start = _experience_date_index(
                entry.get("from") or entry.get("start_date") or entry.get("start")
            )
            end = _experience_date_index(
                entry.get("to") or entry.get("end_date") or entry.get("end")
            )
            if start is not None and end is not None and end >= start:
                intervals.append((start, end))
            else:
                duration_months += _duration_months(entry.get("duration"))

    raw_details = experience_details.get("details", [])
    if isinstance(raw_details, str):
        raw_details = raw_details.splitlines()
    if isinstance(raw_details, list):
        for line in raw_details:
            for match in _WORK_DATE_RANGE.finditer(str(line)):
                start = _experience_date_index(match.group("start"))
                end = _experience_date_index(match.group("end"))
                if start is not None and end is not None and end >= start:
                    intervals.append((start, end))

    if not intervals and not duration_months:
        return None

    merged_months = 0
    current_start: int | None = None
    current_end: int | None = None
    for start, end in sorted(intervals):
        if current_start is None or current_end is None:
            current_start, current_end = start, end
            continue
        if start <= current_end:
            current_end = max(current_end, end)
        else:
            duration_months += current_end - current_start
            current_start, current_end = start, end
    if current_start is not None and current_end is not None:
        duration_months += current_end - current_start
    return round(duration_months / 12, 1)


def _merge_wrapped_certification_lines(lines: list[str]) -> list[str]:
    merged = []
    for line in lines:
        cleaned = line.strip()
        if (
            merged
            and merged[-1].endswith("-")
            and not re.match(r"^\s*[•*\-\u2022]\s*", cleaned)
        ):
            merged[-1] = merged[-1][:-1] + cleaned
        elif (
            merged
            and cleaned.casefold() == "certificate"
            and not re.match(r"^\s*[•*\-\u2022]\s*", merged[-1])
        ):
            merged[-1] = f"{merged[-1].rstrip()} {cleaned}"
        else:
            merged.append(cleaned)
    return merged


def _pdf_experience_column_lines(content: bytes) -> list[str] | None:
    try:
        import pymupdf as fitz
    except ImportError:
        return None

    document = fitz.open(stream=content, filetype="pdf")
    try:
        heading_page = None
        heading_x = 0.0
        heading_block_index = None
        page_blocks = []
        for page_number, page in enumerate(document):
            blocks = sorted(page.get_text("blocks"), key=lambda block: (block[1], block[0]))
            page_blocks.append(blocks)
            for block_index, block in enumerate(blocks):
                if heading_page is None and any(
                    line.lower().strip(" :-") in _EXPERIENCE_SECTION_NAMES
                    for line in block[4].splitlines()
                ):
                    heading_page = page_number
                    heading_x = block[0]
                    heading_block_index = block_index

        if heading_page is None:
            return None

        first_page = document[heading_page]
        if heading_x < first_page.rect.width * 0.25:
            return None

        left_column_right = max(
            (
                block[2]
                for block in page_blocks[heading_page]
                if block[0] < heading_x and block[2] <= heading_x - 10
            ),
            default=0.0,
        )
        column_left = (left_column_right + heading_x) / 2
        collected = []
        collecting = False

        for page_number in range(heading_page, len(document)):
            for block_index, block in enumerate(page_blocks[page_number]):
                block_width = block[2] - block[0]
                if block[0] < column_left or block_width > first_page.rect.width * 0.8:
                    continue
                if page_number == heading_page and block_index < heading_block_index:
                    continue

                for line in block[4].splitlines():
                    normalized = line.lower().strip(" :-")
                    if not collecting:
                        if normalized in _EXPERIENCE_SECTION_NAMES:
                            collecting = True
                        continue
                    if (
                        normalized in _EXPERIENCE_STOP_NAMES
                        or _PERSONAL_INFORMATION_HEADING.search(line)
                    ):
                        return _clean_experience_lines(collected)
                    collected.append(line.strip())

        return _clean_experience_lines(collected) if collecting else None
    finally:
        document.close()


def _pdf_column_divider(blocks, page_width: float) -> float | None:
    x_positions = sorted({block[0] for block in blocks})
    gaps = [
        (right - left, left, right)
        for left, right in zip(x_positions, x_positions[1:])
        if left <= page_width * 0.45 and right >= page_width * 0.30
    ]
    if not gaps:
        return None

    gap, left_edge, right_edge = max(gaps)
    if gap < page_width * 0.04:
        return None
    return (left_edge + right_edge) / 2


def _pdf_line_text(line: dict) -> str:
    return "".join(span.get("text", "") for span in line.get("spans", [])).strip()


def _pdf_span_is_bold(span: dict) -> bool:
    return "bold" in span.get("font", "").casefold() or bool(span.get("flags", 0) & 16)


def _pdf_project_header(line: dict) -> tuple[str, str] | None:
    spans = line.get("spans", [])
    bold_index = next(
        (index for index, span in enumerate(spans) if span.get("text", "").strip() and _pdf_span_is_bold(span)),
        None,
    )
    if bold_index is None:
        return None

    name = "".join(span.get("text", "") for span in spans[:bold_index]).strip()
    if not name or len(name) > 100 or re.match(r"^[•*\-\u2022]\s*", name):
        return None

    name = re.sub(r"\s*tech\s*stack\s*$", "", name, flags=re.I).strip(" :-")
    tech_stack = "".join(
        span.get("text", "")
        for span in spans[bold_index:]
        if _pdf_span_is_bold(span)
    )
    tech_stack = _pdf_clean_project_stack(tech_stack)
    return (name, tech_stack) if name and tech_stack else None


def _pdf_clean_project_stack(text: str) -> str:
    text = re.sub(r"\s*,?\s*\bGitHub\s+Link\b", "", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def _pdf_project_name_line(line: dict) -> str | None:
    spans = [span for span in line.get("spans", []) if span.get("text", "").strip()]
    if not spans or any(_pdf_span_is_bold(span) for span in spans):
        return None

    name = _pdf_line_text(line)
    font_size = max((span.get("size", 0) for span in spans), default=0)
    if (
        not name
        or len(name) > 60
        or len(name.split()) > 6
        or font_size >= 14
        or re.match(r"^[•*\-\u2022]\s*", name)
        or re.search(r"[.!?;:]$", name)
    ):
        return None
    return re.sub(r"\s*tech\s*stack\s*$", "", name, flags=re.I).strip(" :-")


def _pdf_line_is_bold_only(line: dict) -> bool:
    spans = [span for span in line.get("spans", []) if span.get("text", "").strip()]
    return bool(spans) and all(_pdf_span_is_bold(span) for span in spans)


def _merge_project_description(lines: list[str]) -> str:
    merged = []
    for line in lines:
        cleaned = re.sub(r"\s+", " ", line).strip()
        if not cleaned:
            continue
        if not merged or re.match(r"^[•*\-\u2022]\s*", cleaned):
            merged.append(cleaned)
        elif merged[-1].endswith("-"):
            merged[-1] = merged[-1][:-1] + cleaned
        else:
            merged[-1] = f"{merged[-1]} {cleaned}"
    return "\n".join(merged)


def _pdf_project_entries(content: bytes) -> list[dict[str, str]]:
    try:
        import pymupdf as fitz
    except ImportError:
        return []

    document = fitz.open(stream=content, filetype="pdf")
    entries = []
    heading_page = None
    heading_x = 0.0
    try:
        for page_number, page in enumerate(document):
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    if " ".join(_pdf_line_text(line).casefold().split()).strip(" :-") in _PROJECT_SECTION_NAMES:
                        heading_page = page_number
                        heading_x = block["bbox"][0]
                        break
                if heading_page is not None:
                    break
            if heading_page is not None:
                break

        if heading_page is None:
            return entries

        line_records = []
        for page_number in range(heading_page, len(document)):
            page = document[page_number]
            blocks = sorted(
                page.get_text("dict")["blocks"],
                key=lambda block: (block.get("bbox", (0, 0))[1], block.get("bbox", (0, 0))[0]),
            )
            divider = _pdf_column_divider(page.get_text("blocks"), page.rect.width)
            if divider is not None:
                column_left = divider
            elif page_number == heading_page:
                column_left = heading_x - 1
            else:
                column_left = None
            for block in blocks:
                if "lines" not in block or (
                    column_left is not None and block["bbox"][0] < column_left
                ):
                    continue
                line_records.extend((page_number, line) for line in block["lines"])

        current = None
        collecting = False
        reading_stack = False

        def finish_current() -> None:
            if current is None:
                return
            entries.append({
                "name": current["name"],
                "tech_stack": re.sub(r"\s+", " ", " ".join(current["tech_stack"])).strip(),
                "description": _merge_project_description(current["description"]),
            })

        index = 0
        while index < len(line_records):
            _, line = line_records[index]
            text = _pdf_line_text(line)
            normalized = " ".join(text.casefold().split()).strip(" :-")
            if not collecting:
                if normalized in _PROJECT_SECTION_NAMES:
                    collecting = True
                index += 1
                continue
            if normalized in _PROJECT_SECTION_NAMES:
                index += 1
                continue

            font_size = max(
                (span.get("size", 0) for span in line.get("spans", [])),
                default=0,
            )
            if normalized in _PROJECT_STOP_SECTION_NAMES and font_size >= 14:
                break

            header = _pdf_project_header(line)
            if header:
                finish_current()
                current = {
                    "name": header[0],
                    "tech_stack": [header[1]],
                    "description": [],
                }
                reading_stack = True
                index += 1
                continue

            if reading_stack and _pdf_line_is_bold_only(line):
                stack_line = _pdf_clean_project_stack(text)
                if stack_line:
                    current["tech_stack"].append(stack_line)
                index += 1
                continue

            name = _pdf_project_name_line(line)
            if (
                name
                and index + 1 < len(line_records)
                and _pdf_line_is_bold_only(line_records[index + 1][1])
            ):
                finish_current()
                current = {
                    "name": name,
                    "tech_stack": [
                        _pdf_clean_project_stack(_pdf_line_text(line_records[index + 1][1]))
                    ],
                    "description": [],
                }
                reading_stack = True
                index += 2
                continue

            if current is not None:
                reading_stack = False
                current["description"].append(text)
            index += 1

        finish_current()
        return [
            entry
            for entry in entries
            if entry["name"] or entry["tech_stack"] or entry["description"]
        ]
    finally:
        document.close()


def _pdf_skill_column_lines(content: bytes) -> list[str]:
    try:
        import pymupdf as fitz
    except ImportError:
        return []

    document = fitz.open(stream=content, filetype="pdf")
    collected = []
    collecting = False
    try:
        for page in document:
            blocks = sorted(page.get_text("blocks"), key=lambda block: (block[1], block[0]))
            column_divider = _pdf_column_divider(blocks, page.rect.width)
            if column_divider is None:
                collecting = False
                continue

            for block in blocks:
                if block[0] >= column_divider:
                    continue
                block_text = block[4].strip()
                normalized = " ".join(block_text.split())
                heading = normalized.casefold().strip(" :-")
                if _SKILL_SECTION_HEADING.fullmatch(normalized):
                    collecting = True
                    continue
                if heading in _SKILL_COLUMN_STOP_NAMES or _PERSONAL_INFORMATION_HEADING.search(block_text):
                    collecting = False
                    continue
                if collecting:
                    collected.extend(line.strip() for line in block_text.splitlines() if line.strip())
    finally:
        document.close()

    return collected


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
        max_lines: int | None = 12,
        allow_skill_category_headers: bool = False,
        stop_at_skill_headings: bool = False,
    ):
        found = []
        collecting = False
        for line in lines:
            lower = line.lower().strip(" :-")
            if lower in section_names:
                collecting = True
                continue
            personal_heading = _PERSONAL_INFORMATION_HEADING.search(line)
            if personal_heading:
                prefix = line[:personal_heading.start()]
                if collecting and prefix.strip():
                    found.append(prefix)
                collecting = False
                continue
            if lower in stop_names or (
                stop_at_skill_headings and _SKILL_SECTION_HEADING.fullmatch(lower)
            ):
                if (
                    allow_skill_category_headers
                    and collecting
                    and line.rstrip().endswith(":")
                    and _SKILL_CATEGORY_LABEL.fullmatch(lower)
                ):
                    found.append(line)
                    continue
                collecting = False
                continue
            if collecting and (max_lines is None or len(found) < max_lines):
                found.append(line)
        return found

    experience_lines = section_values(
        _EXPERIENCE_SECTION_NAMES,
        _EXPERIENCE_STOP_NAMES,
        max_lines=None,
    )
    experience_lines = _clean_experience_lines(experience_lines)
    education_lines = section_values(
        (
            "education", "education details", "educational details", "educational qualifications",
            "education qualifications", "education & qualifications", "education and qualifications",
            "academic qualifications", "academic background", "qualifications",
        ),
        (
            "experience", "work experience", "professional experience", "employment",
            "employment history", "work history", "career history", "professional background",
            "summary", "professional summary", "profile", "objective", "skills", "technical skills",
            "projects", "personal projects", "academic projects", "certifications", "certificates", "licenses",
            "licenses and certifications", "languages", "language skills", "publications",
            *_ACHIEVEMENT_SECTION_NAMES, "interests", "references",
        ),
        max_lines=100,
        stop_at_skill_headings=True,
    )

    summary_lines = section_values(
        ("summary", "professional summary", "profile", "objective"),
        (
            "experience", "education", "skills", "work experience", "professional experience",
            "employment", "projects", "certifications", "certificates", "languages", "publications", "awards",
            "interests", "references",
        ),
        max_lines=100,
    )
    project_lines = section_values(
        ("projects", "personal projects", "academic projects"),
        ("experience", "education", "skills", "certifications", "certificates", "work experience"),
    )
    certification_lines = section_values(
        ("certifications", "certificates", "licenses", "licenses and certifications"),
        (
            "experience", "work experience", "professional experience", "education", "skills",
            "technical skills", "projects", "summary", "professional summary", "languages",
            "publications", "awards", "achievements", "achievements and awards", "honors",
            "interests", "references", "recruiter corner",
        ),
        max_lines=100,
    )
    certification_lines = _merge_wrapped_certification_lines(certification_lines)
    achievement_lines = section_values(
        _ACHIEVEMENT_SECTION_NAMES,
        (
            "experience", "work experience", "professional experience", "education", "skills",
            "technical skills", "projects", "certifications", "certificates", "licenses",
            "licenses and certifications", "summary", "professional summary", "languages",
            "publications", "interests", "references",
        ),
        max_lines=100,
        stop_at_skill_headings=True,
    )
    language_lines = section_values(
        ("languages", "language skills"),
        ("experience", "education", "skills", "projects", "certifications", "certificates"),
    )
    skill_lines = section_values(
        (
            "skills", "technical skills", "technical expertise", "technical proficiency",
            "core competencies", "key skills", "tools and technologies",
        ),
        (
            "experience", "work experience", "professional experience", "employment",
            "employment history", "work history", "career history", "professional background",
            "education", "education details", "educational details", "educational qualifications",
            "academic qualifications", "academic background", "qualifications", "summary",
            "professional summary", "profile", "objective", "projects", "personal projects",
            "academic projects", "certifications", "certificates", "licenses", "licenses and certifications",
            "languages", "language skills", "publications", "awards", "interests", "references",
        ),
        max_lines=100,
        allow_skill_category_headers=True,
    )

    linkedin = sorted(set(re.findall(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/[^\s),]+", text, re.I)))
    github = sorted(set(re.findall(r"https?://(?:www\.)?github\.com/[^\s),]+", text, re.I)))
    urls = sorted(set(re.findall(r"https?://[^\s<>)]+", text, re.I)))
    experience_years = calculate_experience_years({"details": experience_lines})
    if experience_years is None:
        experience_years = extract_experience(text)

    return {
        "name": name_parts[0] if name_parts else None,
        "middlename": " ".join(name_parts[1:-1]) if len(name_parts) > 2 else None,
        "surname": name_parts[-1] if len(name_parts) > 1 else None,
        "address": address,
        "email": email_match.group(0) if email_match else None,
        "phone": phone_match.group(0).strip() if phone_match else None,
        "job_experience_details": {
            "experience_years": experience_years,
            "details": experience_lines,
            "projects": project_lines,
        },
        "education_details": _parse_education_details(education_lines),
        "certifications": certification_lines,
        "achievements_and_awards": achievement_lines,
        "languages": language_lines,
        "skills": _extract_resume_skills(text, skill_lines),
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
            text, parsed_profile = ocr_text, ocr_profile

    if Path(filename).suffix.lower() == ".pdf":
        column_lines = _pdf_experience_column_lines(content)
        if column_lines is not None:
            parsed_profile["job_experience_details"]["details"] = column_lines
        skill_column_lines = _pdf_skill_column_lines(content)
        if skill_column_lines:
            skills = {skill.casefold(): skill for skill in parsed_profile["skills"]}
            for skill in _extract_resume_skills("", skill_column_lines):
                skills.setdefault(skill.casefold(), skill)
            parsed_profile["skills"] = sorted(skills.values(), key=str.casefold)
        project_entries = _pdf_project_entries(content)
        if project_entries:
            parsed_profile["job_experience_details"]["projects"] = project_entries

    experience_details = parsed_profile.get("job_experience_details") or {}
    experience_years = calculate_experience_years(experience_details)
    if experience_years is not None:
        experience_details["experience_years"] = experience_years

    return text, parsed_profile