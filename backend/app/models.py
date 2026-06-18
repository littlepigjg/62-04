from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class CommandExecuteRequest(BaseModel):
    server_ids: List[str]
    command: str
    timeout: int = 300
    env: Dict[str, str] = Field(default_factory=dict)


class ScriptExecuteRequest(BaseModel):
    server_ids: List[str]
    script_content: str
    script_name: Optional[str] = "script.sh"
    interpreter: str = "bash"
    args: List[str] = Field(default_factory=list)
    timeout: int = 300


class TemplateCreateRequest(BaseModel):
    name: str
    description: Optional[str] = ""
    script_content: str
    interpreter: str = "bash"
    tags: List[str] = Field(default_factory=list)


class TemplateUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    script_content: Optional[str] = None
    interpreter: Optional[str] = None
    tags: Optional[List[str]] = None


class ExecutionOutput(BaseModel):
    server_id: str
    server_name: str
    task_id: str
    stream: str
    content: str
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())


class ExecutionResult(BaseModel):
    task_id: str
    server_id: str
    server_name: str
    command: str
    exit_code: Optional[int] = None
    stdout: str = ""
    stderr: str = ""
    start_time: str
    end_time: Optional[str] = None
    status: str = "running"


class LogEntry(BaseModel):
    task_id: str
    server_id: str
    server_name: str
    command: str
    script_name: Optional[str] = None
    exit_code: Optional[int] = None
    start_time: str
    end_time: Optional[str] = None
    status: str
    output: str = ""


class KnowledgeRecommendRequest(BaseModel):
    output: str
    exit_code: Optional[int] = None
    task_id: str = ""
    server_id: str = ""
    server_name: str = ""
    command: str = ""
    top_k: int = 5


class KnowledgeFeedbackRequest(BaseModel):
    task_id: str
    pattern_id: str
    helpful: bool
    comment: str = ""
    user_action: str = ""


class KnowledgeQuestionRequest(BaseModel):
    question: str
    context_output: str = ""


class SolutionRefResponse(BaseModel):
    title: str
    url: str


class SolutionResponse(BaseModel):
    title: str
    description: str
    steps: List[str] = Field(default_factory=list)
    references: List[SolutionRefResponse] = Field(default_factory=list)


class SimilarCaseResponse(BaseModel):
    case_id: str
    task_id: str = ""
    server_name: str = ""
    command: str = ""
    exit_code: Optional[int] = None
    error_keywords: List[str] = Field(default_factory=list)
    user_action: str = ""
    resolved: bool = False
    feedback_score: float = 0.0
    positive_rate: float = 0.0
    created_at: str = ""


class RecommendationResponse(BaseModel):
    error_pattern_id: str
    category: str
    severity: str
    score: float
    matched_keywords: List[str] = Field(default_factory=list)
    matched_synonyms: List[str] = Field(default_factory=list)
    exit_code_match: bool = False
    solutions: List[SolutionResponse] = Field(default_factory=list)
    similar_cases: List[Dict[str, Any]] = Field(default_factory=list)


class FeedbackResponse(BaseModel):
    id: str
    task_id: str
    pattern_id: str
    helpful: bool
    comment: str = ""
    created_at: str = ""


class QuestionAnswerResponse(BaseModel):
    answer: str
    steps: List[str] = Field(default_factory=list)
    pattern_id: Optional[str] = None
    confidence: float = 0.0
    related_patterns: List[Dict[str, Any]] = Field(default_factory=list)


class ExitCodeInfoResponse(BaseModel):
    exit_code: int
    meaning: str
    category: str
    severity: str


class PatternInfoResponse(BaseModel):
    id: str
    keywords: List[str] = Field(default_factory=list)
    synonyms: List[str] = Field(default_factory=list)
    exit_codes: List[int] = Field(default_factory=list)
    category: str = ""
    severity: str = "medium"
    solution_count: int = 0
