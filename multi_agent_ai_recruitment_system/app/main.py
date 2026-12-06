import hashlib
import os
import secrets
from datetime import date, datetime, timedelta
from uuid import uuid4

from fastapi import FastAPI, Header, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func

from .db import SessionLocal, initialize_database, User, Resume, Job, Application, JobRating, UserDetails
from .resume_parser import calculate_experience_years, extract_resume_details, extract_text
from .agents import analyze_resume
from .scoring import (
    extract_skills, extract_experience, extract_required_experience, candidate_name, score_candidate,
)
from .schemas import (
    RegisterRequest, LoginRequest, UserOut, JobCreate, JobOut,
    ResumeOut, ApplicationStatus, ApplicationOut, JobScorecard, AdminDashboardStats,
    JobRatingCreate, JobRatingOut, JobDetailOut, ApplyDetailsOut, AdminCreate,
    UserDetailsOut, UserDetailsUpdate,
)

app = FastAPI(title="Multi-Agent AI Recruitment System", version="2.0.0")
RESUME_PARSER_VERSION = 22
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1|[^:]+):5173",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120000).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, salt, expected = stored.split("$", 2)
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120000).hex()
        return secrets.compare_digest(actual, expected)
    except ValueError:
        return False


def get_user(db, userid: str | None) -> User:
    if not userid:
        raise HTTPException(status_code=401, detail="X-User-ID header required")
    user = db.get(User, userid)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid user")
    return user


def require_admin(db, userid: str | None) -> User:
    user = get_user(db, userid)
    if user.role not in {"admin", "superadmin"}:
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user


def seed_database():
    initialize_database()
    db = SessionLocal()
    try:
        admin = db.query(User).filter_by(email="admin@recruitment.local").first()
        if not admin:
            admin = User(userid=str(uuid4()), email="admin@recruitment.local",
                         password=hash_password("Admin123"), role="admin")
            db.add(admin)
        else:
            admin.password = hash_password("Admin123")
            admin.role = "admin"

        superadmin = db.query(User).filter_by(email="superadmin@recruitment.local").first()
        if not superadmin:
            superadmin = User(userid=str(uuid4()), email="superadmin@recruitment.local",
                              password=hash_password("Superadmin123"), role="superadmin")
            db.add(superadmin)
        else:
            superadmin.password = hash_password("Superadmin123")
            superadmin.role = "superadmin"

        db.flush()

        # Preserve at most one superadmin account. If legacy data contains duplicates,
        # retain the seeded superadmin and convert the others to regular admins.
        extra_superadmins = db.query(User).filter(User.role == "superadmin",
                                                  User.userid != superadmin.userid).all()
        for extra in extra_superadmins:
            extra.role = "admin"

        seed_jobs = [
            ("Principal AI Engineer", "Design LLM systems, Python, FastAPI, PostgreSQL, Docker and RAG architecture.", 60, 8),
            ("Senior Cloud Architect", "AWS, Azure, Kubernetes, Terraform, Docker, networking and distributed systems.", 75, 7),
            ("Staff Backend Engineer", "Python, Java, REST API, PostgreSQL, microservices and system design.", 45, 6),
            ("Machine Learning Lead", "PyTorch, TensorFlow, MLOps, Python, NLP and model deployment.", 90, 7),
            ("Cybersecurity Director", "Security architecture, SIEM, threat modeling, cloud security and compliance.", 60, 8),
            ("Data Platform Engineer", "Python, SQL, PostgreSQL, Spark, Kafka, dbt and cloud data warehouses.", 50, 4),
            ("Full Stack Engineering Manager", "React, Node.js, Python, TypeScript, APIs, Docker and team leadership.", 70, 7),
            ("DevOps Engineering Lead", "Kubernetes, AWS, CI/CD, Linux, Terraform, monitoring and automation.", 55, 6),
            ("Product Analytics Manager", "SQL, Python, statistics, experimentation, dashboards and data storytelling.", 40, 5),
            ("Fintech Solutions Architect", "Java, Spring, Python, Kafka, PostgreSQL, security and financial platforms.", 80, 7),
        ]
        if db.query(Job).count() == 0:
            for title, description, days, required_years in seed_jobs:
                db.add(Job(job_id=str(uuid4()), title=title,
                           description=f"{description} Minimum {required_years}+ years of experience required.",
                           expiry_date=date.today() + timedelta(days=days), createdby=admin.userid))
        else:
            for title, _, _, required_years in seed_jobs:
                seeded_job = db.query(Job).filter_by(title=title, createdby=admin.userid).first()
                if seeded_job and extract_required_experience(seeded_job.description) is None:
                    seeded_job.description = (
                        f"{seeded_job.description.rstrip()} "
                        f"Minimum {required_years}+ years of experience required."
                    )
        db.commit()
    finally:
        db.close()


