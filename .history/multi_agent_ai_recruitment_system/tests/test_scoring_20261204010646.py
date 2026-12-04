from unittest.mock import patch

from app.scoring import extract_skills, score_candidate
from app.resume_parser import extract_resume_details, parse_resume_details

def test_extract_skills():
    assert "python" in extract_skills("Built APIs using Python and FastAPI")


def test_resume_skills_include_full_skill_section_without_category_labels():
    text = """
    Technical Skills
    Programming Languages: Python, Java, TypeScript
    Frameworks & Libraries: TensorFlow, Keras
    Backend and Databases: FastAPI
    Libraries: OpenTelemetry, Pandas
    Databases: PostgreSQL, Redis
    Languages:
    Go, Rust

    Experience
    Software Engineer at Example Corp
    """

    skills = parse_resume_details(text)["skills"]
    normalized = {skill.casefold() for skill in skills}

    assert {
        "python", "java", "typescript", "tensorflow", "keras", "fastapi",
        "opentelemetry", "pandas", "postgresql", "redis", "go", "rust",
    }.issubset(normalized)
    assert "backend and databases: fastapi" not in normalized
    assert not normalized.intersection({
        "programming languages", "frameworks", "libraries", "databases", "languages",
        "backend and databases",
    })


def test_certifications_stop_before_awards_section():
    text = """
    Certifications
    • Introduction to Generative AI – Google Cloud (2025)
    • Machine Learning Program – ISRO (2023)
    Achievements and Awards
    • First place in a hackathon
    Education
    Bachelor of Science, Test University, 2018 - 2022
    """

    parsed_profile = parse_resume_details(text)
    assert parsed_profile["certifications"] == [
        "• Introduction to Generative AI – Google Cloud (2025)",
        "• Machine Learning Program – ISRO (2023)",
    ]
    assert parsed_profile["achievements_and_awards"] == ["• First place in a hackathon"]


def test_score_candidate():
    score, matched, missing, required = score_candidate(["python", "fastapi"], "Need Python, FastAPI and Docker")
    assert score == 66.7
    assert set(matched) == {"python", "fastapi"}
    assert "docker" in missing


def test_parse_resume_details_extracts_enriched_sections():
    text = """
    John Doe
    john.doe@example.com
    +1 555 123 4567
    https://linkedin.com/in/johndoe
    https://github.com/johndoe

    Summary
    Backend engineer with Python experience.

    Experience
    Senior Engineer at Example Corp

    Education
    BSc Computer Science

    Projects
    Built a recruitment platform

    Certifications
    AWS Certified Developer

    Languages
    English
    Spanish

    Skills
    Python, FastAPI, PostgreSQL
    """
    details = parse_resume_details(text)
    assert details["email"] == "john.doe@example.com"
    assert details["linkedin"] == ["https://linkedin.com/in/johndoe"]
    assert details["github"] == ["https://github.com/johndoe"]
    assert "Senior Engineer at Example Corp" in details["job_experience_details"]["details"]
    assert "AWS Certified Developer" in details["certifications"]
    assert "English" in details["languages"]


def test_parse_resume_details_combines_repeated_experience_sections():
    text = """
    Experience
    Senior Engineer at Example Corp

    Education
    Bachelor of Science in Computer Science

    Professional Experience
    Data Analyst at Northwind Ltd

    Skills
    Python
    """

    experience = parse_resume_details(text)["job_experience_details"]["details"]

    assert "Senior Engineer at Example Corp" in experience
    assert "Data Analyst at Northwind Ltd" in experience


def test_parse_resume_summary_keeps_more_than_eight_lines():
    summary_lines = [f"Professional summary line {number}." for number in range(1, 16)]
    text = "Professional Summary\n" + "\n".join(summary_lines) + "\nExperience\nSoftware Engineer at Example Corp"

    details = parse_resume_details(text)

    assert "Professional summary line 15." in details["summary"]
    assert "Software Engineer at Example Corp" not in details["summary"]


