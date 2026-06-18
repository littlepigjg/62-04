import React, { useEffect, useState, useRef, useCallback } from 'react';
import {
  Card,
  Tabs,
  Tag,
  Space,
  Button,
  Input,
  Collapse,
  Typography,
  Tooltip,
  Empty,
  Spin,
  App,
  Progress,
  Badge,
  Divider,
} from 'antd';
import {
  BulbOutlined,
  QuestionCircleOutlined,
  HistoryOutlined,
  LikeOutlined,
  DislikeOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  SendOutlined,
  RobotOutlined,
  FireOutlined,
  ThunderboltOutlined,
  BookOutlined,
  LinkOutlined,
  NumberOutlined,
} from '@ant-design/icons';
import { knowledgeApi } from '@/services/api';
import type {
  KnowledgeRecommendation,
  QuestionAnswer,
  SimilarCase,
} from '@/types';

const { Text, Paragraph, Title } = Typography;
const { Panel } = Collapse;
const { TextArea } = Input;

interface LogLineRef {
  lineNumber: number;
  content: string;
}

interface SmartAssistantProps {
  taskId: string;
  serverId: string;
  serverName: string;
  stdout: string;
  stderr: string;
  exitCode: number | null;
  status: string;
  command: string;
  onLineClick?: (lineNumber: number, stream: 'stdout' | 'stderr') => void;
}

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  steps?: string[];
  confidence?: number;
  patternId?: string | null;
  timestamp: number;
}

const severityConfig: Record<string, { color: string; icon: React.ReactNode }> = {
  critical: { color: 'red', icon: <FireOutlined /> },
  high: { color: 'orange', icon: <ThunderboltOutlined /> },
  medium: { color: 'gold', icon: <BulbOutlined /> },
  low: { color: 'blue', icon: <BulbOutlined /> },
  none: { color: 'default', icon: <BulbOutlined /> },
};

