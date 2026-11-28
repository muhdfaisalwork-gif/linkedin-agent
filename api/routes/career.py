"""API routes for Structured CV Tailoring (CRDM/CJDM), Public ATS Job Poller, and Profile Alignment Auditor."""
from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Optional

from core.cv_engine.tailor import CVTailoringEngine, MasterCV
from core.jobs.ats_poller import PublicATSPoller
from core.skills.profile_optimizer import ProfileOptimizer
from core.brain.brain import BrainManager
from core.llm.client import UniversalLLMClient

router = APIRouter(prefix="/api/career", tags=["career"])

cv_engine = CVTailoringEngine()
ats_poller = PublicATSPoller()
brain = BrainManager()
llm = UniversalLLMClient()
profile_optimizer = ProfileOptimizer(llm, brain)


class TailorCVRequest(BaseModel):
    job_id: str = "manual-job-1"
    company: str = ""
    role_title: str = "Staff AI Systems Engineer"
    job_description: str = ""
    requirements: Optional[List[str]] = None
    queue_headline_hitl: bool = False


class PollJobsRequest(BaseModel):
    provider: str = "sample"  # sample, greenhouse, lever
    board: str = ""
    required_keywords: Optional[List[str]] = None
    remote_only: bool = False


class ProfileAlignmentRequest(BaseModel):
    current_headline: str
    current_about: str = ""
    current_skills: Optional[List[str]] = None
    target_role: str = "AI & Systems Architect"


@router.get("/cv")
def get_master_cv():
    return cv_engine.load_master_cv().model_dump()


@router.post("/cv")
def update_master_cv(cv: MasterCV):
    cv_engine.save_master_cv(cv)
    return {"status": "saved", "master_cv": cv.model_dump()}


@router.post("/tailor")
def tailor_cv(req: TailorCVRequest):
    cv = cv_engine.load_master_cv()
    reqs = req.requirements
    if not reqs:
        cjdm = cv_engine.parse_job_description(req.job_description, role_title=req.role_title, company=req.company)
        reqs = cjdm["requirements"]
    package = cv_engine.tailor_for_job(
        master_cv=cv,
        job_id=req.job_id,
        role_title=req.role_title,
        job_requirements=reqs,
        company=req.company,
        queue_headline_hitl=req.queue_headline_hitl,
    )
    return package.model_dump()


@router.post("/jobs/poll")
def poll_ats_jobs(req: PollJobsRequest):
    return ats_poller.poll_jobs(
        provider=req.provider,
        board=req.board,
        required_keywords=req.required_keywords,
        remote_only=req.remote_only,
    )


@router.post("/profile-alignment")
def check_profile_alignment(req: ProfileAlignmentRequest):
    return profile_optimizer.audit_profile_alignment(
        current_headline=req.current_headline,
        current_about=req.current_about,
        current_skills=req.current_skills,
        target_role=req.target_role,
    )
