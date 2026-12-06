from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, Field

class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=6, max_length=128)

class LoginRequest(BaseModel):
    email: str
    password: str

class UserOut(BaseModel):
    userid: str
    email: str
    role: str

class JobCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=20)
    expiry_date: date

class JobOut(BaseModel):
    job_id: str
    title: str
    description: str
    expiry_date: date
    createdby: str
    match_score: float = 0.0
    required_experience_years: Optional[float] = None

class ResumeOut(BaseModel):
    resume_id: int
    filename: str
    extracted_name: Optional[str] = None
    experience_years: Optional[float] = None
    skills: List[str] = []
    details: dict = {}

class CandidateResult(BaseModel):
    candidate_id: str
    filename: str
    extracted_name: Optional[str] = None
    skills: List[str] = []
    matched_skills: List[str] = []
    missing_skills: List[str] = []
    match_score: float
    experience_years: Optional[float] = None
    summary: str
    interview_questions: List[str] = []
    review_note: str = "Decision support only; requires human review."

class ApplicationStatus(BaseModel):
    status: str = Field(pattern="^(applied|offered|rejected)$")

class ApplicationOut(BaseModel):
    application_id: int
    job_id: str
    job_title: Optional[str] = None
    job_description: Optional[str] = None
    required_experience_years: Optional[float] = None
    user_experience_years: Optional[float] = None
    appliedby: str
    status: str
    applied_at: str
    result: dict

class JobScorecard(BaseModel):
    job_id: str
    title: str
    expiry_date: date
    total_applied: int
    total_offered: int
    total_rejected: int
    total_pending: int

class AdminDashboardStats(BaseModel):
    total_users: int
    total_jobs: int
    total_resumes: int
    total_applications: int

class JobRatingCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(min_length=2, max_length=2000)

class JobRatingOut(BaseModel):
    rating_id: int
    userid: str
    rating: int
    comment: str
    created_at: str

class JobDetailOut(JobOut):
    average_rating: float = 0.0
    rating_count: int = 0
    ratings: List[JobRatingOut] = []

class ApplyDetailsOut(BaseModel):
    job: JobOut
    stored_resume: Optional[ResumeOut] = None

class AdminCreate(BaseModel):
    email: str
    password: str = Field(min_length=6, max_length=128)

class UserDetailsOut(BaseModel):
    userid: str
    name: Optional[str] = None
    middlename: Optional[str] = None
    surname: Optional[str] = None
    address: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    job_experience_details: dict = {}
    education_details: List[dict | str] = []
    skills: List[str] = []
    summary: Optional[str] = None
    data_use_consent: bool = False
    data_use_consent_at: Optional[datetime] = None

class UserDetailsUpdate(BaseModel):
    name: Optional[str] = None
    middlename: Optional[str] = None
    surname: Optional[str] = None
    address: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    job_experience_details: dict = {}
    education_details: List[dict | str] = []
    skills: List[str] = []
    summary: Optional[str] = None
    data_use_consent: bool = False