@app.on_event("startup")
def startup():
    seed_database()


@app.get("/")
def home():
    return {"message": "Multi-Agent AI Recruitment System API", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/auth/register", response_model=UserOut)
def register(payload: RegisterRequest):
    db = SessionLocal()
    try:
        if db.query(User).filter_by(email=payload.email.lower()).first():
            raise HTTPException(status_code=409, detail="Email already registered")
        user = User(userid=str(uuid4()), email=payload.email.lower(), password=hash_password(payload.password), role="user")
        db.add(user)
        db.commit()
        return UserOut(userid=user.userid, email=user.email, role=user.role)
    finally:
        db.close()


@app.post("/auth/login", response_model=UserOut)
def login(payload: LoginRequest):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=payload.email.lower()).first()
        if not user or not verify_password(payload.password, user.password):
            raise HTTPException(status_code=401, detail="Invalid email or password")
        return UserOut(userid=user.userid, email=user.email, role=user.role)
    finally:
        db.close()


@app.post("/resumes", response_model=ResumeOut)
async def store_resume(
    file: UploadFile = File(...),
    data_use_consent: bool = Form(...),
    x_user_id: str | None = Header(default=None, alias="X-User-ID"),
):
    if not data_use_consent:
        raise HTTPException(status_code=403, detail="Consent is required to store a resume")
    db = SessionLocal()
    try:
        user = get_user(db, x_user_id)
        content = await file.read()
        if len(content) > 10 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Resume exceeds 10 MB")
        filename = file.filename or "resume.txt"
        try:
            text, parsed_profile = extract_resume_details(filename, content)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if len(text.strip()) < 30:
            raise HTTPException(status_code=400, detail="Could not extract enough text from resume")
        details = {
            "extracted_name": candidate_name(text),
            "experience_years": parsed_profile["job_experience_details"].get("experience_years"),
            "skills": parsed_profile.get("skills") or extract_skills(text),
        }
        resume = (
            db.query(Resume)
            .filter_by(userid=user.userid)
            .order_by(Resume.resume_id.desc())
            .first()
        )
        if resume:
            db.query(Application).filter(
                Application.appliedby == user.userid,
                Application.resume_id == resume.resume_id,
            ).update({Application.resume_id: None}, synchronize_session=False)
            resume.filename = filename
            resume.content = content
            resume.extracted_name = details["extracted_name"]
            resume.experience_years = details["experience_years"]
            resume.skills = details["skills"]
        else:
            resume = Resume(
                userid=user.userid,
                filename=filename,
                content=content,
                extracted_name=details["extracted_name"],
                experience_years=details["experience_years"],
                skills=details["skills"],
            )
            db.add(resume)
        resume.details = {
            "extracted_text_preview": text[:1000],
            **details,
            "parsed_profile": parsed_profile,
            "resume_parser_version": RESUME_PARSER_VERSION,
        }
        profile = db.get(UserDetails, user.userid)
        if not profile:
            profile = UserDetails(userid=user.userid)
            db.add(profile)
        profile.data_use_consent = True
        profile.data_use_consent_at = datetime.utcnow()
        for field in ("name", "middlename", "surname", "address", "email", "phone", "summary"):
            value = parsed_profile.get(field)
            if value:
                setattr(profile, field, value)
        if parsed_profile.get("job_experience_details"):
            profile.job_experience_details = parsed_profile["job_experience_details"]
        if parsed_profile.get("education_details"):
            profile.education_details = parsed_profile["education_details"]
        profile.skills = details["skills"]
        if not profile.email:
            profile.email = user.email

        db.commit()
        db.refresh(resume)
        return ResumeOut(resume_id=resume.resume_id, filename=resume.filename,
                         extracted_name=resume.extracted_name, experience_years=resume.experience_years,
                         skills=resume.skills, details=resume.details)
    finally:
        db.close()


