from unittest.mock import patch

from app.scoring import extract_required_experience, extract_skills, score_candidate
from app.resume_parser import calculate_experience_years, extract_resume_details, parse_resume_details

def test_extract_skills():
    assert "python" in extract_skills("Built APIs using Python and FastAPI")

def test_extract_required_experience_from_minimum_and_range():
    assert extract_required_experience("Requires at least 5 years of experience") == 5
    assert extract_required_experience("3-5 years of relevant experience") == 3
    assert extract_required_experience("Experience: 4+ years") == 4
    assert extract_required_experience("Python and Docker skills required") is None

def test_calculate_experience_years_merges_overlapping_date_ranges():
    experience = {
        "details": [
            "Software Engineer, Jan 2020 - Jan 2022",
            "Senior Engineer, Jun 2021 - Jan 2023",
        ],
    }

    assert calculate_experience_years(experience) == 3

def test_resume_profile_uses_experience_section_durations():
    text = """
    Professional Experience
    Software Engineer at Northwind, Jan 2020 - Jan 2022
    Senior Engineer at Northwind, Jun 2021 - Jan 2023

    Education
    Bachelor of Science, Northbridge University, 2016 - 2020
    """

    profile = parse_resume_details(text)

    assert profile["job_experience_details"]["experience_years"] == 3

def test_calculate_experience_years_uses_structured_durations():
    experience = {
        "entries": [
            {"duration": "1 year 6 months"},
            {"duration": "6 months"},
        ],
    }

    assert calculate_experience_years(experience) == 2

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


def test_certificates_heading_extracts_wrapped_entries_and_stops_before_recruiter_details():
    text = """
    Certificates
    Security Auditor ISO 27001 Security Auditor Certificate Government Approved
    Certificate
    • Completed a Security audit course in BISAG for government ap-
    proved certificate for ISO 27001 Security Audit.
    GATE GATE 2010 91% score
    IELTS IELTS 2016 S: 7, L: 6, W: 6, R: 5 | Overall Band: 6
    AI/ML Machine Learning Grade : A+
    • Completed a Machine Learning course in PRANSH Academy for gov-
    ernment approved certificate for Machine Learning.
    Recruiter Corner
    Location Preference Gandhinagar, Ahmedabad
    """

    certifications = parse_resume_details(text)["certifications"]

    assert certifications == [
        "Security Auditor ISO 27001 Security Auditor Certificate Government Approved Certificate",
        "• Completed a Security audit course in BISAG for government approved certificate for ISO 27001 Security Audit.",
        "GATE GATE 2010 91% score",
        "IELTS IELTS 2016 S: 7, L: 6, W: 6, R: 5 | Overall Band: 6",
        "AI/ML Machine Learning Grade : A+",
        "• Completed a Machine Learning course in PRANSH Academy for government approved certificate for Machine Learning.",
    ]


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


def test_education_stops_before_achievements_section():
    text = """
    Education
    2010 Master of Technology in Computer Science, Nirma University
    2012 GPA: 8.06/10

    Achievements
    Stack Overflow Java Expert
    Best Project Winner

    Technical Skills
    Python, Java
    """

    education = parse_resume_details(text)["education_details"]

    assert len(education) == 1
    assert "Master of Technology in Computer Science" in education[0]["degree"]
    assert "Achievements" not in education[0]["degree"]
    assert "Stack Overflow" not in education[0]["degree"]


def test_achievements_stop_before_skill_and_library_sections():
    text = """
    Achievements and Awards
    2012 Best Project Winner
    Titled best project winner of the year.

    Java Libraries
    Java, Spring, Hibernate
    Common Technical Skills - Part 1
    Jenkins, Docker, Kubernetes
    Python Libraries
    Requests, Flask
    """

    achievements = parse_resume_details(text)["achievements_and_awards"]

    assert achievements == [
        "2012 Best Project Winner",
        "Titled best project winner of the year.",
    ]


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