const SmartAssistant: React.FC<SmartAssistantProps> = ({
  taskId,
  serverId,
  serverName,
  stdout,
  stderr,
  exitCode,
  status,
  command,
  onLineClick,
}) => {
  const { message } = App.useApp();
  const [recommendations, setRecommendations] = useState<KnowledgeRecommendation[]>([]);
  const [loading, setLoading] = useState(false);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [feedbackGiven, setFeedbackGiven] = useState<Record<string, 'positive' | 'negative'>>({});
  const [errorLines, setErrorLines] = useState<LogLineRef[]>([]);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const cacheRef = useRef<Map<string, KnowledgeRecommendation[]>>(new Map());

  const combinedOutput = stdout + '\n' + stderr;

  const parseErrorLines = useCallback((output: string): LogLineRef[] => {
    if (!output) return [];
    const lines = output.split('\n');
    const errorIndicators = [
      'error', 'failed', 'denied', 'timeout', 'refused',
      'cannot', 'unable', 'not found', 'killed', 'fatal',
      'exception', 'warning', 'invalid',
    ];
    return lines
      .map((line, idx) => ({
        lineNumber: idx + 1,
        content: line,
      }))
      .filter(l =>
        errorIndicators.some(ind =>
          l.content.toLowerCase().includes(ind)
        )
      )
      .slice(0, 20);
  }, []);

  useEffect(() => {
    if (chatEndRef.current) {
      chatEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [chatMessages]);

  useEffect(() => {
    const isFailed = status === 'failed' || status === 'error' ||
      (status === 'success' && exitCode !== null && exitCode !== 0);

    if (isFailed && combinedOutput.trim()) {
      setErrorLines(parseErrorLines(combinedOutput));
      fetchRecommendations();
    }
  }, [status, exitCode, combinedOutput]);

  const fetchRecommendations = async () => {
    if (!combinedOutput.trim()) return;

    const cacheKey = `${combinedOutput.slice(0, 200)}:${exitCode}`;
    const cached = cacheRef.current.get(cacheKey);
    if (cached) {
      setRecommendations(cached);
      return;
    }

    setLoading(true);
    try {
      const recs = await knowledgeApi.recommend({
        output: combinedOutput,
        exit_code: exitCode,
        task_id: taskId,
        server_id: serverId,
        server_name: serverName,
        command,
        top_k: 5,
      });
      cacheRef.current.set(cacheKey, recs);
      setRecommendations(recs);
    } catch {
      message.error('获取智能推荐失败');
    } finally {
      setLoading(false);
    }
  };

  const handleFeedback = async (
    patternId: string,
    helpful: boolean,
  ) => {
    try {
      await knowledgeApi.feedback({
        task_id: taskId,
        pattern_id: patternId,
        helpful,
      });
      setFeedbackGiven(prev => ({
        ...prev,
        [patternId]: helpful ? 'positive' : 'negative',
      }));
      message.success(helpful ? '感谢反馈！将优化推荐结果' : '感谢反馈！将降低此类推荐优先级');
    } catch {
      message.error('提交反馈失败');
    }
  };

  const handleAsk = async () => {
    if (!chatInput.trim()) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: chatInput,
      timestamp: Date.now(),
    };
    setChatMessages(prev => [...prev, userMsg]);
    setChatInput('');
    setChatLoading(true);

    try {
      const result: QuestionAnswer = await knowledgeApi.ask(
        chatInput,
        combinedOutput,
      );
      const assistantMsg: ChatMessage = {
        id: `a-${Date.now()}`,
        role: 'assistant',
        content: result.answer,
        steps: result.steps,
        confidence: result.confidence,
        patternId: result.pattern_id,
        timestamp: Date.now(),
      };
      setChatMessages(prev => [...prev, assistantMsg]);
    } catch {
      const errorMsg: ChatMessage = {
        id: `e-${Date.now()}`,
        role: 'assistant',
        content: '抱歉，无法获取回答，请稍后重试。',
        timestamp: Date.now(),
      };
      setChatMessages(prev => [...prev, errorMsg]);
    } finally {
      setChatLoading(false);
    }
  };

  const handleLineClick = (lineNumber: number, stream: 'stdout' | 'stderr') => {
    if (onLineClick) {
      onLineClick(lineNumber, stream);
    }
  };

  const renderRecommendations = () => {
    if (loading) {
      return (
        <div style={{ textAlign: 'center', padding: 24 }}>
          <Spin tip="正在分析错误并匹配解决方案..." />
        </div>
      );
    }

    if (recommendations.length === 0) {
      return (
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description={
            status === 'failed' || status === 'error'
              ? '暂无匹配的解决方案，试试向智能助手提问'
              : '任务未出现错误，无需推荐'
          }
        />
      );
    }

    return (
      <Collapse
        accordion
        style={{ background: '#1a1a2e', border: '1px solid #2a2a4a' }}
        expandIconPosition="start"
        items={recommendations.map((rec, idx) => {
          const sev = severityConfig[rec.severity] || severityConfig.medium;
          return {
            key: rec.error_pattern_id,
            label: (
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <Tag color={sev.color} icon={sev.icon}>
                  {rec.severity.toUpperCase()}
                </Tag>
                <Tag color="cyan">{rec.category}</Tag>
                {rec.solutions[0] && (
                  <Text style={{ color: '#e0e0e0', fontSize: 13 }}>
                    {rec.solutions[0].title}
                  </Text>
                )}
                <Tag color="blue" style={{ marginLeft: 'auto' }}>
                  匹配度 {(rec.score * 100).toFixed(0)}%
                </Tag>
              </div>
            ),
            children: (
              <div>
                {rec.matched_keywords.length > 0 && (
                  <div style={{ marginBottom: 8 }}>
                    <Text type="secondary" style={{ fontSize: 12 }}>匹配关键词：</Text>
                    <Space size={4} wrap>
                      {rec.matched_keywords.map(kw => (
                        <Tag key={kw} color="volcano" style={{ fontSize: 11 }}>{kw}</Tag>
                      ))}
                      {rec.matched_synonyms.map(syn => (
                        <Tag key={syn} color="purple" style={{ fontSize: 11 }}>{syn}</Tag>
                      ))}
                    </Space>
                  </div>
                )}
                {rec.exit_code_match && (
                  <div style={{ marginBottom: 8 }}>
                    <Tag color="green" icon={<CheckCircleOutlined />}>
                      退出码匹配 (exit={exitCode})
                    </Tag>
                  </div>
                )}

                {rec.solutions.map((sol, sIdx) => (
                  <Card
                    key={sIdx}
                    size="small"
                    style={{
                      background: '#16213e',
                      border: '1px solid #2a2a4a',
                      marginBottom: 8,
                    }}
                    title={
                      <Space>
                        <BookOutlined />
                        <Text style={{ color: '#e0e0e0' }}>{sol.title}</Text>
                      </Space>
                    }
                  >
                    <Paragraph style={{ color: '#b0b0b0', fontSize: 12, marginBottom: 8 }}>
                      {sol.description}
                    </Paragraph>
                    {sol.steps.length > 0 && (
                      <div>
                        <Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 4 }}>
                          排查步骤：
                        </Text>
                        <ol style={{ margin: 0, paddingLeft: 20 }}>
                          {sol.steps.map((step, stepIdx) => (
                            <li key={stepIdx} style={{ color: '#c0c0c0', fontSize: 12, marginBottom: 4 }}>
                              <code style={{
                                background: '#0f0f23',
                                padding: '1px 4px',
                                borderRadius: 3,
                                fontSize: 11,
                              }}>{step}</code>
                            </li>
                          ))}
                        </ol>
                      </div>
                    )}
                    {sol.references.length > 0 && (
                      <div style={{ marginTop: 8 }}>
                        <Text type="secondary" style={{ fontSize: 12 }}>参考文档：</Text>
                        <Space size={4} wrap>
                          {sol.references.map((ref, rIdx) => (
                            <Tag key={rIdx} icon={<LinkOutlined />} color="geekblue" style={{ fontSize: 11 }}>
                              {ref.title}
                            </Tag>
                          ))}
                        </Space>
                      </div>
                    )}
                  </Card>
                ))}

                {rec.similar_cases.length > 0 && (
                  <div style={{ marginTop: 8 }}>
                    <Divider style={{ margin: '8px 0', borderColor: '#2a2a4a' }}>
                      <Text type="secondary" style={{ fontSize: 11 }}>
                        <HistoryOutlined /> 相似案例
                      </Text>
                    </Divider>
                    {rec.similar_cases.map((c: SimilarCase, cIdx: number) => (
                      <div
                        key={cIdx}
                        style={{
                          background: '#0f0f23',
                          padding: '6px 10px',
                          borderRadius: 4,
                          marginBottom: 4,
                          borderLeft: '3px solid #1677ff',
                        }}
                      >
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                          <Text style={{ color: '#e0e0e0', fontSize: 12 }}>{c.server_name}</Text>
                          <Tag style={{ fontSize: 10 }}>{c.command?.slice(0, 30)}</Tag>
                          {c.resolved && <Tag color="success" style={{ fontSize: 10 }}>已解决</Tag>}
                          {c.feedback_score !== undefined && c.feedback_score > 0 && (
                            <Tag color="blue" style={{ fontSize: 10 }}>
                              有效率 {(c.feedback_score * 100).toFixed(0)}%
                            </Tag>
                          )}
                        </div>
                        {c.user_action && (
                          <Paragraph style={{ color: '#90b0ff', fontSize: 11, margin: '4px 0 0' }}>
                            处理方式：{c.user_action}
                          </Paragraph>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                <div style={{ marginTop: 12, display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                  <Text type="secondary" style={{ fontSize: 11, lineHeight: '24px' }}>此推荐是否有帮助？</Text>
                  <Button
                    size="small"
                    type={feedbackGiven[rec.error_pattern_id] === 'positive' ? 'primary' : 'default'}
                    icon={<LikeOutlined />}
                    onClick={() => handleFeedback(rec.error_pattern_id, true)}
                    disabled={!!feedbackGiven[rec.error_pattern_id]}
                  >
                    有帮助
                  </Button>
                  <Button
                    size="small"
                    danger={feedbackGiven[rec.error_pattern_id] === 'negative'}
                    icon={<DislikeOutlined />}
                    onClick={() => handleFeedback(rec.error_pattern_id, false)}
                    disabled={!!feedbackGiven[rec.error_pattern_id]}
                  >
                    无帮助
                  </Button>
                </div>
              </div>
            ),
          };
        })}
      />
    );
  };

  const renderErrorLines = () => {
    if (errorLines.length === 0) {
      return (
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description="未检测到错误行"
        />
      );
    }

    return (
      <div style={{ maxHeight: 200, overflowY: 'auto' }}>
        {errorLines.map((line) => (
          <div
            key={line.lineNumber}
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              padding: '2px 6px',
              cursor: 'pointer',
              borderRadius: 3,
              transition: 'background 0.2s',
            }}
            onClick={() => {
              const stream = stderr.split('\n').some(
                (l, i) => i + 1 === line.lineNumber - stdout.split('\n').length
              ) ? 'stderr' : 'stdout';
              handleLineClick(line.lineNumber, stream);
            }}
            onMouseEnter={e => {
              (e.currentTarget as HTMLDivElement).style.background = '#2a2a4a';
            }}
            onMouseLeave={e => {
              (e.currentTarget as HTMLDivElement).style.background = 'transparent';
            }}
          >
            <Tag
              color="red"
              style={{
                fontSize: 10,
                lineHeight: '16px',
                padding: '0 4px',
                minWidth: 36,
                textAlign: 'center',
                marginRight: 6,
                flexShrink: 0,
              }}
            >
              <NumberOutlined /> {line.lineNumber}
            </Tag>
            <Text
              style={{
                color: '#f48771',
                fontSize: 11,
                fontFamily: 'Consolas, monospace',
                wordBreak: 'break-all',
                lineHeight: '16px',
              }}
            >
              {line.content.length > 80
                ? line.content.slice(0, 80) + '...'
                : line.content}
            </Text>
          </div>
        ))}
      </div>
    );
  };

  const renderChat = () => {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
        <div style={{ flex: 1, overflowY: 'auto', padding: '8px 4px', minHeight: 200 }}>
          {chatMessages.length === 0 && (
            <Empty
              image={<RobotOutlined style={{ fontSize: 32, color: '#555' }} />}
              description={
                <span style={{ color: '#888', fontSize: 12 }}>
                  输入问题，智能助手将结合错误上下文为您解答
                </span>
              }
            />
          )}
          {chatMessages.map(msg => (
            <div
              key={msg.id}
              style={{
                display: 'flex',
                justifyContent: msg.role === 'user' ? 'flex-end' : 'flex-start',
                marginBottom: 8,
              }}
            >
              <div
                style={{
                  maxWidth: '85%',
                  padding: '6px 10px',
                  borderRadius: 8,
                  background: msg.role === 'user' ? '#1677ff' : '#16213e',
                  border: msg.role === 'assistant' ? '1px solid #2a2a4a' : 'none',
                }}
              >
                {msg.role === 'assistant' && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginBottom: 4 }}>
                    <RobotOutlined style={{ color: '#1677ff', fontSize: 12 }} />
                    <Text style={{ color: '#1677ff', fontSize: 11 }}>智能助手</Text>
                    {msg.confidence !== undefined && msg.confidence > 0 && (
                      <Tag color="blue" style={{ fontSize: 10, marginLeft: 4 }}>
                        置信度 {(msg.confidence * 100).toFixed(0)}%
                      </Tag>
                    )}
                  </div>
                )}
                <Paragraph style={{
                  color: msg.role === 'user' ? '#fff' : '#c0c0c0',
                  fontSize: 12,
                  margin: 0,
                }}>
                  {msg.content}
                </Paragraph>
                {msg.steps && msg.steps.length > 0 && (
                  <div style={{ marginTop: 6 }}>
                    {msg.steps.map((step, idx) => (
                      <div key={idx} style={{ display: 'flex', gap: 4, marginBottom: 2 }}>
                        <Text style={{ color: '#1677ff', fontSize: 11 }}>{idx + 1}.</Text>
                        <code style={{ color: '#90b0ff', fontSize: 11 }}>{step}</code>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
          {chatLoading && (
            <div style={{ textAlign: 'center', padding: 8 }}>
              <Spin size="small" />
            </div>
          )}
          <div ref={chatEndRef} />
        </div>
        <div style={{ display: 'flex', gap: 8, borderTop: '1px solid #2a2a4a', paddingTop: 8 }}>
          <TextArea
            value={chatInput}
            onChange={e => setChatInput(e.target.value)}
            placeholder="输入问题，如：如何排查网络超时？"
            autoSize={{ minRows: 1, maxRows: 3 }}
            style={{
              background: '#16213e',
              color: '#e0e0e0',
              border: '1px solid #2a2a4a',
              fontSize: 12,
            }}
            onPressEnter={e => {
              if (!e.shiftKey) {
                e.preventDefault();
                handleAsk();
              }
            }}
          />
          <Button
            type="primary"
            icon={<SendOutlined />}
            onClick={handleAsk}
            loading={chatLoading}
            disabled={!chatInput.trim()}
          />
        </div>
      </div>
    );
  };

  const isFailed = status === 'failed' || status === 'error';

  return (
    <div
      style={{
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        background: '#1a1a2e',
        borderLeft: '1px solid #2a2a4a',
      }}
    >
      <div
        style={{
          padding: '8px 12px',
          borderBottom: '1px solid #2a2a4a',
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          flexShrink: 0,
        }}
      >
        <RobotOutlined style={{ color: '#1677ff' }} />
        <Text style={{ color: '#e0e0e0', fontWeight: 600, fontSize: 13 }}>智能助手</Text>
        {isFailed && (
          <Badge status="error" />
        )}
        {recommendations.length > 0 && (
          <Tag color="blue" style={{ fontSize: 10 }}>
            {recommendations.length} 条推荐
          </Tag>
        )}
      </div>

      <Tabs
        size="small"
        style={{ flex: 1, overflow: 'hidden' }}
        tabBarStyle={{
          padding: '0 12px',
          marginBottom: 0,
          background: '#16213e',
          borderBottom: '1px solid #2a2a4a',
        }}
        tabBarGutter={16}
        items={[
          {
            key: 'recommend',
            label: (
              <span>
                <BulbOutlined /> 推荐
                {recommendations.length > 0 && (
                  <Badge
                    count={recommendations.length}
                    size="small"
                    style={{ marginLeft: 4 }}
                  />
                )}
              </span>
            ),
            children: (
              <div style={{ padding: '8px 12px', overflowY: 'auto', height: 'calc(100% - 40px)' }}>
                {renderRecommendations()}
              </div>
            ),
          },
          {
            key: 'errors',
            label: (
              <span>
                <NumberOutlined /> 错误行
                {errorLines.length > 0 && (
                  <Badge
                    count={errorLines.length}
                    size="small"
                    style={{ marginLeft: 4 }}
                  />
                )}
              </span>
            ),
            children: (
              <div style={{ padding: '8px 12px', overflowY: 'auto', height: 'calc(100% - 40px)' }}>
                {renderErrorLines()}
              </div>
            ),
          },
          {
            key: 'chat',
            label: (
              <span>
                <QuestionCircleOutlined /> 问答
              </span>
            ),
            children: (
              <div style={{ padding: '8px 12px', height: 'calc(100% - 40px)' }}>
                {renderChat()}
              </div>
            ),
          },
        ]}
      />
    </div>
  );
};

export default SmartAssistant;
