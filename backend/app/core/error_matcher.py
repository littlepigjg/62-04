import difflib
import hashlib
import json
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml


@dataclass
class SolutionRef:
    title: str
    url: str


@dataclass
class Solution:
    title: str
    description: str
    steps: List[str] = field(default_factory=list)
    references: List[SolutionRef] = field(default_factory=list)


@dataclass
class ErrorPattern:
    id: str
    keywords: List[str] = field(default_factory=list)
    synonyms: List[str] = field(default_factory=list)
    exit_codes: List[int] = field(default_factory=list)
    category: str = ""
    severity: str = "medium"
    solutions: List[Solution] = field(default_factory=list)


@dataclass
class ExitCodeMapping:
    meaning: str
    category: str
    severity: str


@dataclass
class MatchResult:
    pattern_id: str
    pattern: ErrorPattern
    score: float
    matched_keywords: List[str] = field(default_factory=list)
    matched_synonyms: List[str] = field(default_factory=list)
    exit_code_match: bool = False


@dataclass
class Recommendation:
    error_pattern_id: str
    category: str
    severity: str
    score: float
    matched_keywords: List[str]
    matched_synonyms: List[str]
    exit_code_match: bool
    solutions: List[Solution]
    similar_cases: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class FeedbackRecord:
    id: str
    task_id: str
    pattern_id: str
    helpful: bool
    comment: str = ""
    created_at: str = ""
    error_keywords: List[str] = field(default_factory=list)


@dataclass
class CaseRecord:
    id: str
    task_id: str
    error_output: str
    error_keywords: List[str]
    exit_code: Optional[int]
    pattern_id: str
    server_id: str
    server_name: str
    command: str
    user_action: str = ""
    resolved: bool = False
    feedback_score: float = 0.0
    created_at: str = ""
    feedback_count: int = 0
    positive_count: int = 0


