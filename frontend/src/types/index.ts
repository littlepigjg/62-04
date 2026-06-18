export interface ServerConfig {
  id: string;
  name: string;
  host: string;
  port: number;
  username: string;
  password: string;
  private_key: string;
  tags: string[];
}

export interface ExecutionResult {
  task_id: string;
  server_id: string;
  server_name: string;
  command: string;
  exit_code: number | null;
  stdout: string;
  stderr: string;
  start_time: string;
  end_time: string | null;
  status: 'pending' | 'running' | 'success' | 'failed' | 'error';
}

export interface StreamMessage {
  type: 'output' | 'status';
  task_id: string;
  server_id: string;
  server_name: string;
  stream: 'stdout' | 'stderr' | '';
  content: string;
  exit_code: number | null;
  status: string;
  timestamp: string;
}

export interface ScriptTemplate {
  id: string;
  name: string;
  description: string;
  script_content: string;
  interpreter: string;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface LogEntry {
  task_id: string;
  server_name: string;
  server_id: string;
  command: string;
  script_name: string | null;
  start_time: string;
  end_time: string;
  status: string;
  exit_code: number | null;
  output: string;
  log_file: string;
}

export interface CommandExecuteRequest {
  server_ids: string[];
  command: string;
  timeout?: number;
  env?: Record<string, string>;
}

export interface ScriptExecuteRequest {
  server_ids: string[];
  script_content: string;
  script_name?: string;
  interpreter?: string;
  args?: string[];
  timeout?: number;
}

export interface KnowledgeSolutionRef {
  title: string;
  url: string;
}

export interface KnowledgeSolution {
  title: string;
  description: string;
  steps: string[];
  references: KnowledgeSolutionRef[];
}

export interface SimilarCase {
  case_id: string;
  task_id?: string;
  server_name?: string;
  command?: string;
  exit_code?: number | null;
  error_keywords?: string[];
  user_action?: string;
  resolved?: boolean;
  feedback_score?: number;
  positive_rate?: number;
  created_at?: string;
}

export interface KnowledgeRecommendation {
  error_pattern_id: string;
  category: string;
  severity: string;
  score: number;
  matched_keywords: string[];
  matched_synonyms: string[];
  exit_code_match: boolean;
  solutions: KnowledgeSolution[];
  similar_cases: SimilarCase[];
}

export interface KnowledgeFeedbackRequest {
  task_id: string;
  pattern_id: string;
  helpful: boolean;
  comment?: string;
  user_action?: string;
}

export interface KnowledgeFeedbackResponse {
  id: string;
  task_id: string;
  pattern_id: string;
  helpful: boolean;
  comment: string;
  created_at: string;
}

export interface QuestionAnswer {
  answer: string;
  steps: string[];
  pattern_id: string | null;
  confidence: number;
  related_patterns: { pattern_id: string; category: string; score: number }[];
}

export interface ExitCodeInfo {
  exit_code: number;
  meaning: string;
  category: string;
  severity: string;
}

export interface PatternInfo {
  id: string;
  keywords: string[];
  synonyms: string[];
  exit_codes: number[];
  category: string;
  severity: string;
  solution_count: number;
}
