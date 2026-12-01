import React, { useState, useRef, useEffect } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Bot,
  Send,
  Sparkles,
  Shield,
  HelpCircle,
  FileText,
  RefreshCw,
  Terminal,
  Cpu,
  Trash2,
  AlertCircle
} from 'lucide-react';
import { api } from '../services/api';

interface Message {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
  sourceType?: string;
  references?: string[];
  timestamp: string;
}

interface AssistantStatus {
  status: string;
  provider: string;
  model: string;
  is_live: boolean;
  badge: string;
  diagnostic: string;
}

const DEFAULT_WELCOME_MESSAGE: Message = {
  id: 'welcome-1',
  sender: 'assistant',
  text: `### Hello! I am TARA AI

I am your dedicated **Industrial Cybersecurity & Threat Assessment Assistant** for water and electricity critical infrastructure.

#### How I Can Assist:
- **Vulnerability Intelligence:** Correlate your industrial assets against live NIST NVD CVEs and CISA Known Exploited Vulnerabilities.
- **Risk Score Analysis:** Break down multi-factor industrial risk scores calculated across five weighted dimensions.
- **OT Mitigation Guidance:** Provide **IEC 62443** and **NIST SP 800-82** operational hardening checklists.
- **Telemetry Diagnostics:** Explain physical hydraulic envelopes (water level/flow) and smart grid power consumption metrics.

*Ask a question below or select one of the suggested prompts to begin.*`,
  sourceType: 'offline_deterministic_knowledgebase',
  references: ['TARA Knowledgebase', 'NIST SP 800-82 r3', 'IEC 62443'],
  timestamp: new Date().toLocaleTimeString()
};

