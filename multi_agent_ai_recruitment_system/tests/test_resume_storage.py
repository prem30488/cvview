import asyncio
from datetime import date, timedelta
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app import main
from app import db as database
from app.db import Application, Base, Job, Resume, User, UserDetails


def test_storing_resume_replaces_existing_user_resume(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    test_session = sessionmaker(bind=engine, expire_on_commit=False)
    userid = "test-user"

    with test_session() as db:
        user = User(userid=userid, email="resume@example.com", password="hashed")
        db.add(user)
        job = Job(
            job_id="test-job",
            title="Test Engineer",
            description="A test job description long enough for validation.",
            expiry_date=date.today() + timedelta(days=1),
            createdby=userid,
        )
        resume = Resume(userid=userid, filename="old.txt", content=b"old resume")
        db.add_all([job, resume])
        db.flush()
        existing_resume_id = resume.resume_id
        application = Application(
            job_id=job.job_id,
            appliedby=userid,
            resume_id=existing_resume_id,
            candidate_id="test-candidate",
            result={"match_score": 50},
        )
        db.add(application)
        db.commit()

    monkeypatch.setattr(main, "SessionLocal", test_session)
    upload = UploadFile(
        filename="new.txt",
        file=BytesIO(
            b"Technical Skills\n"
            b"Languages: Python, Keras, TensorFlow\n"
            b"Backend and Databases: FastAPI, OpenTelemetry\n"
            b"Education\nBachelor of Science, Test University, 2018 - 2022"
        ),
    )
    response = asyncio.run(main.store_resume(
        upload,
        data_use_consent=True,
        x_user_id=userid,
    ))

    with test_session() as db:
        stored_resumes = db.query(Resume).filter_by(userid=userid).all()
        stored_application = db.query(Application).filter_by(appliedby=userid).one()
        stored_profile = db.query(UserDetails).filter_by(userid=userid).one()

    assert response.resume_id == existing_resume_id
    assert len(stored_resumes) == 1
    assert stored_resumes[0].filename == "new.txt"
    normalized_skills = {skill.casefold() for skill in response.skills}
    assert {"keras", "fastapi", "opentelemetry"}.issubset(normalized_skills)
    assert not any("backend and databases" in skill for skill in normalized_skills)
    assert stored_resumes[0].skills == response.skills
    assert stored_profile.skills == response.skills
    assert stored_profile.data_use_consent is True
    assert stored_profile.data_use_consent_at is not None
    assert stored_application.resume_id is None
    assert stored_application.result == {"match_score": 50}

    engine.dispose()


def test_storing_resume_requires_data_use_consent():
    upload = UploadFile(filename="new.txt", file=BytesIO(b"resume content"))

    with pytest.raises(HTTPException) as error:
        asyncio.run(main.store_resume(upload, data_use_consent=False))

    assert error.value.status_code == 403


def test_saving_profile_details_requires_data_use_consent():
    with pytest.raises(HTTPException) as error:
        main.update_user_details(main.UserDetailsUpdate(), x_user_id="test-user")

    assert error.value.status_code == 403


def test_saving_profile_details_records_data_use_consent(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    test_session = sessionmaker(bind=engine, expire_on_commit=False)
    userid = "consenting-user"
    with test_session() as db:
        db.add(User(userid=userid, email="consent@example.com", password="hashed"))
        db.commit()
    monkeypatch.setattr(main, "SessionLocal", test_session)

    response = main.update_user_details(
        main.UserDetailsUpdate(name="Consenting User", data_use_consent=True),
        x_user_id=userid,
    )

    with test_session() as db:
        profile = db.get(UserDetails, userid)
    assert response.data_use_consent is True
    assert response.data_use_consent_at is not None
    assert profile.data_use_consent is True
    assert profile.data_use_consent_at is not None
    engine.dispose()


def test_profile_reparse_removes_page_numbers_and_personal_section_from_experience(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    test_session = sessionmaker(bind=engine, expire_on_commit=False)
    userid = "legacy-profile"
    resume_text = (
        "Professional Experience\n"
        "Data Analyst at Northwind Ltd\n"
        "Page 1 of 2\n"
        "Personal Information:\n"
        "Name: Jane Doe\n"
        "Email: jane@example.com"
    )
    with test_session() as db:
        db.add(User(userid=userid, email="legacy@example.com", password="hashed"))
        db.add(UserDetails(
            userid=userid,
            job_experience_details={
                "details": ["Data Analyst at Northwind Ltd", "Page 1 of 2", "Name: Jane Doe"],
            },
        ))
        db.add(Resume(
            userid=userid,
            filename="legacy.txt",
            content=resume_text.encode("utf-8"),
            details={
                "resume_parser_version": main.RESUME_PARSER_VERSION - 1,
                "parsed_profile": {"job_experience_details": {"details": ["stale"]}},
            },
        ))
        db.commit()
    monkeypatch.setattr(main, "SessionLocal", test_session)

    profile = main.get_user_details(x_user_id=userid)

    assert profile.job_experience_details["details"] == ["Data Analyst at Northwind Ltd"]
    engine.dispose()


def test_database_initialization_keeps_latest_resume_and_enforces_one_per_user(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    test_session = sessionmaker(bind=engine, expire_on_commit=False)

    with engine.begin() as connection:
        connection.execute(text("DROP INDEX uq_resumes_userid"))
        connection.execute(text("ALTER TABLE user_details DROP COLUMN data_use_consent_at"))
        connection.execute(text("ALTER TABLE user_details DROP COLUMN data_use_consent"))
    with test_session() as db:
        db.add(User(userid="legacy-user", email="legacy@example.com", password="hashed"))
        db.add_all([
            Resume(userid="legacy-user", filename="old.txt", content=b"old"),
            Resume(userid="legacy-user", filename="latest.txt", content=b"latest"),
        ])
        db.commit()

    monkeypatch.setattr(database, "engine", engine)
    database.initialize_database()

    with test_session() as db:
        stored_resumes = db.query(Resume).filter_by(userid="legacy-user").all()

    assert len(stored_resumes) == 1
    assert stored_resumes[0].filename == "latest.txt"
    assert any(index["name"] == "uq_resumes_userid" for index in inspect(engine).get_indexes("resumes"))
    assert {"data_use_consent", "data_use_consent_at"}.issubset(
        {column["name"] for column in inspect(engine).get_columns("user_details")}
    )
    engine.dispose()
