import { type FormEvent, useCallback, useEffect, useState } from "react";
import {
  Database,
  ExternalLink,
  Loader2,
  MessageSquareCode,
  MessageSquarePlus,
  Send,
  Sparkles,
  Trash2,
} from "lucide-react";

import type { ExplorerTarget } from "@/components/explorer/CodeExplorerView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import {
  type ChatMessageItem,
  type ChatSessionSummary,
  type RagStatusResponse,
  type RepositorySummary,
  type RetrievedSnippet,
  createChatSession,
  deleteChatSession,
  getChatSessionDetail,
  getRagStatus,
  getRepository,
  listChatSessions,
  sendChatMessage,
  triggerRagIndexing,
} from "@/lib/api";

interface CodebaseChatViewProps {
  repoId: string | null;
  onOpenCodeExplorer: (target: ExplorerTarget) => void;
  onRepositoryUpdated?: (repo: RepositorySummary) => void;
}

const EXAMPLE_QUESTIONS = [
  "How does authentication work in this project?",
  "Explain the main request lifecycle.",
  "Which files handle API endpoints or routing?",
  "How are components and modules connected?",
];

export function CodebaseChatView({
  repoId,
  onOpenCodeExplorer,
}: CodebaseChatViewProps) {
  const [ragStatus, setRagStatus] = useState<RagStatusResponse | null>(null);
  const [repoStatus, setRepoStatus] = useState<string | null>(null);
  const [indexing, setIndexing] = useState(false);

  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [latestSnippets, setLatestSnippets] = useState<RetrievedSnippet[]>([]);

  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    if (!repoId) {
      setRagStatus(null);
      setSessions([]);
      setActiveSessionId(null);
      setMessages([]);
      return;
    }

    try {
      const [statusResp, sessionsResp, repoResp] = await Promise.all([
        getRagStatus(repoId),
        listChatSessions(repoId),
        getRepository(repoId),
      ]);
      setRagStatus(statusResp);
      setRepoStatus(repoResp.analysis_status);
      setIndexing(repoResp.analysis_status === "indexing");
      setSessions(sessionsResp.items);
      setActiveSessionId((prev) => {
        if (prev && sessionsResp.items.some((s) => s.id === prev)) return prev;
        return sessionsResp.items[0]?.id ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load chat workspace");
    }
  }, [repoId]);

  useEffect(() => {
    setLatestSnippets([]);
    setError(null);
    void loadWorkspace();
  }, [loadWorkspace]);

  useEffect(() => {
    if (!repoId || !activeSessionId) {
      setMessages([]);
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const detail = await getChatSessionDetail(repoId, activeSessionId);
        if (!cancelled) setMessages(detail.messages);
      } catch {
        if (!cancelled) setMessages([]);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [repoId, activeSessionId]);

  useEffect(() => {
    if (!indexing || !repoId) return;
    const timer = window.setInterval(() => {
      void loadWorkspace();
    }, 2000);
    return () => window.clearInterval(timer);
  }, [indexing, repoId, loadWorkspace]);

  const handleIndexRag = async () => {
    if (!repoId) return;
    setError(null);
    setIndexing(true);
    try {
      await triggerRagIndexing(repoId);
      await loadWorkspace();
    } catch (err) {
      setIndexing(false);
      setError(err instanceof Error ? err.message : "Failed to start RAG indexing");
    }
  };

  const handleNewSession = async () => {
    if (!repoId) return;
    setError(null);
    try {
      const created = await createChatSession(repoId);
      setSessions((prev) => [created, ...prev]);
      setActiveSessionId(created.id);
      setMessages([]);
      setLatestSnippets([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create chat session");
    }
  };

  const handleDeleteSession = async (sessionId: string) => {
    if (!repoId) return;
    try {
      await deleteChatSession(repoId, sessionId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      if (activeSessionId === sessionId) {
        setActiveSessionId(null);
        setMessages([]);
        setLatestSnippets([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete session");
    }
  };

  const submitQuestion = async (text: string) => {
    const trimmed = text.trim();
    if (!repoId || !trimmed) return;

    setSending(true);
    setError(null);

    try {
      let sessionId = activeSessionId;
      if (!sessionId) {
        const created = await createChatSession(repoId);
        setSessions((prev) => [created, ...prev]);
        setActiveSessionId(created.id);
        sessionId = created.id;
      }

      const turn = await sendChatMessage(repoId, sessionId, trimmed);
      setQuestion("");
      setMessages((prev) => [...prev, turn.user_message, turn.assistant_message]);
      setLatestSnippets(turn.retrieved_snippets);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate answer");
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    void submitQuestion(question);
  };

  if (!repoId) {
    return (
      <EmptyState
        icon={MessageSquareCode}
        title="No Repository Selected"
        description="Ingest or select a repository to build its local pgvector + FTS hybrid index and ask evidence-grounded questions."
      />
    );
  }

  return (
    <div className="grid gap-5 lg:grid-cols-12">
      <div className="space-y-4 lg:col-span-4">
        <Card>
          <CardHeader className="py-3">
            <div className="flex items-center justify-between gap-2">
              <CardTitle className="flex items-center gap-2 text-xs uppercase tracking-wider text-zinc-300">
                <Database className="h-3.5 w-3.5 text-blue-400" />
                Hybrid RAG Index
              </CardTitle>
              {ragStatus?.ready ? (
                <Badge variant="success">Indexed</Badge>
              ) : (
                <Badge variant="warning">Not Indexed</Badge>
              )}
            </div>
            <CardDescription className="font-mono text-[11px]">
              {ragStatus?.embedding_model ?? "jinaai/jina-embeddings-v2-base-code"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-zinc-400">Indexed Chunks (pgvector + FTS)</span>
              <span className="font-mono font-semibold text-zinc-100">
                {ragStatus?.indexed_chunks ?? 0}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-zinc-400">Groq LLM</span>
              <Badge variant={ragStatus?.groq_configured ? "success" : "warning"}>
                {ragStatus?.groq_configured ? "Configured" : "GROQ_API_KEY Missing"}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-zinc-400">Google AI Studio Fallback</span>
              <Badge variant={ragStatus?.gemini_fallback_configured ? "success" : "default"}>
                {ragStatus?.gemini_fallback_configured ? "Ready" : "Not Set"}
              </Badge>
            </div>
            <Button
              size="sm"
              variant={ragStatus?.ready ? "outline" : "primary"}
              className="w-full"
              disabled={indexing || repoStatus === "cloning" || repoStatus === "parsing"}
              onClick={() => void handleIndexRag()}
            >
              {indexing ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Indexing Chunks &amp; Embeddings...
                </>
              ) : ragStatus?.ready ? (
                "Re-index Repository for RAG"
              ) : (
                "Index Repository for RAG"
              )}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="py-3">
            <div className="flex items-center justify-between">
              <CardTitle className="text-xs uppercase tracking-wider text-zinc-400">
                Conversations ({sessions.length})
              </CardTitle>
              <Button size="sm" variant="ghost" onClick={() => void handleNewSession()}>
                <MessageSquarePlus className="h-3.5 w-3.5" />
                New
              </Button>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <div className="max-h-72 divide-y divide-zinc-800/70 overflow-y-auto">
              {sessions.length === 0 ? (
                <p className="p-4 text-center text-xs text-zinc-500">
                  No chat sessions yet. Ask a question to start one.
                </p>
              ) : (
                sessions.map((session) => (
                  <div
                    key={session.id}
                    className={`flex items-center justify-between gap-2 px-3 py-2.5 text-xs ${
                      session.id === activeSessionId
                        ? "bg-blue-500/10 text-blue-200"
                        : "text-zinc-300 hover:bg-zinc-900"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setActiveSessionId(session.id)}
                      className="min-w-0 flex-1 truncate text-left font-medium"
                    >
                      {session.title}
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDeleteSession(session.id)}
                      className="text-zinc-500 hover:text-red-400"
                      title="Delete conversation"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="space-y-4 lg:col-span-8">
        <Card className="flex min-h-[68vh] flex-col">
          <CardHeader className="py-3">
            <CardTitle className="flex items-center gap-2 text-sm">
              <Sparkles className="h-4 w-4 text-blue-400" />
              Evidence-Grounded Codebase Chat
            </CardTitle>
            <CardDescription>
              Hybrid retrieval (pgvector + PostgreSQL FTS + code graph) with verifiable file &amp;
              line citations
            </CardDescription>
          </CardHeader>

          <CardContent className="flex flex-1 flex-col justify-between gap-4">
            <div className="flex-1 space-y-4 overflow-y-auto pr-1">
              {messages.length === 0 ? (
                <div className="space-y-4 py-8">
                  <p className="text-center text-xs text-zinc-400">
                    Ask a question about this repository. Answers only cite verified source files
                    and line ranges.
                  </p>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {EXAMPLE_QUESTIONS.map((sample) => (
                      <button
                        key={sample}
                        type="button"
                        disabled={!ragStatus?.ready || sending}
                        onClick={() => void submitQuestion(sample)}
                        className="rounded-md border border-zinc-800 bg-zinc-950 p-3 text-left text-xs text-zinc-300 hover:border-blue-500/40 hover:bg-zinc-900 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {sample}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={
                      msg.role === "user"
                        ? "ml-8 rounded-lg border border-blue-500/30 bg-blue-500/10 p-3 text-xs text-zinc-100"
                        : "mr-4 space-y-3 rounded-lg border border-zinc-800 bg-zinc-950 p-4 text-xs text-zinc-200"
                    }
                  >
                    <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-zinc-500">
                      {msg.role === "user" ? "You" : "RepoLens Assistant"}
                    </div>
                    <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>

                    {msg.citations && msg.citations.length > 0 && (
                      <div className="space-y-1.5 border-t border-zinc-800/80 pt-2.5">
                        <p className="font-mono text-[10px] uppercase tracking-wider text-zinc-500">
                          Source Citations (click to open in Code Explorer)
                        </p>
                        <div className="flex flex-wrap gap-1.5">
                          {msg.citations.map((cit, idx) => (
                            <button
                              key={`${cit.file_path}-${cit.start_line}-${idx}`}
                              type="button"
                              onClick={() =>
                                onOpenCodeExplorer({
                                  filePath: cit.file_path,
                                  startLine: cit.start_line,
                                  endLine: cit.end_line,
                                })
                              }
                              title={cit.reason ?? undefined}
                              className="inline-flex items-center gap-1.5 rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 font-mono text-[11px] text-emerald-300 hover:bg-emerald-500/20"
                            >
                              <span>
                                {cit.file_path}:L{cit.start_line}-L{cit.end_line}
                              </span>
                              <ExternalLink className="h-3 w-3" />
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>

            {error && (
              <p className="rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 font-mono text-xs text-red-400">
                {error}
              </p>
            )}

            <form onSubmit={handleSubmit} className="flex gap-2">
              <Input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder={
                  ragStatus?.ready
                    ? "Ask about architecture, flows, functions, or files..."
                    : "Index this repository for RAG first..."
                }
                disabled={sending}
                className="text-xs"
              />
              <Button
                type="submit"
                variant="primary"
                disabled={sending || !question.trim()}
                className="shrink-0"
              >
                {sending ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Send className="h-3.5 w-3.5" />
                )}
                Ask
              </Button>
            </form>
          </CardContent>
        </Card>

        {latestSnippets.length > 0 && (
          <Card>
            <CardHeader className="py-3">
              <CardTitle className="text-xs uppercase tracking-wider text-zinc-400">
                Retrieved Evidence Snippets ({latestSnippets.length})
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {latestSnippets.map((snip, idx) => (
                <div
                  key={`${snip.file_path}-${snip.start_line}-${idx}`}
                  className="rounded border border-zinc-800 bg-zinc-950 p-2.5"
                >
                  <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        onOpenCodeExplorer({
                          filePath: snip.file_path,
                          startLine: snip.start_line,
                          endLine: snip.end_line,
                        })
                      }
                      className="font-mono text-[11px] text-blue-400 hover:underline"
                    >
                      {snip.file_path}:L{snip.start_line}-L{snip.end_line}
                    </button>
                    <div className="flex items-center gap-1">
                      {snip.retrieval_sources.map((src) => (
                        <Badge key={src} variant="default" className="font-mono text-[9px]">
                          {src}
                        </Badge>
                      ))}
                    </div>
                  </div>
                  <pre className="max-h-28 overflow-auto font-mono text-[11px] text-zinc-400">
                    {snip.content}
                  </pre>
                </div>
              ))}
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
