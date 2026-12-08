import React, { useEffect, useRef, useState } from 'react';
import { Bot, Send, Trash2, Copy, Check, ShieldCheck, Sparkles } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useToast } from '../context/ToastContext';
import { Badge, Button, Card } from '../components/ui';

interface Message {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  mode?: string;
  model_used?: string;
  sources?: string[];
}

function renderMarkdown(md: string) {
  const lines = md.split('\n');
  const elements: React.ReactNode[] = [];
  let i = 0;

  const formatInline = (text: string) => {
    const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
    return parts.map((part, idx) => {
      if (part.startsWith('**') && part.endsWith('**')) {
        return <strong key={idx} className="font-semibold text-slate-900 dark:text-white">{part.slice(2, -2)}</strong>;
      }
      if (part.startsWith('`') && part.endsWith('`')) {
        return <code key={idx} className="px-1 py-0.5 rounded bg-slate-200/70 dark:bg-slate-700 font-mono text-[11px]">{part.slice(1, -1)}</code>;
      }
      if (part.startsWith('*') && part.endsWith('*')) {
        return <em key={idx} className="italic text-slate-500 dark:text-slate-400">{part.slice(1, -1)}</em>;
      }
      return <React.Fragment key={idx}>{part}</React.Fragment>;
    });
  };

  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith('### ')) {
      elements.push(<h3 key={i} className="text-sm font-semibold text-slate-900 dark:text-white mt-1 mb-1.5">{formatInline(line.slice(4))}</h3>);
      i++;
    } else if (line.startsWith('|') && i + 1 < lines.length && lines[i + 1].startsWith('|---')) {
      const headers = line.split('|').filter(Boolean).map((s) => s.trim());
      i += 2;
      const bodyRows: string[][] = [];
      while (i < lines.length && lines[i].startsWith('|')) {
        bodyRows.push(lines[i].split('|').filter(Boolean).map((s) => s.trim()));
        i++;
      }
      elements.push(
        <div key={`tbl-${i}`} className="overflow-x-auto my-2 rounded-lg border border-slate-200 dark:border-slate-700">
          <table className="w-full text-[11px] text-left">
            <thead className="bg-slate-100 dark:bg-slate-800">
              <tr>{headers.map((h, idx) => <th key={idx} className="px-2.5 py-1.5 font-semibold">{h}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-slate-200/70 dark:divide-slate-700">
              {bodyRows.map((row, rIdx) => (
                <tr key={rIdx}>{row.map((cell, cIdx) => <td key={cIdx} className="px-2.5 py-1.5">{formatInline(cell)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    } else if (line.startsWith('- ')) {
      const items: string[] = [];
      while (i < lines.length && lines[i].startsWith('- ')) {
        items.push(lines[i].slice(2));
        i++;
      }
      elements.push(
        <ul key={`ul-${i}`} className="list-disc pl-4 space-y-1 my-1.5">
          {items.map((it, idx) => <li key={idx}>{formatInline(it)}</li>)}
        </ul>
      );
    } else if (line.trim() === '') {
      i++;
    } else {
      elements.push(<p key={i} className="my-1">{formatInline(line)}</p>);
      i++;
    }
  }
  return <div className="space-y-0.5">{elements}</div>;
}

export default function AssistantPage() {
  const { toast } = useToast();
  const [meta, setMeta] = useState<any>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    apiFetch('/api/assistant/suggested-questions').then(setMeta).catch(() => {});
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const ask = async (question: string) => {
    const q = question.trim();
    if (!q || sending) return;
    const userMsg: Message = { id: Date.now(), role: 'user', content: q };
    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setSending(true);
    try {
      const res = await apiFetch('/api/assistant/chat', {
        method: 'POST',
        body: JSON.stringify({
          question: q,
          history: messages.slice(-6).map((m) => ({ role: m.role, content: m.content })),
        }),
      });
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now() + 1,
          role: 'assistant',
          content: res.answer,
          mode: res.mode,
          model_used: res.model_used,
          sources: res.sources,
        },
      ]);
    } catch (e: any) {
      toast('Assistant error', 'error', e.message);
    } finally {
      setSending(false);
    }
  };

  const copyText = (id: number, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  return (
    <div className="space-y-4 h-[calc(100vh-8.5rem)] flex flex-col">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 shrink-0">
        <div>
          <h1 className="text-xl font-semibold tracking-tight flex items-center gap-2">
            AI Payroll Assistant
            <Badge tone={meta?.mode === 'gemini' ? 'indigo' : 'purple'}>
              {meta?.mode === 'gemini' ? 'Gemini API Connected' : 'Local Analytics Assistant'}
            </Badge>
          </h1>
          <p className="text-xs text-slate-500 mt-0.5 flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" />
            Privacy-preserving: only aggregated & anonymised database metrics are used — zero PII sent externally.
          </p>
        </div>
        {messages.length > 0 && (
          <Button size="sm" variant="outline" onClick={() => setMessages([])}>
            <Trash2 className="h-3.5 w-3.5" /> Clear Conversation
          </Button>
        )}
      </div>

      <Card className="flex-1 flex flex-col overflow-hidden">
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center max-w-xl mx-auto space-y-5">
              <div className="h-12 w-12 rounded-2xl bg-indigo-50 dark:bg-indigo-950/60 text-[#6366F1] flex items-center justify-center">
                <Sparkles className="h-6 w-6" />
              </div>
              <div>
                <h2 className="text-base font-semibold">Ask PayLens AI about your payroll</h2>
                <p className="text-xs text-slate-500 mt-1">
                  Retrieves live authorised payroll aggregates, department budgets, anomaly summaries, and ML forecasts.
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full">
                {(meta?.questions || []).map((q: string) => (
                  <button
                    key={q}
                    onClick={() => ask(q)}
                    className="text-left text-xs p-3 rounded-xl border border-slate-200/80 dark:border-slate-800 hover:border-indigo-300 dark:hover:border-indigo-700 hover:bg-indigo-50/40 dark:hover:bg-indigo-950/30 transition-colors cursor-pointer"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div key={m.id} className={`flex gap-3 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                {m.role === 'assistant' && (
                  <div className="h-7 w-7 rounded-lg bg-[#6366F1] text-white flex items-center justify-center shrink-0 mt-0.5">
                    <Bot className="h-4 w-4" />
                  </div>
                )}
                <div
                  className={`max-w-2xl rounded-xl px-4 py-3 text-xs leading-relaxed ${
                    m.role === 'user'
                      ? 'bg-[#6366F1] text-white'
                      : 'bg-slate-50 dark:bg-slate-800/70 border border-slate-200/70 dark:border-slate-700 text-slate-800 dark:text-slate-100'
                  }`}
                >
                  {m.role === 'assistant' ? renderMarkdown(m.content) : <div className="whitespace-pre-wrap">{m.content}</div>}
                  {m.role === 'assistant' && (
                    <div className="mt-3 pt-2 border-t border-slate-200/60 dark:border-slate-700 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-medium text-slate-500">{m.model_used}</span>
                        {m.sources?.map((s) => (
                          <span key={s} className="px-1.5 py-0.5 rounded bg-slate-200/60 dark:bg-slate-700 text-slate-600 dark:text-slate-300 font-mono text-[10px]">
                            {s}
                          </span>
                        ))}
                      </div>
                      <button
                        onClick={() => copyText(m.id, m.content)}
                        className="inline-flex items-center gap-1 hover:text-slate-700 dark:hover:text-slate-200 cursor-pointer"
                      >
                        {copiedId === m.id ? <Check className="h-3.5 w-3.5 text-emerald-500" /> : <Copy className="h-3.5 w-3.5" />}
                        {copiedId === m.id ? 'Copied' : 'Copy'}
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
          {sending && (
            <div className="flex items-center gap-2 text-xs text-slate-400">
              <div className="h-7 w-7 rounded-lg bg-indigo-100 dark:bg-indigo-950 text-[#6366F1] flex items-center justify-center">
                <Bot className="h-4 w-4 animate-pulse" />
              </div>
              <span>Analysing authorised payroll aggregates...</span>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(input);
          }}
          className="p-3.5 border-t border-slate-200/80 dark:border-slate-800 flex items-center gap-2 bg-white dark:bg-slate-900"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about payroll expenses, department variance, anomalies, or forecasts..."
            className="flex-1 px-3.5 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
          />
          <Button type="submit" disabled={sending || !input.trim()}>
            <Send className="h-4 w-4" /> Send
          </Button>
        </form>
      </Card>
    </div>
  );
}