def test_experience_details_skip_page_numbers_and_personal_information_section():
    text = """
    Professional Experience
    Senior Engineer at Example Corp
    Built internal APIs.
    Page 1 of 2
    Data Analyst at Northwind Ltd
    Page 2
    Personal Information:
    Name: Jane Doe
    Email: jane@example.com
    """

    experience = parse_resume_details(text)["job_experience_details"]["details"]

    assert experience == [
        "Senior Engineer at Example Corp",
        "Built internal APIs.",
        "Data Analyst at Northwind Ltd",
    ]


def test_experience_details_stop_at_inline_personal_information_heading():
    text = """
    Experience
    Software Engineer at Example Corp
    Built secure systems.
    Page 1 | 2 PERSONAL INFORMATION ● Gender: Not provided
    """

    experience = parse_resume_details(text)["job_experience_details"]["details"]

    assert experience == ["Software Engineer at Example Corp", "Built secure systems."]


def test_experience_details_include_continuation_after_page_break():
    first_page_lines = [f"Experience detail {number}." for number in range(1, 101)]
    text = "\n".join([
        "Professional Experience",
        "Software Engineer at Example Corp",
        *first_page_lines,
        "Page 2 of 2",
        "Continued experience description from the next page.",
        "Education",
        "BSc Computer Science",
    ])

    experience = parse_resume_details(text)["job_experience_details"]["details"]

    assert experience[-1] == "Continued experience description from the next page."


def test_extract_pdf_experience_continuation_from_right_column():
    import pymupdf as fitz

    document = fitz.open()
    first_page = document.new_page()
    first_page.insert_text((30, 60), "EDUCATION")
    first_page.insert_text((30, 85), "Bachelor of Science")
    first_page.insert_text((30, 110), "Test University 2014 - 2018")
    first_page.insert_text((250, 60), "EXPERIENCE")
    first_page.insert_text((250, 90), "Senior Analyst, Jan 2020 - Feb 2021")
    first_page.insert_text((250, 115), "Example Corp")
    first_page.insert_text((250, 140), "First page description.")

    second_page = document.new_page()
    second_page.insert_text((30, 60), "PERSONAL INFORMATION")
    second_page.insert_text((30, 85), "Gender: Not provided")
    second_page.insert_text((30, 120), "SKILLS")
    second_page.insert_text((30, 145), "Python")
    second_page.insert_text((250, 60), "Description continued on page two.")
    second_page.insert_text((250, 90), "Research Associate, Mar 2018 - Dec 2019")
    second_page.insert_text((250, 115), "Other Company")
    second_page.insert_text((250, 140), "Earlier role description.")
    second_page.insert_text((250, 180), "REFERENCES")
    second_page.insert_text((250, 205), "Available upon request.")
    content = document.tobytes()
    document.close()

    with patch("app.resume_parser._ocr_pdf_pages", side_effect=lambda _, pages, **__: pages):
        _, details = extract_resume_details("two-column-resume.pdf", content)

    experience = details["job_experience_details"]["details"]
    assert "Description continued on page two." in experience
    assert "Research Associate, Mar 2018 - Dec 2019" in experience
    assert "Earlier role description." in experience
    assert not any("Gender:" in line or line == "Python" for line in experience)
    assert not any("Available upon request." in line for line in experience)


def test_extract_pdf_skills_from_left_column_sections_across_pages():
    import pymupdf as fitz

    document = fitz.open()
    first_page = document.new_page(width=612, height=792)
    first_page.insert_text((16, 40), "Java Libraries")
    first_page.insert_text((16, 65), "- Hibernate, JPA, Spring")
    first_page.insert_text((16, 95), "Common Technical Skills - Part 1")
    first_page.insert_text((16, 120), "- CUDA C++, GitHub Copilot")
    first_page.insert_text((300, 40), "Experience")
    first_page.insert_text((300, 70), "RightOnlyToolkit")

    second_page = document.new_page(width=612, height=792)
    second_page.insert_text((16, 40), "Python Technical Skills - Part 2")
    second_page.insert_text((16, 65), "- PyTorchAudio, TensorFlow")
    second_page.insert_text((16, 95), "Languages")
    second_page.insert_text((16, 120), "English")
    second_page.insert_text((300, 40), "Education")
    second_page.insert_text((300, 70), "Bachelor of Science")
    content = document.tobytes()
    document.close()

    with patch("app.resume_parser._ocr_pdf_pages", side_effect=lambda _, pages, **__: pages):
        _, details = extract_resume_details("multi-page-skills.pdf", content)

    skills = {skill.casefold() for skill in details["skills"]}
    assert {
        "hibernate", "jpa", "spring", "cuda c++", "github copilot",
        "pytorchaudio", "tensorflow",
    }.issubset(skills)
    assert not skills.intersection({
        "java libraries", "common technical skills - part 1",
        "python technical skills - part 2", "english", "rightonlytoolkit",
    })