@app.get("/users/me/resume")
def latest_resume(x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        user = get_user(db, x_user_id)
        resume = db.query(Resume).filter_by(userid=user.userid).order_by(Resume.resume_id.desc()).first()
        if not resume:
            raise HTTPException(status_code=404, detail="No stored resume")
        parsed_profile = (resume.details or {}).get("parsed_profile") or {}
        experience_details = parsed_profile.get("job_experience_details") or {}
        experience_years = calculate_experience_years(experience_details)
        if experience_years is None:
            experience_years = resume.experience_years
        return ResumeOut(resume_id=resume.resume_id, filename=resume.filename,
                         extracted_name=resume.extracted_name, experience_years=experience_years,
                         skills=resume.skills, details=resume.details)
    finally:
        db.close()


@app.get("/jobs", response_model=list[JobOut])
def list_jobs(x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        jobs = db.query(Job).filter(Job.expiry_date >= date.today()).order_by(Job.created_at.desc()).all()
        resume = None
        if x_user_id:
            user = get_user(db, x_user_id)
            resume = db.query(Resume).filter_by(userid=user.userid).order_by(Resume.resume_id.desc()).first()
        return [
            JobOut(
                job_id=job.job_id,
                title=job.title,
                description=job.description,
                expiry_date=job.expiry_date,
                createdby=job.createdby,
                required_experience_years=extract_required_experience(job.description),
                match_score=score_candidate(
                    resume.skills or [],
                    f"{job.title} {job.description}",
                )[0] if resume else 0.0,
            )
            for job in jobs
        ]
    finally:
        db.close()


@app.post("/jobs", response_model=JobOut)
def create_job(payload: JobCreate, x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        admin = require_admin(db, x_user_id)
        if payload.expiry_date <= date.today():
            raise HTTPException(status_code=400, detail="Expiry date must be in the future")
        job = Job(job_id=str(uuid4()), title=payload.title, description=payload.description,
                  expiry_date=payload.expiry_date, createdby=admin.userid)
        db.add(job)
        db.commit()
        return JobOut(job_id=job.job_id, title=job.title, description=job.description,
                      expiry_date=job.expiry_date, createdby=job.createdby)
    finally:
        db.close()


@app.post("/jobs/{job_id}/apply", response_model=ApplicationOut)
async def apply_job(job_id: str, resume_id: int | None = Query(default=None),
                    file: UploadFile | None = File(default=None),
                    x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        user = get_user(db, x_user_id)
        job = db.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if job.expiry_date < date.today():
            raise HTTPException(status_code=400, detail="Job has expired")

        existing = db.query(Application).filter_by(job_id=job_id, appliedby=user.userid).first()
        if existing:
            raise HTTPException(status_code=409, detail="You have already applied for this job")

        profile = db.get(UserDetails, user.userid)
        if not profile or not profile.data_use_consent:
            raise HTTPException(status_code=403, detail="Consent is required to use resume data for an application")

        if resume_id:
            resume = db.query(Resume).filter_by(resume_id=resume_id, userid=user.userid).first()
            if not resume:
                raise HTTPException(status_code=404, detail="Resume not found for this user")
            filename, content = resume.filename, resume.content
        elif file:
            filename, content = file.filename or "resume.txt", await file.read()
            if len(content) > 10 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="Resume exceeds 10 MB")
            text = extract_text(filename, content)
            resume = Resume(userid=user.userid, filename=filename, content=content,
                            extracted_name=candidate_name(text), experience_years=extract_experience(text),
                            skills=extract_skills(text), details={"extracted_text_preview": text[:1000]})
            db.add(resume)
            db.flush()
        else:
            resume = db.query(Resume).filter_by(userid=user.userid).order_by(Resume.resume_id.desc()).first()
            if not resume:
                raise HTTPException(status_code=400, detail="Provide resume_id, upload a resume, or store a resume first")
            filename, content = resume.filename, resume.content

        try:
            text, direct_profile = extract_resume_details(filename, content)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if len(text.strip()) < 30:
            raise HTTPException(status_code=400, detail="Could not extract enough text from resume")

        resume.extracted_name = candidate_name(text)
        resume.experience_years = direct_profile["job_experience_details"].get("experience_years")
        resume.skills = direct_profile.get("skills") or extract_skills(text)
        resume.details = {
            "extracted_text_preview": text[:1000],
            "skills": resume.skills,
            "parsed_profile": direct_profile,
            "resume_parser_version": RESUME_PARSER_VERSION,
        }
        profile = db.get(UserDetails, user.userid)
        if not profile:
            profile = UserDetails(userid=user.userid)
            db.add(profile)
        for field in ("name", "middlename", "surname", "address", "email", "phone", "summary"):
            value = direct_profile.get(field)
            if value:
                setattr(profile, field, value)
        profile.job_experience_details = direct_profile.get("job_experience_details") or {}
        profile.education_details = direct_profile.get("education_details") or []
        profile.skills = direct_profile.get("skills") or []
        if not profile.email:
            profile.email = user.email

        db.commit()

        candidate_id = str(uuid4())
        result = analyze_resume(candidate_id, filename, text,
                                {"title": job.title, "description": job.description})
        result["experience_years"] = resume.experience_years
        application = Application(job_id=job_id, appliedby=user.userid, resume_id=resume.resume_id,
                                  candidate_id=candidate_id, result=result, status="applied")
        db.add(application)
        db.commit()
        db.refresh(application)
        return ApplicationOut(application_id=application.application_id, job_id=application.job_id,
                              appliedby=application.appliedby, status=application.status,
                              applied_at=application.applied_at.isoformat(), result=application.result)
    finally:
        db.close()


@app.get("/users/me/applications", response_model=list[ApplicationOut])
def my_applications(x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        user = get_user(db, x_user_id)
        latest_resume = (
            db.query(Resume)
            .filter_by(userid=user.userid)
            .order_by(Resume.resume_id.desc())
            .first()
        )
        applications = (
            db.query(Application, Job.title, Job.description, Resume)
            .outerjoin(Job, Application.job_id == Job.job_id)
            .outerjoin(Resume, Application.resume_id == Resume.resume_id)
            .filter(Application.appliedby == user.userid)
            .order_by(Application.applied_at.desc())
            .all()
        )
        outputs = []
        for application, job_title, job_description, resume in applications:
            result = application.result or {}
            experience_years = result.get("experience_years")
            experience_resume = resume or latest_resume
            if experience_resume:
                parsed_profile = (experience_resume.details or {}).get("parsed_profile") or {}
                experience_details = parsed_profile.get("job_experience_details") or {}
                calculated_years = calculate_experience_years(experience_details)
                if calculated_years is not None:
                    experience_years = calculated_years
                elif experience_resume.experience_years is not None:
                    experience_years = experience_resume.experience_years
            outputs.append(ApplicationOut(
                application_id=application.application_id,
                job_id=application.job_id,
                job_title=job_title,
                job_description=job_description,
                required_experience_years=extract_required_experience(job_description or ""),
                user_experience_years=experience_years,
                appliedby=application.appliedby,
                status=application.status,
                applied_at=application.applied_at.isoformat(),
                result=result,
            ))
        return outputs
    finally:
        db.close()


@app.get("/admin/applications", response_model=list[ApplicationOut])
def admin_applications(x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        require_admin(db, x_user_id)
        applications = db.query(Application).order_by(Application.applied_at.desc()).all()
        return [ApplicationOut(application_id=a.application_id, job_id=a.job_id, appliedby=a.appliedby,
                               status=a.status, applied_at=a.applied_at.isoformat(), result=a.result)
                for a in applications]
    finally:
        db.close()


@app.patch("/admin/applications/{application_id}/status", response_model=ApplicationOut)
def update_application_status(application_id: int, payload: ApplicationStatus,
                              x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        require_admin(db, x_user_id)
        application = db.get(Application, application_id)
        if not application:
            raise HTTPException(status_code=404, detail="Application not found")
        application.status = payload.status
        db.commit()
        return ApplicationOut(application_id=application.application_id, job_id=application.job_id,
                              appliedby=application.appliedby, status=application.status,
                              applied_at=application.applied_at.isoformat(), result=application.result)
    finally:
        db.close()


@app.get("/admin/dashboard", response_model=list[JobScorecard])
def admin_dashboard(x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        require_admin(db, x_user_id)
        jobs = db.query(Job).all()
        scorecards = []
        for job in jobs:
            applications = db.query(Application).filter_by(job_id=job.job_id).all()
            scorecards.append(JobScorecard(
                job_id=job.job_id, title=job.title, expiry_date=job.expiry_date,
                total_applied=len(applications),
                total_offered=sum(a.status == "offered" for a in applications),
                total_rejected=sum(a.status == "rejected" for a in applications),
                total_pending=sum(a.status == "applied" for a in applications),
            ))
        scorecards.sort(key=lambda item: item.total_applied, reverse=True)
        return scorecards[:5]
    finally:
        db.close()


@app.get("/admin/dashboard/stats", response_model=AdminDashboardStats)
def admin_dashboard_stats(x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        require_admin(db, x_user_id)
        return AdminDashboardStats(
            total_users=db.query(func.count(User.userid)).scalar() or 0,
            total_jobs=db.query(func.count(Job.job_id)).scalar() or 0,
            total_resumes=db.query(func.count(Resume.resume_id)).scalar() or 0,
            total_applications=db.query(func.count(Application.application_id)).scalar() or 0,
        )
    finally:
        db.close()


@app.get("/jobs/{job_id}", response_model=JobDetailOut)
def job_details(job_id: str):
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        ratings = db.query(JobRating).filter_by(job_id=job_id).order_by(JobRating.created_at.desc()).all()
        average = round(sum(r.rating for r in ratings) / len(ratings), 2) if ratings else 0.0
        return JobDetailOut(
            job_id=job.job_id, title=job.title, description=job.description,
            expiry_date=job.expiry_date, createdby=job.createdby,
            average_rating=average, rating_count=len(ratings),
            ratings=[JobRatingOut(rating_id=r.rating_id, userid=r.userid, rating=r.rating,
                                  comment=r.comment, created_at=r.created_at.isoformat()) for r in ratings],
        )
    finally:
        db.close()


@app.get("/jobs/{job_id}/apply-details", response_model=ApplyDetailsOut)
def apply_details(job_id: str, x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        user = get_user(db, x_user_id)
        job = db.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        resume = db.query(Resume).filter_by(userid=user.userid).order_by(Resume.resume_id.desc()).first()
        job_out = JobOut(job_id=job.job_id, title=job.title, description=job.description,
                         expiry_date=job.expiry_date, createdby=job.createdby)
        resume_out = None
        if resume:
            resume_out = ResumeOut(resume_id=resume.resume_id, filename=resume.filename,
                                   extracted_name=resume.extracted_name, experience_years=resume.experience_years,
                                   skills=resume.skills, details=resume.details)
        return ApplyDetailsOut(job=job_out, stored_resume=resume_out)
    finally:
        db.close()


@app.post("/jobs/{job_id}/ratings", response_model=JobRatingOut)
def add_job_rating(job_id: str, payload: JobRatingCreate,
                   x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        user = get_user(db, x_user_id)
        if not db.get(Job, job_id):
            raise HTTPException(status_code=404, detail="Job not found")
        existing = db.query(JobRating).filter_by(job_id=job_id, userid=user.userid).first()
        if existing:
            existing.rating = payload.rating
            existing.comment = payload.comment
            db.commit()
            db.refresh(existing)
            rating = existing
        else:
            rating = JobRating(job_id=job_id, userid=user.userid,
                               rating=payload.rating, comment=payload.comment)
            db.add(rating)
            db.commit()
            db.refresh(rating)
        return JobRatingOut(rating_id=rating.rating_id, userid=rating.userid, rating=rating.rating,
                            comment=rating.comment, created_at=rating.created_at.isoformat())
    finally:
        db.close()


@app.post("/superadmin/admins", response_model=UserOut)
def create_admin(payload: AdminCreate, x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        requester = get_user(db, x_user_id)
        if requester.role != "superadmin":
            raise HTTPException(status_code=403, detail="Superadmin access required")
        email = payload.email.lower()
        if db.query(User).filter_by(email=email).first():
            raise HTTPException(status_code=409, detail="Email already registered")
        admin = User(userid=str(uuid4()), email=email,
                     password=hash_password(payload.password), role="admin")
        db.add(admin)
        db.commit()
        return UserOut(userid=admin.userid, email=admin.email, role=admin.role)
    finally:
        db.close()


@app.get("/users/me/details", response_model=UserDetailsOut)
def get_user_details(x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    db = SessionLocal()
    try:
        user = get_user(db, x_user_id)
        profile = db.get(UserDetails, user.userid)
        latest_resume = (
            db.query(Resume)
            .filter_by(userid=user.userid)
            .order_by(Resume.resume_id.desc())
            .first()
        )
        resume_details = latest_resume.details if latest_resume and isinstance(latest_resume.details, dict) else {}
        profile_created = False
        if not profile:
            if not latest_resume:
                return UserDetailsOut(userid=user.userid, email=user.email)
            saved_parsed_profile = resume_details.get("parsed_profile")
            saved_education = (
                saved_parsed_profile.get("education_details", [])
                if isinstance(saved_parsed_profile, dict) else []
            )
            profile = UserDetails(
                userid=user.userid,
                email=user.email,
                education_details=saved_education,
            )
            db.add(profile)
            profile_created = True

        parser_version = resume_details.get(
            "resume_parser_version",
            resume_details.get("education_parser_version"),
        )
        if latest_resume and parser_version != RESUME_PARSER_VERSION:
            resume_text, parsed_profile = extract_resume_details(
                latest_resume.filename,
                latest_resume.content,
            )
            previous_profile = resume_details.get("parsed_profile")
            parsed_profile = {
                **(previous_profile if isinstance(previous_profile, dict) else {}),
                **parsed_profile,
            }
            profile.job_experience_details = parsed_profile.get("job_experience_details") or {}
            latest_resume.experience_years = profile.job_experience_details.get("experience_years")
            if parsed_profile.get("education_details"):
                profile.education_details = parsed_profile["education_details"]
            profile.skills = parsed_profile.get("skills") or []
            latest_resume.skills = profile.skills
            latest_resume.details = {
                **resume_details,
                "skills": profile.skills,
                "parsed_profile": parsed_profile,
                "resume_parser_version": RESUME_PARSER_VERSION,
            }
            db.commit()
        elif profile_created:
            db.commit()

        return UserDetailsOut(userid=profile.userid, name=profile.name, middlename=profile.middlename,
                              surname=profile.surname, address=profile.address, email=profile.email,
                              phone=profile.phone, job_experience_details=profile.job_experience_details,
                              education_details=profile.education_details, skills=profile.skills,
                              summary=profile.summary, data_use_consent=profile.data_use_consent,
                              data_use_consent_at=profile.data_use_consent_at)
    finally:
        db.close()


@app.put("/users/me/details", response_model=UserDetailsOut)
def update_user_details(payload: UserDetailsUpdate,
                       x_user_id: str | None = Header(default=None, alias="X-User-ID")):
    if not payload.data_use_consent:
        raise HTTPException(status_code=403, detail="Consent is required to save profile details")
    db = SessionLocal()
    try:
        user = get_user(db, x_user_id)
        profile = db.get(UserDetails, user.userid)
        if not profile:
            profile = UserDetails(userid=user.userid)
            db.add(profile)
        for field in ("name", "middlename", "surname", "address", "email", "phone",
                      "job_experience_details", "education_details", "skills", "summary"):
            value = getattr(payload, field)
            if value is not None:
                setattr(profile, field, value)
        profile.data_use_consent = True
        profile.data_use_consent_at = datetime.utcnow()
        db.commit()
        db.refresh(profile)
        return UserDetailsOut(userid=profile.userid, name=profile.name, middlename=profile.middlename,
                              surname=profile.surname, address=profile.address, email=profile.email,
                              phone=profile.phone, job_experience_details=profile.job_experience_details,
                              education_details=profile.education_details, skills=profile.skills,
                              summary=profile.summary, data_use_consent=profile.data_use_consent,
                              data_use_consent_at=profile.data_use_consent_at)
    finally:
        db.close()