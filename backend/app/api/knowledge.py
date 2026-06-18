from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query

from ..models import (
    KnowledgeRecommendRequest,
    KnowledgeFeedbackRequest,
    KnowledgeQuestionRequest,
    RecommendationResponse,
    SolutionResponse,
    SolutionRefResponse,
    FeedbackResponse,
    QuestionAnswerResponse,
    ExitCodeInfoResponse,
    PatternInfoResponse,
)
from ..core.error_matcher import error_matcher

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])


def _solution_to_response(sol) -> SolutionResponse:
    return SolutionResponse(
        title=sol.title,
        description=sol.description,
        steps=sol.steps,
        references=[
            SolutionRefResponse(title=ref.title, url=ref.url)
            for ref in sol.references
        ],
    )


def _recommendation_to_response(rec) -> RecommendationResponse:
    return RecommendationResponse(
        error_pattern_id=rec.error_pattern_id,
        category=rec.category,
        severity=rec.severity,
        score=round(rec.score, 4),
        matched_keywords=rec.matched_keywords,
        matched_synonyms=rec.matched_synonyms,
        exit_code_match=rec.exit_code_match,
        solutions=[_solution_to_response(s) for s in rec.solutions],
        similar_cases=rec.similar_cases,
    )


@router.post("/recommend", response_model=List[RecommendationResponse])
async def recommend_solutions(req: KnowledgeRecommendRequest):
    if not req.output and req.exit_code is None:
        raise HTTPException(status_code=400, detail="output or exit_code required")

    recommendations = error_matcher.recommend(
        output=req.output,
        exit_code=req.exit_code,
        task_id=req.task_id,
        server_id=req.server_id,
        server_name=req.server_name,
        command=req.command,
        top_k=req.top_k,
    )
    return [_recommendation_to_response(r) for r in recommendations]


@router.post("/feedback", response_model=FeedbackResponse)
async def submit_feedback(req: KnowledgeFeedbackRequest):
    record = error_matcher.submit_feedback(
        task_id=req.task_id,
        pattern_id=req.pattern_id,
        helpful=req.helpful,
        comment=req.comment,
        user_action=req.user_action,
    )
    return FeedbackResponse(
        id=record.id,
        task_id=record.task_id,
        pattern_id=record.pattern_id,
        helpful=record.helpful,
        comment=record.comment,
        created_at=record.created_at,
    )


@router.post("/ask", response_model=QuestionAnswerResponse)
async def ask_question(req: KnowledgeQuestionRequest):
    result = error_matcher.answer_question(
        question=req.question,
        context_output=req.context_output,
    )
    return QuestionAnswerResponse(**result)


@router.get("/similar-cases")
async def find_similar_cases(
    output: str = Query(..., description="Error output to find similar cases for"),
    exit_code: Optional[int] = Query(None),
    limit: int = Query(5, ge=1, le=20),
):
    cases = error_matcher.find_similar_cases(
        output=output,
        exit_code=exit_code,
        limit=limit,
    )
    return cases


@router.get("/exit-code/{exit_code}", response_model=Optional[ExitCodeInfoResponse])
async def get_exit_code_info(exit_code: int):
    info = error_matcher.get_exit_code_info(exit_code)
    if not info:
        raise HTTPException(status_code=404, detail=f"No mapping for exit code {exit_code}")
    return ExitCodeInfoResponse(**info)


@router.get("/patterns", response_model=List[PatternInfoResponse])
async def list_patterns():
    patterns = error_matcher.get_all_patterns()
    return [PatternInfoResponse(**p) for p in patterns]


@router.post("/reload")
async def reload_patterns():
    error_matcher.reload_patterns()
    return {"status": "ok", "message": "Error patterns reloaded"}


@router.get("/stats")
async def get_stats():
    return error_matcher.get_stats()
