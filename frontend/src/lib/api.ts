export interface AppHealthResponse {
  status: "ok";
  app_name: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface DatabaseHealthResponse {
  status: "ok" | "degraded" | "unavailable";
  connected: boolean;
  pgvector_enabled: boolean;
  detail: string | null;
  timestamp: string;
}

export type AnalysisStatus =
  | "pending"
  | "cloning"
  | "parsing"
  | "indexing"
  | "ready"
  | "failed";

export interface RepositorySummary {
  id: string;
  owner: string;
  name: string;
  full_name: string;
  url: string;
  description: string | null;
  default_branch: string;
  analyzed_commit_sha: string | null;
  analysis_status: AnalysisStatus;
  error_message: string | null;
  primary_language: string | null;
  total_files: number;
  total_size_bytes: number;
  last_analyzed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RepositoryDetail extends RepositorySummary {
  language_breakdown: Record<string, number>;
  ignored_files_count: number;
}

export interface RepositoryListResponse {
  items: RepositorySummary[];
  total: number;
}

export interface RepositoryFile {
  id: string;
  file_path: string;
  file_name: string;
  extension: string | null;
  language: string | null;
  size_bytes: number;
  line_count: number;
  content_hash: string | null;
  is_ignored: boolean;
  ignore_reason: string | null;
}

export interface RepositoryFileListResponse {
  items: RepositoryFile[];
  total: number;
}

export interface RepositoryFileContent {
  file_path: string;
  language: string | null;
  line_count: number;
  size_bytes: number;
  content: string;
}

export interface CodeSymbol {
  id: string;
  file_id: string;
  file_path: string;
  parent_symbol_id: string | null;
  symbol_type: string;
  name: string;
  qualified_name: string;
  start_line: number;
  end_line: number;
  signature: string | null;
  docstring: string | null;
  is_exported: boolean;
  metadata_json: Record<string, unknown> | null;
}

export interface SymbolListResponse {
  items: CodeSymbol[];
  total: number;
  counts_by_type: Record<string, number>;
}

export interface CodeRelationship {
  id: string;
  source_symbol_id: string;
  target_symbol_id: string;
  source_qualified_name: string;
  target_qualified_name: string;
  source_name: string;
  target_name: string;
  relationship_type: string;
  confidence_level: "statically_confirmed" | "inferred";
  is_async: boolean;
  call_site_file_path: string | null;
  call_site_line: number | null;
  metadata_json: Record<string, unknown> | null;
}

export interface SymbolDetailResponse {
  symbol: CodeSymbol;
  incoming_relationships: CodeRelationship[];
  outgoing_relationships: CodeRelationship[];
}

export interface GraphStats {
  total_symbols: number;
  total_relationships: number;
  symbols_by_type: Record<string, number>;
  relationships_by_type: Record<string, number>;
  relationships_by_confidence: Record<string, number>;
}

export interface CodeKnowledgeGraphResponse {
  repository_id: string;
  analyzed_commit_sha: string | null;
  nodes: CodeSymbol[];
  edges: CodeRelationship[];
  stats: GraphStats;
}

export interface TreeSymbol {
  id: string;
  name: string;
  qualified_name: string;
  symbol_type: string;
  start_line: number;
  end_line: number;
  signature: string | null;
  is_async: boolean;
  children: TreeSymbol[];
}

export interface RepositoryTreeNode {
  node_type: "folder" | "file";
  name: string;
  path: string;
  file_id: string | null;
  language: string | null;
  line_count: number | null;
  children: RepositoryTreeNode[];
  symbols: TreeSymbol[];
}

export interface RepositoryTreeResponse {
  repository_id: string;
  items: RepositoryTreeNode[];
}

export interface ArchitectureModule {
  module_key: string;
  label: string;
  role: string;
  file_count: number;
  symbol_count: number;
  languages: Record<string, number>;
  file_paths: string[];
  incoming_edge_count: number;
  outgoing_edge_count: number;
}

export interface ArchitectureEdge {
  source_module: string;
  target_module: string;
  edge_count: number;
  relationship_types: string[];
  confirmed_count: number;
  inferred_count: number;
}

export interface ArchitectureOverviewResponse {
  repository_id: string;
  modules: ArchitectureModule[];
  edges: ArchitectureEdge[];
}

export interface ExecutionFlowNode {
  symbol: CodeSymbol;
  depth: number;
  is_root: boolean;
  is_shared_callee: boolean;
  incoming_count_in_flow: number;
  outgoing_count_in_flow: number;
}

export interface ExecutionFlowEdge {
  id: string;
  source_symbol_id: string;
  target_symbol_id: string;
  relationship_type: string;
  confidence_level: "statically_confirmed" | "inferred";
  is_async: boolean;
  supports_return_flow: boolean;
  call_site_file_path: string | null;
  call_site_line: number | null;
}

export interface ExecutionFlowStep {
  step_index: number;
  direction: "request" | "response";
  edge_id: string;
  source_symbol_id: string;
  target_symbol_id: string;
  active_symbol_id: string;
  source_name: string;
  target_name: string;
  relationship_type: string;
  confidence_level: "statically_confirmed" | "inferred";
  is_async: boolean;
  supports_return_flow: boolean;
  file_path: string | null;
  line_number: number | null;
  label: string;
}

export interface ExecutionFlowResponse {
  repository_id: string;
  root_symbol: CodeSymbol;
  nodes: ExecutionFlowNode[];
  edges: ExecutionFlowEdge[];
  steps: ExecutionFlowStep[];
  incoming_callers: ExecutionFlowEdge[];
}

export interface RagStatusResponse {
  repository_id: string;
  indexed_chunks: number;
  embedding_model: string;
  groq_configured: boolean;
  gemini_fallback_configured: boolean;
  ready: boolean;
}

export interface CitationItem {
  file_path: string;
  start_line: number;
  end_line: number;
  symbol_name: string | null;
  reason: string | null;
}

export interface RetrievedSnippet {
  file_path: string;
  symbol_qualified_name: string | null;
  chunk_type: string;
  start_line: number;
  end_line: number;
  content: string;
  score: number;
  retrieval_sources: string[];
}

export interface ChatSessionSummary {
  id: string;
  repository_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessageItem {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  citations: CitationItem[] | null;
  created_at: string;
}

export interface ChatSessionDetailResponse {
  session: ChatSessionSummary;
  messages: ChatMessageItem[];
}

export interface ChatTurnResponse {
  user_message: ChatMessageItem;
  assistant_message: ChatMessageItem;
  retrieved_snippets: RetrievedSnippet[];
  model: string;
}

export interface GuidelineDoc {
  file_path: string;
  doc_type: string;
  title: string;
  excerpt: string;
  line_count: number;
}

export interface ModuleResponsibility {
  module_key: string;
  role: string;
  file_count: number;
  symbol_count: number;
  key_files: string[];
}

export interface StarterEntryPoint {
  symbol_id: string;
  name: string;
  qualified_name: string;
  symbol_type: string;
  file_path: string;
  start_line: number;
  end_line: number;
  signature: string | null;
}

export interface ContributionOverviewResponse {
  repository_id: string;
  has_contributing_guide: boolean;
  guideline_docs: GuidelineDoc[];
  reference_commands: string[];
  module_responsibilities: ModuleResponsibility[];
  starter_entry_points: StarterEntryPoint[];
  test_files: string[];
}

export interface MatchedSymbol {
  symbol_id: string;
  name: string;
  symbol_type: string;
  start_line: number;
  end_line: number;
}

export interface RelevantFile {
  file_id: string;
  file_path: string;
  language: string | null;
  line_count: number;
  relevance_score: number;
  reasons: string[];
  matched_symbols: MatchedSymbol[];
}

export interface AffectedDependency {
  direction: "incoming_dependent" | "outgoing_dependency";
  source_file_path: string;
  target_file_path: string;
  source_symbol_name: string;
  target_symbol_name: string;
  relationship_type: string;
  confidence_level: "statically_confirmed" | "inferred";
  is_async: boolean;
  call_site_line: number | null;
}

export interface RelatedTest {
  file_path: string;
  line_count: number;
  confidence_level: "statically_confirmed" | "inferred";
  match_reason: string;
}

export interface ContributionTaskAnalysisResponse {
  repository_id: string;
  task_description: string;
  relevant_files: RelevantFile[];
  affected_dependencies: AffectedDependency[];
  related_tests: RelatedTest[];
  guidance_summary: string;
  suggested_steps: string[];
  model_used: string | null;
}

export interface ComplexityHotspot {
  symbol_id: string;
  file_id: string;
  file_path: string;
  name: string;
  qualified_name: string;
  symbol_type: string;
  start_line: number;
  end_line: number;
  line_span: number;
  branch_count: number;
  outgoing_calls: number;
  incoming_callers: number;
  complexity_score: number;
  severity: "high" | "medium" | "low";
  recommendation: string;
}

export interface CouplingSmell {
  smell_type: "circular_import" | "high_fan_out" | "high_fan_in";
  severity: "high" | "medium" | "low";
  confidence_level: "statically_confirmed" | "inferred";
  title: string;
  description: string;
  involved_files: string[];
  recommendation: string;
}

export interface DeadCodeCandidate {
  symbol_id: string;
  file_path: string;
  name: string;
  qualified_name: string;
  symbol_type: string;
  start_line: number;
  end_line: number;
  line_span: number;
  confidence_level: string;
  caveat: string;
}

export interface CodeQualityOverviewResponse {
  repository_id: string;
  quality_score: number;
  grade: "A" | "B" | "C" | "D" | "F";
  analyzed_code_files: number;
  total_symbols_evaluated: number;
  docstring_coverage_pct: number;
  circular_import_count: number;
  high_complexity_count: number;
  dead_code_candidate_count: number;
  complexity_hotspots: ComplexityHotspot[];
  coupling_smells: CouplingSmell[];
  dead_code_candidates: DeadCodeCandidate[];
  top_recommendations: string[];
}

export interface RefactorPlanResponse {
  repository_id: string;
  target_file_path: string;
  target_symbol_name: string | null;
  start_line: number;
  end_line: number;
  line_span: number;
  branch_count: number;
  incoming_callers: string[];
  outgoing_dependencies: string[];
  summary: string;
  refactor_steps: string[];
  risk_notes: string[];
  model_used: string | null;
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

async function requestJson<T>(
  path: string,
  init?: RequestInit
): Promise<{ ok: boolean; status: number; data: T }> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });

  if (response.status === 204) {
    return { ok: response.ok, status: response.status, data: undefined as T };
  }

  const data = (await response.json()) as T & { detail?: string };
  if (!response.ok && path !== "/api/v1/health/db") {
    throw new Error(data.detail || `Request failed with status ${response.status}`);
  }
  return { ok: response.ok, status: response.status, data };
}

export async function getApiHealth(): Promise<AppHealthResponse> {
  const result = await requestJson<AppHealthResponse>("/api/v1/health");
  return result.data;
}

export async function getDatabaseHealth(): Promise<DatabaseHealthResponse> {
  const result = await requestJson<DatabaseHealthResponse>("/api/v1/health/db");
  return result.data;
}

export async function listRepositories(): Promise<RepositoryListResponse> {
  const result = await requestJson<RepositoryListResponse>("/api/v1/repositories");
  return result.data;
}

export async function submitRepository(url: string): Promise<RepositorySummary> {
  const result = await requestJson<RepositorySummary>("/api/v1/repositories", {
    method: "POST",
    body: JSON.stringify({ url }),
  });
  return result.data;
}

export async function getRepository(repoId: string): Promise<RepositoryDetail> {
  const result = await requestJson<RepositoryDetail>(`/api/v1/repositories/${repoId}`);
  return result.data;
}

export async function reanalyzeRepository(repoId: string): Promise<RepositorySummary> {
  const result = await requestJson<RepositorySummary>(
    `/api/v1/repositories/${repoId}/reanalyze`,
    { method: "POST" }
  );
  return result.data;
}

export async function deleteRepository(repoId: string): Promise<void> {
  await requestJson<void>(`/api/v1/repositories/${repoId}`, { method: "DELETE" });
}

export async function listRepositoryFiles(
  repoId: string,
  options?: { includeIgnored?: boolean; language?: string | null; search?: string }
): Promise<RepositoryFileListResponse> {
  const params = new URLSearchParams();
  if (options?.includeIgnored) {
    params.set("include_ignored", "true");
  }
  if (options?.language) {
    params.set("language", options.language);
  }
  if (options?.search?.trim()) {
    params.set("search", options.search.trim());
  }
  const qs = params.toString();
  const path = `/api/v1/repositories/${repoId}/files${qs ? `?${qs}` : ""}`;
  const result = await requestJson<RepositoryFileListResponse>(path);
  return result.data;
}

export async function getRepositoryFileContent(
  repoId: string,
  filePath: string
): Promise<RepositoryFileContent> {
  const params = new URLSearchParams({ path: filePath });
  const result = await requestJson<RepositoryFileContent>(
    `/api/v1/repositories/${repoId}/files/content?${params.toString()}`
  );
  return result.data;
}

export async function triggerStaticAnalysis(repoId: string): Promise<RepositorySummary> {
  const result = await requestJson<RepositorySummary>(
    `/api/v1/repositories/${repoId}/analyze`,
    { method: "POST" }
  );
  return result.data;
}

export async function listRepositorySymbols(
  repoId: string,
  options?: { filePath?: string; symbolType?: string | null; search?: string }
): Promise<SymbolListResponse> {
  const params = new URLSearchParams();
  if (options?.filePath) params.set("file_path", options.filePath);
  if (options?.symbolType) params.set("symbol_type", options.symbolType);
  if (options?.search?.trim()) params.set("search", options.search.trim());
  const qs = params.toString();
  const result = await requestJson<SymbolListResponse>(
    `/api/v1/repositories/${repoId}/symbols${qs ? `?${qs}` : ""}`
  );
  return result.data;
}

export async function getSymbolDetail(
  repoId: string,
  symbolId: string
): Promise<SymbolDetailResponse> {
  const result = await requestJson<SymbolDetailResponse>(
    `/api/v1/repositories/${repoId}/symbols/${symbolId}`
  );
  return result.data;
}

export async function getRepositoryGraph(
  repoId: string,
  options?: { relationshipType?: string; confidenceLevel?: string }
): Promise<CodeKnowledgeGraphResponse> {
  const params = new URLSearchParams();
  if (options?.relationshipType) params.set("relationship_type", options.relationshipType);
  if (options?.confidenceLevel) params.set("confidence_level", options.confidenceLevel);
  const qs = params.toString();
  const result = await requestJson<CodeKnowledgeGraphResponse>(
    `/api/v1/repositories/${repoId}/graph${qs ? `?${qs}` : ""}`
  );
  return result.data;
}

export async function getRepositoryTree(repoId: string): Promise<RepositoryTreeResponse> {
  const result = await requestJson<RepositoryTreeResponse>(
    `/api/v1/repositories/${repoId}/tree`
  );
  return result.data;
}

export async function getRepositoryArchitecture(
  repoId: string
): Promise<ArchitectureOverviewResponse> {
  const result = await requestJson<ArchitectureOverviewResponse>(
    `/api/v1/repositories/${repoId}/architecture`
  );
  return result.data;
}

export async function getSymbolExecutionFlow(
  repoId: string,
  symbolId: string,
  maxDepth = 5
): Promise<ExecutionFlowResponse> {
  const params = new URLSearchParams({
    symbol_id: symbolId,
    max_depth: String(maxDepth),
  });
  const result = await requestJson<ExecutionFlowResponse>(
    `/api/v1/repositories/${repoId}/execution-flow?${params.toString()}`
  );
  return result.data;
}

export async function triggerRagIndexing(repoId: string): Promise<RepositorySummary> {
  const result = await requestJson<RepositorySummary>(
    `/api/v1/repositories/${repoId}/index-rag`,
    { method: "POST" }
  );
  return result.data;
}

export async function getRagStatus(repoId: string): Promise<RagStatusResponse> {
  const result = await requestJson<RagStatusResponse>(
    `/api/v1/repositories/${repoId}/rag-status`
  );
  return result.data;
}

export async function listChatSessions(
  repoId: string
): Promise<{ items: ChatSessionSummary[]; total: number }> {
  const result = await requestJson<{ items: ChatSessionSummary[]; total: number }>(
    `/api/v1/repositories/${repoId}/chat/sessions`
  );
  return result.data;
}

export async function createChatSession(
  repoId: string,
  title?: string
): Promise<ChatSessionSummary> {
  const result = await requestJson<ChatSessionSummary>(
    `/api/v1/repositories/${repoId}/chat/sessions`,
    {
      method: "POST",
      body: JSON.stringify({ title: title ?? null }),
    }
  );
  return result.data;
}

export async function getChatSessionDetail(
  repoId: string,
  sessionId: string
): Promise<ChatSessionDetailResponse> {
  const result = await requestJson<ChatSessionDetailResponse>(
    `/api/v1/repositories/${repoId}/chat/sessions/${sessionId}`
  );
  return result.data;
}

export async function deleteChatSession(repoId: string, sessionId: string): Promise<void> {
  await requestJson<void>(`/api/v1/repositories/${repoId}/chat/sessions/${sessionId}`, {
    method: "DELETE",
  });
}

export async function sendChatMessage(
  repoId: string,
  sessionId: string,
  question: string
): Promise<ChatTurnResponse> {
  const result = await requestJson<ChatTurnResponse>(
    `/api/v1/repositories/${repoId}/chat/sessions/${sessionId}/messages`,
    {
      method: "POST",
      body: JSON.stringify({ question }),
    }
  );
  return result.data;
}

export async function getContributionOverview(
  repoId: string
): Promise<ContributionOverviewResponse> {
  const result = await requestJson<ContributionOverviewResponse>(
    `/api/v1/repositories/${repoId}/contribution/overview`
  );
  return result.data;
}

export async function analyzeContributionTask(
  repoId: string,
  taskDescription: string,
  issueTitle?: string
): Promise<ContributionTaskAnalysisResponse> {
  const result = await requestJson<ContributionTaskAnalysisResponse>(
    `/api/v1/repositories/${repoId}/contribution/analyze-task`,
    {
      method: "POST",
      body: JSON.stringify({
        task_description: taskDescription,
        issue_title: issueTitle?.trim() || null,
      }),
    }
  );
  return result.data;
}

export async function getRepositoryQualityOverview(
  repoId: string
): Promise<CodeQualityOverviewResponse> {
  const result = await requestJson<CodeQualityOverviewResponse>(
    `/api/v1/repositories/${repoId}/quality/overview`
  );
  return result.data;
}

export async function generateRefactorPlan(
  repoId: string,
  options: { symbolId?: string; filePath?: string; goal?: string }
): Promise<RefactorPlanResponse> {
  const result = await requestJson<RefactorPlanResponse>(
    `/api/v1/repositories/${repoId}/quality/refactor-plan`,
    {
      method: "POST",
      body: JSON.stringify({
        symbol_id: options.symbolId ?? null,
        file_path: options.filePath?.trim() || null,
        goal: options.goal?.trim() || null,
      }),
    }
  );
  return result.data;
}