export const AssistantPage: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>(() => {
    try {
      const saved = sessionStorage.getItem('tara_assistant_history');
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          return parsed;
        }
      }
    } catch {
      // Fallback if sessionStorage is disabled or unparseable
    }
    return [DEFAULT_WELCOME_MESSAGE];
  });

  const [prompt, setPrompt] = useState('');
  const [loading, setLoading] = useState(false);
  const [contextType, setContextType] = useState('general');
  const [assistantStatus, setAssistantStatus] = useState<AssistantStatus | null>(null);
  const chatBottomRef = useRef<HTMLDivElement>(null);

  // Fetch real-time assistant status on mount
  useEffect(() => {
    api.getAssistantStatus()
      .then((st) => {
        setAssistantStatus(st);
        if (st.is_live) {
          setMessages((prev) => {
            if (prev.length === 1 && prev[0].id === 'welcome-1') {
              return [{
                ...prev[0],
                sourceType: 'llm_live',
                references: [
                  'Infrastructure Domain: Full Infrastructure',
                  `AI Provider: ${st.provider.toUpperCase()}`,
                  `Model: ${st.model}`
                ]
              }];
            }
            return prev;
          });
        }
      })
      .catch(() => {
        setAssistantStatus({
          status: 'offline',
          provider: 'none',
          model: 'deterministic-knowledgebase',
          is_live: false,
          badge: 'Deterministic Knowledge Base (Offline)',
          diagnostic: 'Unable to connect to backend assistant status endpoint.'
        });
      });
  }, []);

  // Sync session storage
  useEffect(() => {
    try {
      sessionStorage.setItem('tara_assistant_history', JSON.stringify(messages));
    } catch {
      // Ignore sessionStorage quota errors
    }
    chatBottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSend = async (userPrompt?: string) => {
    const textToSend = (userPrompt || prompt).trim();
    if (!textToSend || loading) return;

    const userMsg: Message = {
      id: `usr-${Date.now()}`,
      sender: 'user',
      text: textToSend,
      timestamp: new Date().toLocaleTimeString()
    };

    setMessages((prev) => [...prev, userMsg]);
    if (!userPrompt) setPrompt('');
    setLoading(true);

    try {
      // Forward previous chat turns as conversation history
      const historyPayload = messages.slice(-6).map((m) => ({
        sender: m.sender,
        text: m.text
      }));

      const res = await api.chatAssistant(textToSend, {
        context_type: contextType,
        history: historyPayload
      });

      const botMsg: Message = {
        id: `bot-${Date.now()}`,
        sender: 'assistant',
        text: res.response || 'No response returned by assistant.',
        sourceType: res.source_type,
        references: res.references,
        timestamp: new Date().toLocaleTimeString()
      };
      setMessages((prev) => [...prev, botMsg]);
    } catch (err: any) {
      const errMsg: Message = {
        id: `err-${Date.now()}`,
        sender: 'assistant',
        text: `### Connection Notice\n\nUnable to retrieve assistant response: **${err.message || 'API request failed'}**.\n\nPlease verify that the TARA backend server on port 8000 is running.`,
        sourceType: 'error_notice',
        timestamp: new Date().toLocaleTimeString()
      };
      setMessages((prev) => [...prev, errMsg]);
    } finally {
      setLoading(false);
    }
  };

  const handleResetChat = () => {
    if (confirm('Clear current conversation history?')) {
      setMessages([DEFAULT_WELCOME_MESSAGE]);
      sessionStorage.removeItem('tara_assistant_history');
    }
  };

  const samplePrompts = [
    "Hello, introduce yourself.",
    "Explain what a security assessment is and give an example involving a water treatment plant.",
    "How many assets are registered in my database?",
    "What are the highest-priority security findings?",
    "Explain how to mitigate a replay attack in a water infrastructure system.",
    "Explain the 5 factors in the TARA risk score formula"
  ];

  return (
    <div className="h-[calc(100vh-120px)] flex flex-col space-y-3 pb-2">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-800 shrink-0">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
            <Bot className="text-cyan-400" size={24} />
            <span>TARA AI Cybersecurity Assistant</span>
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Context-grounded operational guidance referencing registered OT assets, live CVEs, and telemetry envelopes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {assistantStatus ? (
            <div
              className={`flex items-center space-x-1.5 px-2.5 py-1 rounded-md text-[11px] font-mono border ${
                assistantStatus.status === 'online'
                  ? 'bg-cyan-950/70 border-cyan-800 text-cyan-300'
                  : assistantStatus.status === 'auth_error'
                  ? 'bg-rose-950/60 border-rose-800 text-rose-300'
                  : assistantStatus.status === 'quota_error'
                  ? 'bg-amber-950/60 border-amber-800 text-amber-300'
                  : assistantStatus.status === 'network_error'
                  ? 'bg-orange-950/60 border-orange-800 text-orange-300'
                  : 'bg-slate-900 border-slate-800 text-slate-400'
              }`}
              title={assistantStatus.diagnostic}
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  assistantStatus.status === 'online'
                    ? 'bg-cyan-400 animate-pulse'
                    : assistantStatus.status === 'auth_error'
                    ? 'bg-rose-500'
                    : assistantStatus.status === 'quota_error'
                    ? 'bg-amber-400 animate-pulse'
                    : assistantStatus.status === 'network_error'
                    ? 'bg-orange-400'
                    : 'bg-slate-500'
                }`}
              />
              <span>{assistantStatus.badge}</span>
            </div>
          ) : (
            <div className="flex items-center space-x-1.5 px-2.5 py-1 rounded-md text-[11px] font-mono border bg-slate-900 border-slate-800 text-slate-400">
              <span className="w-2 h-2 rounded-full bg-slate-500 animate-pulse" />
              <span>Verifying AI Engine...</span>
            </div>
          )}

          <div className="hidden sm:flex items-center space-x-1.5 px-2.5 py-1 rounded-md bg-slate-900 border border-slate-800 text-[10px] text-slate-400 font-mono">
            <Shield size={12} className="text-emerald-400" />
            <span>Read-Only Advisory</span>
          </div>

          <select
            value={contextType}
            onChange={(e) => setContextType(e.target.value)}
            className="px-3 py-1.5 text-xs bg-slate-900 border border-slate-800 rounded-lg text-slate-300 focus:outline-none focus:border-cyan-500"
          >
            <option value="general">Domain: Full Infrastructure</option>
            <option value="water">Domain: Water Infrastructure</option>
            <option value="electricity">Domain: Electricity & Smart Metering</option>
          </select>

          <button
            onClick={handleResetChat}
            title="Reset Chat Session"
            className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-400 hover:text-rose-400 transition"
          >
            <Trash2 size={15} />
          </button>
        </div>
      </div>

      {/* Chat Messages Container */}
      <div className="flex-1 min-h-0 bg-[#0b1220] border border-slate-800/80 rounded-xl p-4 overflow-y-auto space-y-4 shadow-inner">
        {messages.map((m) => {
          const isUser = m.sender === 'user';
          return (
            <div
              key={m.id}
              className={`flex flex-col ${isUser ? 'items-end' : 'items-start'} space-y-1`}
            >
              <div className="flex items-center space-x-2 text-[10px] text-slate-500 font-mono px-1">
                <span>{isUser ? 'Operator' : 'TARA Assistant'}</span>
                <span>•</span>
                <span>{m.timestamp}</span>
              </div>

              <div
                className={`max-w-3xl lg:max-w-4xl p-4 rounded-xl text-xs leading-relaxed break-words overflow-hidden ${
                  isUser
                    ? 'bg-cyan-600 text-white rounded-br-none shadow-md shadow-cyan-600/10'
                    : 'bg-slate-900 border border-slate-800 text-slate-200 rounded-bl-none shadow-md'
                }`}
              >
                {isUser ? (
                  <div className="whitespace-pre-wrap">{m.text}</div>
                ) : (
                  <div className="prose prose-invert prose-xs max-w-none space-y-2">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      components={{
                        h1: ({ node, ...props }) => <h1 className="text-base font-bold text-cyan-300 mt-2 mb-1 border-b border-slate-800 pb-1" {...props} />,
                        h2: ({ node, ...props }) => <h2 className="text-sm font-bold text-cyan-400 mt-2 mb-1" {...props} />,
                        h3: ({ node, ...props }) => <h3 className="text-xs font-bold text-cyan-400 mt-2 mb-1 uppercase tracking-wider" {...props} />,
                        h4: ({ node, ...props }) => <h4 className="text-xs font-semibold text-slate-200 mt-1.5 mb-1" {...props} />,
                        p: ({ node, ...props }) => <p className="mb-2 last:mb-0 leading-relaxed text-slate-200" {...props} />,
                        ul: ({ node, ...props }) => <ul className="list-disc list-inside space-y-1 mb-2 pl-1 text-slate-300" {...props} />,
                        ol: ({ node, ...props }) => <ol className="list-decimal list-inside space-y-1 mb-2 pl-1 text-slate-300" {...props} />,
                        li: ({ node, ...props }) => <li className="leading-relaxed" {...props} />,
                        strong: ({ node, ...props }) => <strong className="font-semibold text-white" {...props} />,
                        em: ({ node, ...props }) => <em className="italic text-slate-300" {...props} />,
                        table: ({ node, ...props }) => (
                          <div className="overflow-x-auto my-2.5 border border-slate-800 rounded-lg">
                            <table className="min-w-full divide-y divide-slate-800 text-left text-[11px]" {...props} />
                          </div>
                        ),
                        thead: ({ node, ...props }) => <thead className="bg-slate-950/80 text-cyan-400 font-semibold" {...props} />,
                        th: ({ node, ...props }) => <th className="px-3 py-1.5" {...props} />,
                        td: ({ node, ...props }) => <td className="px-3 py-1.5 border-t border-slate-800/60" {...props} />,
                        code: ({ node, className, children, ...props }: any) => {
                          const isInline = !className && typeof children === 'string' && !children.includes('\n');
                          return isInline ? (
                            <code className="px-1.5 py-0.5 rounded bg-slate-950 font-mono text-[11px] text-cyan-300 border border-slate-800" {...props}>
                              {children}
                            </code>
                          ) : (
                            <pre className="p-3 my-2 rounded-lg bg-slate-950 border border-slate-800 font-mono text-[11px] text-slate-200 overflow-x-auto">
                              <code {...props}>{children}</code>
                            </pre>
                          );
                        },
                        blockquote: ({ node, ...props }) => (
                          <blockquote className="border-l-2 border-cyan-500 pl-3 my-2 italic text-slate-400 bg-slate-950/40 py-1 rounded-r" {...props} />
                        )
                      }}
                    >
                      {m.text}
                    </ReactMarkdown>
                  </div>
                )}

                {m.sourceType && (
                  <div className="mt-3 pt-2 border-t border-slate-800/80 text-[10px] text-slate-400 flex flex-wrap items-center gap-2">
                    <span className={`px-2 py-0.5 rounded font-mono font-semibold ${
                      m.sourceType === 'llm_live'
                        ? 'bg-cyan-950 text-cyan-300 border border-cyan-800'
                        : m.sourceType === 'error_notice'
                        ? 'bg-rose-950/50 text-rose-300 border border-rose-800'
                        : m.sourceType === 'offline_fallback_auth'
                        ? 'bg-rose-950/40 text-rose-300 border border-rose-800'
                        : m.sourceType === 'offline_fallback_quota'
                        ? 'bg-amber-950/50 text-amber-300 border border-amber-800'
                        : m.sourceType === 'offline_fallback_network'
                        ? 'bg-orange-950/40 text-orange-300 border border-orange-800'
                        : (m.references?.some((r) => r.toLowerCase().includes('notice') || r.toLowerCase().includes('fail') || r.toLowerCase().includes('error'))
                            ? 'bg-amber-950/60 text-amber-300 border border-amber-700'
                            : 'bg-slate-950 text-slate-400 border border-slate-800')
                    }`}>
                      {m.sourceType === 'llm_live'
                        ? (m.references?.some((r) => r.toUpperCase().includes('GEMINI'))
                            ? 'Live Google Gemini AI'
                            : m.references?.some((r) => r.toUpperCase().includes('OPENAI'))
                            ? 'Live OpenAI LLM'
                            : 'Live Generative AI')
                        : m.sourceType === 'error_notice'
                        ? 'Connection Alert'
                        : m.sourceType === 'offline_fallback_auth'
                        ? 'Offline Fallback (Auth Error 401/403)'
                        : m.sourceType === 'offline_fallback_quota'
                        ? 'Offline Fallback (Quota Limit 429)'
                        : m.sourceType === 'offline_fallback_network'
                        ? 'Offline Fallback (Network Error)'
                        : (m.references?.some((r) => r.toLowerCase().includes('notice') || r.toLowerCase().includes('fail') || r.toLowerCase().includes('error'))
                            ? 'Deterministic Fallback (Live AI Notice)'
                            : (assistantStatus?.is_live
                                ? 'Deterministic Knowledge Base'
                                : 'Offline Deterministic Knowledge Base (No API Key)'))}
                    </span>
                    {m.references?.map((ref, idx) => (
                      <span key={idx} className={`truncate max-w-sm ${ref.toLowerCase().includes('notice') ? 'text-amber-400 font-semibold' : 'text-slate-500'}`}>• {ref}</span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {loading && (
          <div className="flex items-center space-x-2 text-xs text-cyan-400 p-2 bg-slate-900/60 rounded-lg border border-slate-800/50 w-fit">
            <Cpu className="animate-pulse" size={16} />
            <span>Analyzing infrastructure database context and synthesizing response...</span>
          </div>
        )}
        <div ref={chatBottomRef} />
      </div>

      {/* Suggested Prompts Carousel */}
      <div className="flex items-center space-x-2 overflow-x-auto pb-1 shrink-0 scrollbar-thin">
        <span className="text-[10px] font-mono text-slate-500 uppercase shrink-0">Sample Queries:</span>
        {samplePrompts.map((p, idx) => (
          <button
            key={idx}
            disabled={loading}
            onClick={() => handleSend(p)}
            className="px-2.5 py-1 rounded-full bg-slate-900 border border-slate-800 text-[11px] text-slate-300 hover:text-cyan-400 hover:border-cyan-500/40 transition shrink-0 disabled:opacity-50"
          >
            {p}
          </button>
        ))}
      </div>

      {/* Input Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleSend();
        }}
        className="flex items-center space-x-2 shrink-0"
      >
        <input
          type="text"
          placeholder="Ask TARA AI about assets, vulnerabilities, risk formula, replay mitigations, or telemetry..."
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          disabled={loading}
          className="flex-1 px-4 py-3 bg-[#0b1220] border border-slate-800 rounded-xl text-xs text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-cyan-500 transition shadow-inner disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={loading || !prompt.trim()}
          className="px-5 py-3 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-bold transition flex items-center space-x-1.5 disabled:opacity-50 shadow-md shadow-cyan-600/20"
        >
          <Send size={14} />
          <span>Send</span>
        </button>
      </form>
    </div>
  );
};