def test_extract_pdf_projects_from_bold_stacks_and_continue_descriptions():
    import pymupdf as fitz

    document = fitz.open()
    first_page = document.new_page(width=612, height=792)
    first_page.insert_text((16, 30), "Technical Skills")
    first_page.insert_text((16, 50), "Python")
    first_page.insert_text((215, 30), "Projects", fontname="hebo", fontsize=17)

    regular_font = fitz.Font("helv")
    bold_font = fitz.Font("hebo")

    def write_project_header(page, y, name, stack):
        writer = fitz.TextWriter(page.rect)
        name_text = f"{name} "
        writer.append((215, y), name_text, font=regular_font, fontsize=10)
        x = 215 + regular_font.text_length(name_text, fontsize=10)
        writer.append((x, y), stack, font=bold_font, fontsize=10)
        writer.write_text(page)

    write_project_header(first_page, 60, "AI/ML techstack", "Java 11, Python, FastAPI,")
    stack_continuation = fitz.TextWriter(first_page.rect)
    stack_continuation.append(
        (215, 78), "Docker, React, GitHub Link", font=bold_font, fontsize=10
    )
    stack_continuation.write_text(first_page)
    first_page.insert_text((215, 100), "- Built a platform with a")
    first_page.insert_text((215, 115), "continuous description.")

    second_page = document.new_page(width=612, height=792)
    second_page.insert_text((16, 30), "Python Technical Skills - Part 2")
    second_page.insert_text((215, 40), "continued across pages.")
    second_page.insert_text((215, 70), "EMR")
    second_project_stack = fitz.TextWriter(second_page.rect)
    second_project_stack.append((215, 85), "Java 8, Spring", font=bold_font, fontsize=10)
    second_project_stack.write_text(second_page)
    second_page.insert_text((215, 95), "- Supports medical records.")
    second_page.insert_text((215, 130), "Education", fontname="hebo", fontsize=17)
    second_page.insert_text((215, 155), "Bachelor of Science")
    second_page.insert_text((215, 175), "Example University")
    content = document.tobytes()
    document.close()

    with patch("app.resume_parser._ocr_pdf_pages", side_effect=lambda _, pages, **__: pages):
        _, details = extract_resume_details("projects-resume.pdf", content)

    projects = details["job_experience_details"]["projects"]
    assert [project["name"] for project in projects] == ["AI/ML", "EMR"]
    assert projects[0]["tech_stack"] == "Java 11, Python, FastAPI, Docker, React"
    assert projects[0]["description"] == (
        "- Built a platform with a continuous description. continued across pages."
    )
    assert projects[1]["tech_stack"] == "Java 8, Spring"
    assert projects[1]["description"] == "- Supports medical records."
    assert "Education" not in projects[1]["description"]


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
            "degree": "HSC : Gujarat, India",
            "university": "Gujarat higher Secondary Education Board - Gujarat, India",
            "grade": "",
        },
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
    with (
        patch("app.resume_parser.extract_text", side_effect=["Native PDF text only", ocr_text]) as extract,
        patch("app.resume_parser._pdf_experience_column_lines", return_value=None),
        patch("app.resume_parser._pdf_skill_column_lines", return_value=[]),
        patch("app.resume_parser._pdf_project_entries", return_value=[]),
    ):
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
