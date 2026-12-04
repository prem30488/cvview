from app.scoring import extract_skills, score_candidate
from app.resume_parser import parse_resume_details

def test_extract_skills():
    assert "python" in extract_skills("Built APIs using Python and FastAPI")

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
    """

    records = parse_resume_details(text)["education_details"]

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
                    "from": "2005",
                    "to": "2009",
                    "degree": "BachelorofEngineering,ComputerEngineering SVIT",
                    "university": "Gujarat University",
                    "grade": "68%",
                },
                {
                            "from": "2005",
                            "to": "2009",
                            "degree": "BachelorofEngineering,ComputerEngineering SVIT",
                            "university": "Gujarat University",
                            "grade": "68%",
                        },
    ]
