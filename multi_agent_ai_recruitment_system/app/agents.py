from typing import TypedDict, Any
from langgraph.graph import StateGraph, END
from .scoring import extract_skills, extract_experience, candidate_name, score_candidate
from .llm import ask_llm

class RecruitmentState(TypedDict, total=False):
    filename: str
    resume_text: str
    job_title: str
    job_description: str
    candidate_id: str
    parsed: dict
    skills: list[str]
    match: dict
    questions: list[str]
    result: dict

def parsing_agent(state: RecruitmentState):
    text = state.get("resume_text", "")
    return {"parsed": {
        "name": candidate_name(text),
        "experience_years": extract_experience(text),
        "text_length": len(text)
    }}

def skill_agent(state: RecruitmentState):
    return {"skills": extract_skills(state.get("resume_text", ""))}

def matching_agent(state: RecruitmentState):
    score, matched, missing, required = score_candidate(
        state.get("skills", []), state.get("job_description", "")
    )
    return {"match": {
        "score": score, "matched": matched, "missing": missing, "required": required
    }}

def ranking_agent(state: RecruitmentState):
    # Explainable score is based on skill coverage only; experience is shown separately,
    # not used as an automatic proxy for candidate quality.
    p = state.get("parsed", {})
    m = state.get("match", {})
    summary = (
        f"Matched {len(m.get('matched', []))} of {len(m.get('required', []))} "
        f"detected job skills. Review the resume and validate skills in an interview."
    )
    result = {
        "candidate_id": state.get("candidate_id"),
        "filename": state.get("filename"),
        "extracted_name": p.get("name"),
        "skills": state.get("skills", []),
        "matched_skills": m.get("matched", []),
        "missing_skills": m.get("missing", []),
        "match_score": m.get("score", 0.0),
        "experience_years": p.get("experience_years"),
        "summary": summary,
        "interview_questions": [],
        "review_note": "Skill coverage is an assistive signal, not a hiring decision. Human review required."
    }
    return {"result": result}

def question_agent(state: RecruitmentState):
    skills = state.get("match", {}).get("matched", [])
    missing = state.get("match", {}).get("missing", [])
    prompt = (
        "Generate exactly 6 concise, fair technical interview questions for this job. "
        "Use the candidate's matched skills and probe relevant missing requirements. "
        "Do not infer personal traits. Return a numbered list only.\n"
        f"Job: {state.get('job_title')}\n"
        f"Matched skills: {skills}\nMissing skills to validate: {missing}\n"
        f"Job description: {state.get('job_description')}"
    )
    answer = ask_llm(prompt)
    if answer:
        questions = [line.strip(" -0123456789.)") for line in answer.splitlines() if line.strip()]
        questions = [q for q in questions if len(q) > 10][:6]
    else:
        focus = (skills + missing)[:6]
        questions = [
            f"Can you describe a project where you used {skill}, and explain your contribution?"
            for skill in focus
        ]
    if not questions:
        questions = [
            "Walk us through a relevant project and the technical decisions you made.",
            "How do you test, debug, and maintain production software?",
            "How would you design a reliable REST API for this role?",
            "Describe how you approach performance and scalability.",
            "How do you collaborate during code reviews?",
            "What would you improve in a system you previously built?"
        ]
    result = dict(state.get("result", {}))
    result["interview_questions"] = questions[:6]
    return {"questions": questions[:6], "result": result}

def build_graph():
    graph = StateGraph(RecruitmentState)
    graph.add_node("resume_parsing_agent", parsing_agent)
    graph.add_node("skill_extraction_agent", skill_agent)
    graph.add_node("job_matching_agent", matching_agent)
    graph.add_node("candidate_ranking_agent", ranking_agent)
    graph.add_node("interview_question_agent", question_agent)
    graph.set_entry_point("resume_parsing_agent")
    graph.add_edge("resume_parsing_agent", "skill_extraction_agent")
    graph.add_edge("skill_extraction_agent", "job_matching_agent")
    graph.add_edge("job_matching_agent", "candidate_ranking_agent")
    graph.add_edge("candidate_ranking_agent", "interview_question_agent")
    graph.add_edge("interview_question_agent", END)
    return graph.compile()

recruitment_graph = build_graph()

def analyze_resume(candidate_id: str, filename: str, resume_text: str, job: dict):
    state = recruitment_graph.invoke({
        "candidate_id": candidate_id,
        "filename": filename,
        "resume_text": resume_text,
        "job_title": job["title"],
        "job_description": job["description"],
    })
    return state["result"]