def test_parse_education_years_degree_and_university_from_resume_lines():
    text = """
    Education
    Bachelor of Science in Computer Science, University of Northbridge, 2016 - 2020, GPA: 3.8
    Master of Science in Data Science | Easton Institute of Technology | 2021 – 2023 | 91%
    B.Tech in Information Technology (2018 - 2022)
    Anna University
    2010 MasterofTechnology,ComputerScience&Engineering Nirma
University
2012 8.06/10
2005 BachelorofEngineering,ComputerEngineering SVIT,Gujarat
University
2009 68%
2004 H.S.C,Science GSHSEB
2005 70%
2002 S.S.C,GurukulSchool GSHSEB
2003 84.29%
Rajiv Gandhi University of Knowledge Technologies (RGUKT)
B.Tech in Computer Science and Engineering, CGPA: 9.2 / 10.0
Rajiv Gandhi University of Knowledge Technologies (RGUKT)
Ongole, Andhra Pradesh
2023– 2027
Ongole, Andhra Pradesh
Pre University Course, CGPA: 9.8 / 10.0
2021– 2023
Certification in Clinical Research : 
U.K, 01/2007 
Aceas Institute - U.K 
Bachelor of Homoeopathic Medicine 
and Surgery : India  
North Gujarat university - India 
HSC : Gujarat, India  
Gujarat higher Secondary Education 
Board - Gujarat, India 
    """

    records = parse_resume_details(text)["education_details"] | parse_resume_details(text)["education"]

    assert records == [
        {
            "from": "2016",
            "to": "2020",
            "degree": "Bachelor of Science in Computer Science",
            "university": "University of Northbridge",
            "grade": "3.8",
        },
        {
            "from": "2021",
            "to": "2023",
            "degree": "Master of Science in Data Science",
            "university": "Easton Institute of Technology",
            "grade": "91",
        },
        {
            "from": "2018",
            "to": "2022",
            "degree": "B.Tech in Information Technology",
            "university": "Anna University",
            "grade": "",
        },
        {
            "from": "2010",
            "to": "2012",
            "degree": "MasterofTechnology,ComputerScience&Engineering",
            "university": "Nirma University",
            "grade": "8.06/10",
        },
        {
            "from": "2005",
            "to": "2009",
            "degree": "BachelorofEngineering,ComputerEngineering SVIT",
            "university": "Gujarat University",
            "grade": "68%",
        },
        {
            "from": "2004",
            "to": "2005",
            "degree": "H.S.C,Science",
            "university": "GSHSEB",
            "grade": "70%",
        },
        {
            "from": "2002",
            "to": "2003",
            "degree": "S.S.C",
            "university": "GurukulSchool GSHSEB",
            "grade": "84.29%",
        },
        {
            "from": "2023",
            "to": "2027",
            "degree": "B.Tech in Computer Science and Engineering",
            "university": "Rajiv Gandhi University of Knowledge Technologies (RGUKT)",
            "grade": "9.2 / 10.0",
        },
        {
            "from": "2021",
            "to": "2023",
            "degree": "Pre University Course",
            "university": "Rajiv Gandhi University of Knowledge Technologies (RGUKT)",
            "grade": "9.8 / 10.0",
        },
        {
            "from": "01/2007",
            "to": "",
            "degree": "Aceas Institute - U.K",
            "university": "Certification in Clinical Research : U.K",
            "grade": "",
        },
        {
            "from": "",
            "to": "",
            "degree": "Bachelor of Homoeopathic Medicine and Surgery : India",
            "university": "North Gujarat university - India",
            "grade": "",
        },
        {
            "from": "",
            "to": "",
            "degree": "Bachelor of Homoeopathic Medicine and Surgery : India",
            "university": "North Gujarat university - India",
            "grade": "",
        },


        HSC : Gujarat, India  
Gujarat higher Secondary Education 
Board - Gujarat, India 

    ]


def test_parse_education_with_educational_qualifications_heading():
    text = """
    Educational Qualifications
    Bachelor of Engineering, Gujarat University, 2005 - 2009
    """

    records = parse_resume_details(text)["education_details"]

    assert records[0]["from"] == "2005"
    assert records[0]["to"] == "2009"
    assert records[0]["university"] == "Gujarat University"


def test_parse_education_stops_at_professional_experience_section():
    text = """
    Education
    BSc Computer Science, Northbridge University, 2016 - 2020

    Professional Experience
    Software Engineer at Example Corp, 2020 - Present
    """

    records = parse_resume_details(text)["education_details"]

    assert records == [{
        "from": "2016",
        "to": "2020",
        "degree": "BSc Computer Science",
        "university": "Northbridge University",
        "grade": "",
    }]


def test_parse_education_ignores_location_lines_around_degree():
    text = """
    Education
    Rajiv Gandhi University of Knowledge Technologies (RGUKT) Ongole, Andhra Pradesh
    B.Tech in Computer Science and Engineering
    Rajiv Gandhi University of Knowledge Technologies (RGUKT) Ongole, Andhra Pradesh
    Ongole, Andhra Pradesh
    2023 - 2027
    """

    records = parse_resume_details(text)["education_details"]

    assert records == [{
        "from": "2023",
        "to": "2027",
        "degree": "B.Tech in Computer Science and Engineering",
        "university": "Rajiv Gandhi University of Knowledge Technologies (RGUKT)",
        "grade": "",
    }]


def test_extract_resume_details_uses_ocr_when_pdf_text_has_no_education():
    ocr_text = """
    Education
    2010 MasterofTechnology,ComputerScience&Engineering Nirma
    University
    2012 8.06/10
    """
    with patch("app.resume_parser.extract_text", side_effect=["Native PDF text only", ocr_text]) as extract:
        extracted_text, details = extract_resume_details("resume.pdf", b"%PDF")

    assert extracted_text == ocr_text
    assert details["education_details"][0] == {
        "from": "2010",
        "to": "2012",
        "degree": "MasterofTechnology,ComputerScience&Engineering",
        "university": "Nirma University",
        "grade": "8.06/10",
    }
    extract.assert_called_with("resume.pdf", b"%PDF", force_ocr=True)


def test_extract_education_from_second_pdf_page():
    import pymupdf as fitz

    education_text = """
    Education
    2010 MasterofTechnology,ComputerScience&Engineering Nirma
    University
    2012 8.06/10
    2005 BachelorofEngineering,ComputerEngineering SVIT,Gujarat
    University
    2009 68%
    """
    document = fitz.open()
    first_page = document.new_page()
    first_page.insert_textbox(
        fitz.Rect(50, 50, 540, 500),
        "Resume overview. " * 20,
        fontsize=11,
    )
    second_page = document.new_page()
    second_page.insert_textbox(
        fitz.Rect(50, 50, 540, 750),
        education_text,
        fontsize=11,
    )
    content = document.tobytes()
    document.close()

    _, details = extract_resume_details("multi-page-resume.pdf", content)

    assert len(details["education_details"]) == 2
    assert details["education_details"][0]["university"] == "Nirma University"
    assert details["education_details"][1]["university"] == "Gujarat University"