class LRUCache:
    def __init__(self, max_size: int = 500, ttl: int = 600):
        self._max_size = max_size
        self._ttl = ttl
        self._cache: OrderedDict[str, Tuple[Any, float]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            if key in self._cache:
                val, ts = self._cache[key]
                if time.time() - ts < self._ttl:
                    self._cache.move_to_end(key)
                    return val
                else:
                    del self._cache[key]
            return None

    def put(self, key: str, value: Any) -> None:
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                self._cache[key] = (value, time.time())
            else:
                if len(self._cache) >= self._max_size:
                    self._cache.popitem(last=False)
                self._cache[key] = (value, time.time())

    def invalidate(self, key: str) -> None:
        with self._lock:
            self._cache.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()

    @property
    def size(self) -> int:
        with self._lock:
            return len(self._cache)


class ErrorPatternMatcher:
    FUZZY_THRESHOLD = 0.65
    KEYWORD_WEIGHT = 0.40
    SYNONYM_WEIGHT = 0.25
    EXIT_CODE_WEIGHT = 0.20
    SEVERITY_WEIGHT = 0.10
    FEEDBACK_WEIGHT = 0.05

    SEVERITY_SCORES = {
        "critical": 1.0,
        "high": 0.8,
        "medium": 0.5,
        "low": 0.3,
        "none": 0.0,
    }

    def __init__(self, patterns_path: Optional[str] = None):
        self._patterns: Dict[str, ErrorPattern] = {}
        self._exit_code_map: Dict[int, ExitCodeMapping] = {}
        self._cases: Dict[str, CaseRecord] = {}
        self._feedbacks: Dict[str, FeedbackRecord] = {}
        self._pattern_feedback_scores: Dict[str, float] = {}
        self._cache = LRUCache(max_size=500, ttl=600)
        self._lock = threading.Lock()
        self._patterns_path = patterns_path
        self._load_patterns()

    def _load_patterns(self) -> None:
        if not self._patterns_path:
            base_dir = Path(__file__).resolve().parent.parent.parent.parent
            self._patterns_path = str(base_dir / "config" / "error_patterns.yaml")

        path = Path(self._patterns_path)
        if not path.exists():
            return

        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        for pdata in data.get("error_patterns", []):
            solutions = []
            for sol in pdata.get("solutions", []):
                refs = [
                    SolutionRef(title=r.get("title", ""), url=r.get("url", ""))
                    for r in sol.get("references", [])
                ]
                solutions.append(Solution(
                    title=sol.get("title", ""),
                    description=sol.get("description", ""),
                    steps=sol.get("steps", []),
                    references=refs,
                ))
            pattern = ErrorPattern(
                id=pdata.get("id", ""),
                keywords=[k.lower() for k in pdata.get("keywords", [])],
                synonyms=[s.lower() for s in pdata.get("synonyms", [])],
                exit_codes=pdata.get("exit_codes", []),
                category=pdata.get("category", ""),
                severity=pdata.get("severity", "medium"),
                solutions=solutions,
            )
            self._patterns[pattern.id] = pattern

        for code_str, mapping in data.get("exit_code_mappings", {}).items():
            try:
                code = int(code_str)
                self._exit_code_map[code] = ExitCodeMapping(
                    meaning=mapping.get("meaning", ""),
                    category=mapping.get("category", ""),
                    severity=mapping.get("severity", "none"),
                )
            except (ValueError, TypeError):
                pass

    def reload_patterns(self) -> None:
        with self._lock:
            self._patterns.clear()
            self._exit_code_map.clear()
            self._cache.clear()
            self._load_patterns()

    def _fuzzy_match(self, query: str, candidates: List[str]) -> List[Tuple[str, float]]:
        results = []
        query_lower = query.lower()
        for candidate in candidates:
            candidate_lower = candidate.lower()
            if query_lower in candidate_lower or candidate_lower in query_lower:
                ratio = max(len(query_lower), len(candidate_lower)) / min(len(query_lower), len(candidate_lower)) if min(len(query_lower), len(candidate_lower)) > 0 else 0
                score = min(1.0, ratio)
                results.append((candidate, score))
            else:
                ratio = SequenceMatcher(None, query_lower, candidate_lower).ratio()
                if ratio >= self.FUZZY_THRESHOLD:
                    results.append((candidate, ratio))
        return results

    def _extract_error_keywords(self, output: str) -> List[str]:
        if not output:
            return []
        clean = re.sub(r'\x1b\[[0-9;]*m', '', output)
        clean = re.sub(r'[^a-zA-Z0-9\s\-_:/\.]', ' ', clean)
        tokens = clean.lower().split()
        stop_words = {
            'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
            'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
            'should', 'may', 'might', 'shall', 'can', 'to', 'of', 'in', 'for',
            'on', 'with', 'at', 'by', 'from', 'as', 'into', 'through', 'during',
            'before', 'after', 'above', 'below', 'between', 'out', 'off', 'over',
            'under', 'again', 'further', 'then', 'once', 'here', 'there', 'when',
            'where', 'why', 'how', 'all', 'each', 'few', 'more', 'most', 'other',
            'some', 'such', 'no', 'nor', 'not', 'only', 'own', 'same', 'so',
            'than', 'too', 'very', 'just', 'because', 'but', 'and', 'or', 'if',
            'it', 'its', 'this', 'that', 'these', 'those', 'i', 'me', 'my',
            'we', 'our', 'you', 'your', 'he', 'him', 'his', 'she', 'her',
            'they', 'them', 'their', 'what', 'which', 'who', 'whom',
        }
        keywords = []
        seen = set()
        for token in tokens:
            if token not in stop_words and len(token) > 2 and token not in seen:
                keywords.append(token)
                seen.add(token)
        return keywords

    def _extract_error_phrases(self, output: str) -> List[str]:
        if not output:
            return []
        clean = re.sub(r'\x1b\[[0-9;]*m', '', output)
        error_patterns = [
            r'(?i)(permission denied[^\n]*)',
            r'(?i)(connection (?:timed? ?out|refused|failed)[^\n]*)',
            r'(?i)(no space left on device[^\n]*)',
            r'(?i)(command not found[^\n]*)',
            r'(?i)(out of memory[^\n]*)',
            r'(?i)(cannot allocate memory[^\n]*)',
            r'(?i)(ssh[^\n]*failed[^\n]*)',
            r'(?i)(ssh[^\n]*refused[^\n]*)',
            r'(?i)(certificate[^\n]*failed[^\n]*)',
            r'(?i)(syntax error[^\n]*)',
            r'(?i)(device or resource busy[^\n]*)',
            r'(?i)(process not found[^\n]*)',
            r'(?i)(service[^\n]*failed[^\n]*)',
            r'(?i)(host key[^\n]*)',
            r'(?i)(access denied[^\n]*)',
            r'(?i)(network is unreachable[^\n]*)',
            r'(?i)(no route to host[^\n]*)',
            r'(?i)(could not resolve host[^\n]*)',
            r'(?i)(operation not permitted[^\n]*)',
            r'(?i)(killed[^\n]*)',
            r'(?i)(segmentation fault[^\n]*)',
            r'(?i)(oom-?kill[^\n]*)',
            r'(?i)(write error[^\n]*)',
            r'(?i)(text file busy[^\n]*)',
        ]
        phrases = []
        for pat in error_patterns:
            matches = re.findall(pat, clean)
            phrases.extend([m.strip() for m in matches])
        return phrases

    def match(
        self,
        output: str,
        exit_code: Optional[int] = None,
        top_k: int = 5,
    ) -> List[MatchResult]:
        if not output and exit_code is None:
            return []

        keywords = self._extract_error_keywords(output)
        phrases = self._extract_error_phrases(output)
        search_terms = keywords + phrases

        results: List[MatchResult] = []

        for pattern in self._patterns.values():
            score = 0.0
            matched_kws = []
            matched_syns = []
            ec_match = False

            for term in search_terms:
                for kw in pattern.keywords:
                    if term.lower() == kw.lower():
                        score += self.KEYWORD_WEIGHT
                        matched_kws.append(kw)
                    elif kw.lower() in term.lower() or term.lower() in kw.lower():
                        score += self.KEYWORD_WEIGHT * 0.8
                        matched_kws.append(kw)

            for term in search_terms:
                fuzzy_results = self._fuzzy_match(term, pattern.keywords)
                for candidate, fscore in fuzzy_results:
                    if candidate not in matched_kws and fscore >= self.FUZZY_THRESHOLD:
                        score += self.KEYWORD_WEIGHT * fscore * 0.7
                        matched_kws.append(candidate)

            for term in search_terms:
                for syn in pattern.synonyms:
                    if term.lower() == syn.lower():
                        score += self.SYNONYM_WEIGHT
                        matched_syns.append(syn)
                    elif syn.lower() in term.lower() or term.lower() in syn.lower():
                        score += self.SYNONYM_WEIGHT * 0.7
                        matched_syns.append(syn)

            for term in search_terms:
                fuzzy_results = self._fuzzy_match(term, pattern.synonyms)
                for candidate, fscore in fuzzy_results:
                    if candidate not in matched_syns and fscore >= self.FUZZY_THRESHOLD:
                        score += self.SYNONYM_WEIGHT * fscore * 0.6
                        matched_syns.append(candidate)

            if exit_code is not None and exit_code in pattern.exit_codes:
                score += self.EXIT_CODE_WEIGHT
                ec_match = True

            severity_score = self.SEVERITY_SCORES.get(pattern.severity, 0.5)
            score += self.SEVERITY_WEIGHT * severity_score

            feedback_score = self._pattern_feedback_scores.get(pattern.id, 0.5)
            score += self.FEEDBACK_WEIGHT * feedback_score

            if score > 0:
                results.append(MatchResult(
                    pattern_id=pattern.id,
                    pattern=pattern,
                    score=score,
                    matched_keywords=list(dict.fromkeys(matched_kws)),
                    matched_synonyms=list(dict.fromkeys(matched_syns)),
                    exit_code_match=ec_match,
                ))

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]

    def recommend(
        self,
        output: str,
        exit_code: Optional[int] = None,
        task_id: str = "",
        server_id: str = "",
        server_name: str = "",
        command: str = "",
        top_k: int = 5,
    ) -> List[Recommendation]:
        cache_key = hashlib.md5(
            f"{output[:2000]}:{exit_code}:{top_k}".encode()
        ).hexdigest()

        cached = self._cache.get(cache_key)
        if cached is not None:
            for rec in cached:
                rec.similar_cases = self._find_similar_cases_cached(
                    rec.error_pattern_id, limit=3
                )
            return cached

        match_results = self.match(output, exit_code, top_k)
        recommendations = []

        for mr in match_results:
            similar = self._find_similar_cases_cached(mr.pattern_id, limit=3)
            rec = Recommendation(
                error_pattern_id=mr.pattern_id,
                category=mr.pattern.category,
                severity=mr.pattern.severity,
                score=mr.score,
                matched_keywords=mr.matched_keywords,
                matched_synonyms=mr.matched_synonyms,
                exit_code_match=mr.exit_code_match,
                solutions=mr.pattern.solutions,
                similar_cases=similar,
            )
            recommendations.append(rec)

        self._cache.put(cache_key, recommendations)

        if output and (exit_code is not None and exit_code != 0):
            self._record_case(
                task_id=task_id,
                output=output,
                exit_code=exit_code,
                pattern_id=match_results[0].pattern_id if match_results else "",
                server_id=server_id,
                server_name=server_name,
                command=command,
            )

        return recommendations

    def _record_case(
        self,
        task_id: str,
        output: str,
        exit_code: int,
        pattern_id: str,
        server_id: str,
        server_name: str,
        command: str,
    ) -> None:
        if not task_id or not pattern_id:
            return
        case_id = hashlib.md5(f"{task_id}:{pattern_id}".encode()).hexdigest()[:12]
        keywords = self._extract_error_keywords(output)[:10]
        case = CaseRecord(
            id=case_id,
            task_id=task_id,
            error_output=output[:500],
            error_keywords=keywords,
            exit_code=exit_code,
            pattern_id=pattern_id,
            server_id=server_id,
            server_name=server_name,
            command=command[:200],
            created_at=datetime.now().isoformat(),
        )
        with self._lock:
            self._cases[case_id] = case

    def _find_similar_cases_cached(self, pattern_id: str, limit: int = 3) -> List[Dict[str, Any]]:
        with self._lock:
            cases = [
                c for c in self._cases.values()
                if c.pattern_id == pattern_id and c.feedback_count > 0
            ]
            cases.sort(key=lambda c: c.feedback_score, reverse=True)
            return [
                {
                    "case_id": c.id,
                    "task_id": c.task_id,
                    "server_name": c.server_name,
                    "command": c.command,
                    "error_keywords": c.error_keywords[:5],
                    "user_action": c.user_action,
                    "resolved": c.resolved,
                    "feedback_score": c.feedback_score,
                    "positive_rate": c.positive_count / max(c.feedback_count, 1),
                    "created_at": c.created_at,
                }
                for c in cases[:limit]
            ]

    def find_similar_cases(
        self,
        output: str,
        exit_code: Optional[int] = None,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        keywords = set(self._extract_error_keywords(output))
        if not keywords:
            return []

        with self._lock:
            scored_cases = []
            for case in self._cases.values():
                if exit_code is not None and case.exit_code == exit_code:
                    common = keywords & set(case.error_keywords)
                    if common:
                        score = len(common) / max(len(keywords), 1)
                        score += case.feedback_score * 0.3
                        scored_cases.append((case, score))

            scored_cases.sort(key=lambda x: x[1], reverse=True)
            return [
                {
                    "case_id": c.id,
                    "task_id": c.task_id,
                    "server_name": c.server_name,
                    "command": c.command,
                    "exit_code": c.exit_code,
                    "error_keywords": c.error_keywords[:5],
                    "user_action": c.user_action,
                    "resolved": c.resolved,
                    "feedback_score": c.feedback_score,
                    "created_at": c.created_at,
                }
                for c, _ in scored_cases[:limit]
            ]

    def submit_feedback(
        self,
        task_id: str,
        pattern_id: str,
        helpful: bool,
        comment: str = "",
        user_action: str = "",
    ) -> FeedbackRecord:
        fb_id = hashlib.md5(
            f"{task_id}:{pattern_id}:{time.time()}".encode()
        ).hexdigest()[:12]
        record = FeedbackRecord(
            id=fb_id,
            task_id=task_id,
            pattern_id=pattern_id,
            helpful=helpful,
            comment=comment,
            created_at=datetime.now().isoformat(),
        )

        with self._lock:
            self._feedbacks[fb_id] = record

            if pattern_id in self._pattern_feedback_scores:
                old = self._pattern_feedback_scores[pattern_id]
                alpha = 0.2
                self._pattern_feedback_scores[pattern_id] = (
                    old * (1 - alpha) + (1.0 if helpful else 0.0) * alpha
                )
            else:
                self._pattern_feedback_scores[pattern_id] = 1.0 if helpful else 0.0

            for case in self._cases.values():
                if case.task_id == task_id and case.pattern_id == pattern_id:
                    case.feedback_count += 1
                    if helpful:
                        case.positive_count += 1
                    if user_action:
                        case.user_action = user_action
                    case.resolved = helpful
                    case.feedback_score = case.positive_count / max(case.feedback_count, 1)
                    break

            self._cache.invalidate(pattern_id)

        return record

    def get_exit_code_info(self, exit_code: int) -> Optional[Dict[str, str]]:
        mapping = self._exit_code_map.get(exit_code)
        if mapping:
            return {
                "exit_code": exit_code,
                "meaning": mapping.meaning,
                "category": mapping.category,
                "severity": mapping.severity,
            }
        return None

    def get_all_patterns(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [
                {
                    "id": p.id,
                    "keywords": p.keywords,
                    "synonyms": p.synonyms,
                    "exit_codes": p.exit_codes,
                    "category": p.category,
                    "severity": p.severity,
                    "solution_count": len(p.solutions),
                }
                for p in self._patterns.values()
            ]

    def answer_question(self, question: str, context_output: str = "") -> Dict[str, Any]:
        q_lower = question.lower()

        matched_recommendations = []
        if context_output:
            matches = self.match(context_output, top_k=3)
            for m in matches:
                matched_recommendations.append({
                    "pattern_id": m.pattern_id,
                    "category": m.pattern.category,
                    "score": m.score,
                })
                if q_lower in " ".join(m.pattern.keywords) or q_lower in " ".join(m.pattern.synonyms):
                    return {
                        "answer": m.pattern.solutions[0].description if m.pattern.solutions else "",
                        "steps": m.pattern.solutions[0].steps if m.pattern.solutions else [],
                        "pattern_id": m.pattern_id,
                        "confidence": min(m.score, 1.0),
                        "related_patterns": matched_recommendations,
                    }

        search_terms = self._extract_error_keywords(question)
        best_match = None
        best_score = 0.0

        for pattern in self._patterns.values():
            score = 0.0
            for term in search_terms:
                for kw in pattern.keywords + pattern.synonyms:
                    if term.lower() in kw.lower() or kw.lower() in term.lower():
                        score += 1.0
                fuzzy = self._fuzzy_match(term, pattern.keywords + pattern.synonyms)
                for _, fscore in fuzzy:
                    score += fscore * 0.5

            if score > best_score:
                best_score = score
                best_match = pattern

        if best_match and best_score > 0.5:
            return {
                "answer": best_match.solutions[0].description if best_match.solutions else best_match.category,
                "steps": best_match.solutions[0].steps if best_match.solutions else [],
                "pattern_id": best_match.id,
                "confidence": min(best_score / 5.0, 1.0),
                "related_patterns": matched_recommendations,
            }

        return {
            "answer": "未能精确匹配到相关错误模式，请尝试提供更具体的错误信息或关键词。",
            "steps": [
                "检查完整错误输出中的关键字信息",
                "使用搜索引擎搜索错误信息",
                "查看系统日志获取更多上下文",
            ],
            "pattern_id": None,
            "confidence": 0.0,
            "related_patterns": matched_recommendations,
        }

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "pattern_count": len(self._patterns),
                "case_count": len(self._cases),
                "feedback_count": len(self._feedbacks),
                "cache_size": self._cache.size,
                "exit_code_mappings": len(self._exit_code_map),
                "feedback_scores": dict(self._pattern_feedback_scores),
            }


error_matcher = ErrorPatternMatcher()
