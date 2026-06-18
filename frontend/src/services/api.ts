import axios from 'axios';
import type {
  ServerConfig,
  ExecutionResult,
  ScriptTemplate,
  LogEntry,
  CommandExecuteRequest,
  ScriptExecuteRequest,
  KnowledgeRecommendation,
  KnowledgeFeedbackRequest,
  KnowledgeFeedbackResponse,
  QuestionAnswer,
  ExitCodeInfo,
  PatternInfo,
  SimilarCase,
} from '../types';

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
});

export const serversApi = {
  list: (tag?: string): Promise<ServerConfig[]> =>
    api.get('/servers', { params: { tag } }).then(r => r.data),
  get: (id: string): Promise<ServerConfig> =>
    api.get(`/servers/${id}`).then(r => r.data),
  tags: (): Promise<string[]> =>
    api.get('/servers/tags').then(r => r.data),
  create: (data: Partial<ServerConfig>): Promise<ServerConfig> =>
    api.post('/servers', data).then(r => r.data),
  update: (id: string, data: Partial<ServerConfig>): Promise<ServerConfig> =>
    api.put(`/servers/${id}`, data).then(r => r.data),
  delete: (id: string): Promise<void> =>
    api.delete(`/servers/${id}`).then(r => r.data),
  test: (id: string): Promise<{ success: boolean; message: string }> =>
    api.post(`/servers/${id}/test`).then(r => r.data),
};

export const executeApi = {
  command: (data: CommandExecuteRequest): Promise<ExecutionResult[]> =>
    api.post('/execute/command', data).then(r => r.data),
  script: (data: ScriptExecuteRequest): Promise<ExecutionResult[]> =>
    api.post('/execute/script', data).then(r => r.data),
  listTasks: (serverId?: string, limit = 100): Promise<ExecutionResult[]> =>
    api.get('/execute/tasks', { params: { server_id: serverId, limit } }).then(r => r.data),
  getTask: (taskId: string): Promise<ExecutionResult> =>
    api.get(`/execute/tasks/${taskId}`).then(r => r.data),
};

export const templatesApi = {
  list: (tag?: string, keyword?: string): Promise<ScriptTemplate[]> =>
    api.get('/templates', { params: { tag, keyword } }).then(r => r.data),
  tags: (): Promise<string[]> =>
    api.get('/templates/tags').then(r => r.data),
  get: (id: string): Promise<ScriptTemplate> =>
    api.get(`/templates/${id}`).then(r => r.data),
  create: (data: Partial<ScriptTemplate> & { name: string; script_content: string }): Promise<ScriptTemplate> =>
    api.post('/templates', data).then(r => r.data),
  update: (id: string, data: Partial<ScriptTemplate>): Promise<ScriptTemplate> =>
    api.put(`/templates/${id}`, data).then(r => r.data),
  delete: (id: string): Promise<void> =>
    api.delete(`/templates/${id}`).then(r => r.data),
};

export const logsApi = {
  list: (params: { date?: string; server_id?: string; limit?: number } = {}): Promise<LogEntry[]> =>
    api.get('/logs', { params }).then(r => r.data),
  dates: (): Promise<string[]> =>
    api.get('/logs/dates').then(r => r.data),
  getByTask: (taskId: string): Promise<LogEntry> =>
    api.get(`/logs/${taskId}`).then(r => r.data),
};

export const knowledgeApi = {
  recommend: (params: {
    output: string;
    exit_code?: number | null;
    task_id?: string;
    server_id?: string;
    server_name?: string;
    command?: string;
    top_k?: number;
  }): Promise<KnowledgeRecommendation[]> =>
    api.post('/knowledge/recommend', params).then(r => r.data),
  feedback: (data: KnowledgeFeedbackRequest): Promise<KnowledgeFeedbackResponse> =>
    api.post('/knowledge/feedback', data).then(r => r.data),
  ask: (question: string, context_output?: string): Promise<QuestionAnswer> =>
    api.post('/knowledge/ask', { question, context_output: context_output || '' }).then(r => r.data),
  similarCases: (output: string, exit_code?: number | null, limit?: number): Promise<SimilarCase[]> =>
    api.get('/knowledge/similar-cases', { params: { output, exit_code, limit } }).then(r => r.data),
  exitCodeInfo: (exitCode: number): Promise<ExitCodeInfo> =>
    api.get(`/knowledge/exit-code/${exitCode}`).then(r => r.data),
  patterns: (): Promise<PatternInfo[]> =>
    api.get('/knowledge/patterns').then(r => r.data),
  reload: (): Promise<{ status: string; message: string }> =>
    api.post('/knowledge/reload').then(r => r.data),
  stats: (): Promise<Record<string, unknown>> =>
    api.get('/knowledge/stats').then(r => r.data),
};

export default api;
