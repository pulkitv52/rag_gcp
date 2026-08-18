import { FormEvent, useEffect, useRef, useState } from "react";
import { marked } from "marked";
import * as XLSX from "xlsx";
import {
  getConversation,
  getAttachmentBlob,
  getAttachmentPreview,
  listConversationAttachments,
  listUserAttachments,
  listConversations,
  sendChatMessage,
  deleteConversation,
  type ChatMessage,
  type ConversationAttachment,
  type ConversationSummary,
} from "./lib/api";
import { AuthProvider, useAuth } from "./lib/auth";
import { Login } from "./components/Login";
import { Canvas, type Artifact } from "./components/Canvas";
import { MemoryVault } from "./components/MemoryVault";
import AgentProgress, { type AgentStepEvent, type AgentRole } from "./components/AgentProgress";
import { ComposerTools } from "./components/ComposerTools";

type Message = ChatMessage & {
  id: string;
  pending?: boolean;
  agentSteps?: AgentStepEvent[];
  activeAgent?: AgentRole | null;
  dashboardArtifact?: Artifact | null;
};

type DashboardArtifactEvent = AgentStepEvent & {
  eda_stderr?: string;
  eda_exit_code?: number;
  eda_script?: string;
  plot_script?: string;
  ml_script?: string;
};

const welcomeMessage: Message = {
  id: "welcome",
  role: "assistant",
  content: "I'm Atlas. Ask for help with product thinking, system architecture, debugging, or implementation.",
  created_at: new Date().toISOString(),
};

const customRenderer = new marked.Renderer();
customRenderer.code = ({ text, lang }) => {
  const language = lang || "code";
  const encodedCode = encodeURIComponent(text);
  const escapedHtml = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/\"/g, "&quot;")
    .replace(/'/g, "&#039;");

  return `<div class="code-block-wrapper">
    <div class="code-block-header">
      <span>${language}</span>
      <button type="button" class="copy-code-btn" data-code="${encodedCode}">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
          <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
        </svg>
        Copy
      </button>
    </div>
    <pre><code>${escapedHtml}</code></pre>
  </div>`;
};

marked.use({ renderer: customRenderer });

type WorkspaceFile = { id?: string; name: string; dataUrl?: string; previewText?: string; createdAt: string };
function WorkspaceFilePreview({ file }: { file: WorkspaceFile }) {
  const [table, setTable] = useState<string[][]>([]); const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
  useEffect(() => { if (!file.dataUrl || !["csv", "xls", "xlsx"].includes(extension)) { setTable([]); return; } try { const book = XLSX.read(file.dataUrl.split(",")[1], { type: "base64" }); const sheet = book.Sheets[book.SheetNames[0]]; setTable(XLSX.utils.sheet_to_json<unknown[]>(sheet, { header: 1, blankrows: false, raw: false, defval: "" }).map((row) => row.map((cell) => String(cell ?? "")))); } catch { setTable([]); } }, [extension, file.dataUrl]);
  if (extension === "pdf" && file.dataUrl) return <iframe className="workspace-file-frame" title={file.name} src={file.dataUrl} />;
  if (["csv", "xls", "xlsx"].includes(extension)) return table.length ? <div className="workspace-table-wrap"><table><tbody>{table.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>)}</tbody></table></div> : <p>Preview unavailable. Download the file to inspect it.</p>;
  if (extension === "docx" && file.previewText) return <pre className="workspace-document-preview">{file.previewText}</pre>;
  if (file.dataUrl?.startsWith("data:image/")) return <img className="workspace-preview-image" src={file.dataUrl} alt={file.name} />;
  return <p>This document is indexed for chat. Original-file preview is available for newly retained uploads after Cloud Storage is configured.</p>;
}
const SUGGESTION_PROMPTS = [
  {
    title: "System Architecture",
    prompt: "How should I structure a resilient microservices architecture in Google Cloud Platform?",
  },
  {
    title: "Code Optimization",
    prompt: "Write a high-performance TypeScript async queue worker with exponential retries.",
  },
  {
    title: "Debugging & Fixes",
    prompt: "Help me diagnose and resolve an intermittent memory leak in a Node server.",
  },
  {
    title: "RAG & AI Workflows",
    prompt: "Explain how hybrid vector search with BM25 reranking improves RAG retrieval accuracy.",
  },
];

function createDashboardArtifact(event: DashboardArtifactEvent): Artifact {
  return {
    id: `dashboard-${Date.now()}`,
    type: "dashboard",
    title: "Data Science Report & Dashboard",
    content: JSON.stringify({
      eda_logs: event.eda_logs,
      eda_stderr: event.eda_stderr,
      eda_exit_code: event.eda_exit_code,
      eda_script: event.eda_script,
      plot_script: event.plot_script,
      ml_script: event.ml_script,
      visualizations: event.visualizations,
      ml_metrics: event.ml_metrics,
    }),
  };
}


function restoreDashboardArtifact(message: ChatMessage): Artifact | null {
  const artifact = message.dashboard_artifact;
  if (!artifact || artifact.type !== "dashboard") {
    return null;
  }

  return {
    id: artifact.id,
    type: artifact.type,
    title: artifact.title,
    content: artifact.content,
  };
}

function hydrateConversationMessages(messages: ChatMessage[], conversationKey: string): Message[] {
  return messages.map((message, index) => ({
    ...message,
    id: `${conversationKey}-${index}-${message.created_at}`,
    dashboardArtifact: restoreDashboardArtifact(message),
  }));
}

function renderMessageContent(message: Message): string {
  const documentSources = new Map<string, string>();
  for (const citation of message.citations ?? []) {
    if (citation.kind === "document" && citation.excerpt) {
      documentSources.set(citation.label, citation.excerpt);
    }
  }
  const escapeHtml = (value: string) => value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");

  const content = message.content.replace(/\[([^\]]+\.pdf#chunk-\d+(?:,\s*(?:[^,\]]+\.pdf#)?chunk-\d+)*)\]/gi, (match, group) => {
    let activeFile = "";
    const sources = group.split(",").map((part: string) => {
      const value = part.trim();
      const fullMatch = value.match(/^(.+\.pdf)#(chunk-\d+)$/i);
      if (fullMatch) activeFile = fullMatch[1];
      const label = fullMatch ? value : activeFile ? `${activeFile}#${value}` : value;
      const excerpt = documentSources.get(label);
      if (!excerpt) return escapeHtml(value);
      return `<span class="inline-document-citation" tabindex="0"><span>${escapeHtml(value)}</span><span class="inline-document-citation-tooltip">${escapeHtml(excerpt)}</span></span>`;
    });
    return `[${sources.join(", ")}]`;
  });
  return marked.parse(content) as string;
}function findLatestDashboardArtifact(messages: Message[]): Artifact | null {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    const artifact = messages[index]?.dashboardArtifact;
    if (artifact) {
      return artifact;
    }
  }

  return null;
}

function ChatDashboard() {
  const { user, loading, logout } = useAuth();
  const [messages, setMessages] = useState<Message[]>([welcomeMessage]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [isSending, setIsSending] = useState(false);
  const [sidebarConversations, setSidebarConversations] = useState<ConversationSummary[]>([]);
  const [status, setStatus] = useState("Ready");
  const [isLoadingConversation, setIsLoadingConversation] = useState(false);
  const [attachedImage, setAttachedImage] = useState<{ file: File; dataUrl: string } | null>(null);
  const [attachedFile, setAttachedFile] = useState<{ file: File; dataUrl: string } | null>(null);
  const [webSearchEnabled, setWebSearchEnabled] = useState(false);
  const [composerMenuOpen, setComposerMenuOpen] = useState(false);
  const [memoryVaultOpen, setMemoryVaultOpen] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    const saved = localStorage.getItem("atlas_theme");
    return saved === "light" || saved === "dark" ? saved : "light";
  });
  const [lightboxImage, setLightboxImage] = useState<string | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [density, setDensity] = useState<"compact" | "comfortable">("compact");
  const [activeDockTab, setActiveDockTab] = useState<"chat" | "files">("chat");
  const [activeArtifact, setActiveArtifact] = useState<Artifact | null>(null);
  const [canvasMinimized, setCanvasMinimized] = useState(false);
  const [agentTeamEnabled, setAgentTeamEnabled] = useState(false);
  const [documentRagEnabled, setDocumentRagEnabled] = useState(false);
  const [previewFile, setPreviewFile] = useState<WorkspaceFile | null>(null);
  const [workspaceFiles, setWorkspaceFiles] = useState<WorkspaceFile[]>([]);
  const messageEndRef = useRef<HTMLDivElement | null>(null);
  const messageStreamRef = useRef<HTMLElement | null>(null);
  const shouldAutoScrollRef = useRef(true);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("atlas_theme", theme);
  }, [theme]);

  useEffect(() => {
    if (user) {
      void loadConversations();
      void loadWorkspaceFiles();
    } else {
      setSidebarConversations([]);
      setMessages([welcomeMessage]);
      setConversationId(null);
      setWorkspaceFiles([]);
      setActiveArtifact(null);
      setCanvasMinimized(false);
    }
  }, [user]);

  useEffect(() => {
    if (!shouldAutoScrollRef.current) {
      shouldAutoScrollRef.current = true;
      return;
    }

    messageEndRef.current?.scrollIntoView({ block: "end", behavior: isSending ? "smooth" : "auto" });
  }, [isSending, messages]);

  async function loadConversations() {
    try {
      const items = await listConversations();
      setSidebarConversations(items);
    } catch {
      setSidebarConversations([]);
    }
  }

  async function loadWorkspaceFiles() {
    try {
      const attachments = await listUserAttachments();
      setWorkspaceFiles(attachments.map((attachment: ConversationAttachment) => ({ id: attachment.id, name: attachment.original_name, createdAt: attachment.created_at })));
    } catch {
      setWorkspaceFiles([]);
    }
  }

  async function openConversation(nextConversationId: string) {
    shouldAutoScrollRef.current = false;
    setIsLoadingConversation(true);
    setStatus("Loading conversation...");
    setMobileOpen(false);

    try {
      const detail = await getConversation(nextConversationId);
      const hydratedMessages = hydrateConversationMessages(detail.messages, detail.id);
      const latestArtifact = findLatestDashboardArtifact(hydratedMessages);
      setConversationId(detail.id);
      await loadWorkspaceFiles();
      setMessages(hydratedMessages);
      setActiveArtifact(latestArtifact);
      setCanvasMinimized(Boolean(latestArtifact));
      setStatus("Ready");
      requestAnimationFrame(() => {
        messageStreamRef.current?.scrollTo({ top: 0, behavior: "auto" });
      });
    } catch {
      setStatus("Failed to load conversation");
    } finally {
      setIsLoadingConversation(false);
    }
  }

  async function handleDeleteConversation(id: string) {
    try {
      await deleteConversation(id);
      await loadConversations();
      await loadWorkspaceFiles();
      if (conversationId === id) {
        resetConversation();
      }
    } catch {
      alert("Failed to delete conversation");
    }
  }

  function resetConversation() {
    setMessages([welcomeMessage]);
    setConversationId(null);
    setWorkspaceFiles([]);
    setActiveArtifact(null);
    setCanvasMinimized(false);
      setStatus("Ready");
      requestAnimationFrame(() => {
        messageStreamRef.current?.scrollTo({ top: 0, behavior: "auto" });
      });
    setMobileOpen(false);
  }

  function toggleTheme() {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  }

  function handlePromptSelect(promptText: string) {
    setInput(promptText);
    textareaRef.current?.focus();
  }

  function handleStreamClick(event: React.MouseEvent<HTMLElement>) {
    const target = event.target as HTMLElement;
    const citationLink = target.closest('a[href^="#citation-"]') as HTMLAnchorElement | null;
    if (citationLink) {
      event.preventDefault();
      const source = document.querySelector(citationLink.getAttribute("href") ?? "") as HTMLDetailsElement | null;
      if (source) {
        source.open = true;
        source.scrollIntoView({ behavior: "smooth", block: "center" });
      }
      return;
    }

    const copyBtn = target.closest(".copy-code-btn") as HTMLButtonElement | null;
    if (!copyBtn) return;

    const encodedCode = copyBtn.getAttribute("data-code");
    if (!encodedCode) return;

    const decodedCode = decodeURIComponent(encodedCode);
    navigator.clipboard.writeText(decodedCode);
    const originalHtml = copyBtn.innerHTML;
    copyBtn.innerHTML = `<span>Copied!</span>`;
    setTimeout(() => {
      copyBtn.innerHTML = originalHtml;
    }, 2000);
  }

  async function attachWorkspaceFile(file: WorkspaceFile) {
    if (!file.id) return;
    try {
      const blob = await getAttachmentBlob(file.id);
      const uploadedFile = new File([blob], file.name, { type: blob.type || "application/octet-stream" });
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = () => reject(new Error("Unable to attach workspace file"));
        reader.readAsDataURL(blob);
      });
      setAttachedFile({ file: uploadedFile, dataUrl });
      setAttachedImage(null);
      setStatus(`Attached ${file.name}`);
      textareaRef.current?.focus();
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Failed to attach workspace file");
    }
  }

  function handleComposerDrop(event: React.DragEvent<HTMLFormElement>) {
    event.preventDefault();
    const attachmentId = event.dataTransfer.getData("application/x-atlas-attachment");
    const file = workspaceFiles.find((item) => item.id === attachmentId);
    if (file) void attachWorkspaceFile(file);
  }
  async function openWorkspaceFile(file: WorkspaceFile) {
    try {
      if (file.dataUrl || !file.id) {
        setPreviewFile(file);
        return;
      }
      const [blob, previewText] = await Promise.all([getAttachmentBlob(file.id), getAttachmentPreview(file.id)]);
      if (/\.pdf$/i.test(file.name)) {
        setPreviewFile({ ...file, dataUrl: URL.createObjectURL(blob), previewText });
        return;
      }
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = () => reject(new Error("Unable to preview file"));
        reader.readAsDataURL(blob);
      });
      setPreviewFile({ ...file, dataUrl, previewText });
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Failed to load file");
    }
  }
  function closeWorkspacePreview() {
    if (previewFile?.dataUrl?.startsWith("blob:")) URL.revokeObjectURL(previewFile.dataUrl);
    setPreviewFile(null);
  }
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = input.trim();
    if ((!trimmed && !attachedImage && !attachedFile) || isSending || isLoadingConversation) {
      return;
    }

    const currentImage = attachedImage;
    const currentFile = attachedFile;
    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: "user",
      content: trimmed,
      created_at: new Date().toISOString(),
      image_base64: currentImage?.dataUrl,
      file_base64: currentFile?.dataUrl,
      file_name: currentFile?.file.name,
    };

    const assistantPlaceholderId = crypto.randomUUID();
    const assistantPlaceholder: Message = {
      id: assistantPlaceholderId,
      role: "assistant",
      content: "",
      created_at: new Date().toISOString(),
      pending: true,
    };

    setMessages((current) => [...current, userMessage, assistantPlaceholder]);
    setInput("");
    setAttachedImage(null);
    setAttachedFile(null);
    setIsSending(true);
    setStatus("Streaming response...");

    try {
      let latestReply = "";
      const rawFileBase64 = currentFile?.dataUrl ? currentFile.dataUrl.split(",")[1] : undefined;
      const result = await sendChatMessage(
        conversationId,
        trimmed,
        currentImage?.dataUrl,
        (delta, rawEvent) => {
          if (rawEvent) {
            try {
              const parsedEvent = JSON.parse(rawEvent) as AgentStepEvent;
              if (
                parsedEvent.type === "agent_start" ||
                parsedEvent.type === "agent_step" ||
                parsedEvent.type === "agent_done"
              ) {
                const dashboardArtifact =
                  parsedEvent.type === "agent_done" &&
                  (parsedEvent.eda_logs || parsedEvent.visualizations || parsedEvent.ml_metrics)
                    ? createDashboardArtifact(parsedEvent as DashboardArtifactEvent)
                    : null;

                setMessages((current) =>
                  current.map((message) =>
                    message.id === assistantPlaceholderId
                      ? {
                          ...message,
                          agentSteps: [...(message.agentSteps ?? []), parsedEvent],
                          activeAgent:
                            parsedEvent.type !== "agent_done" ? (parsedEvent.agent as AgentRole) : null,
                          dashboardArtifact: dashboardArtifact ?? message.dashboardArtifact,
                        }
                      : message,
                  ),
                );

                if (dashboardArtifact) {
                  setActiveArtifact(dashboardArtifact);
                  setCanvasMinimized(false);
                }
                return;
              }
            } catch {
              // fall through to normal text delta handling
            }
          }

          latestReply += delta;
          setMessages((current) =>
            current.map((message) =>
              message.id === assistantPlaceholderId
                ? { ...message, content: latestReply, pending: true }
                : message,
            ),
          );
        },
        agentTeamEnabled,
        webSearchEnabled,
        rawFileBase64,
        currentFile?.file.name,
        documentRagEnabled,
      );

      setConversationId(result.conversationId);
      await loadWorkspaceFiles();
      setMessages((current) =>
        current.map((message) =>
          message.id === assistantPlaceholderId
            ? { ...message, content: result.reply, citations: result.citations, pending: false }
            : message,
        ),
      );
      setStatus("Ready");
      await loadConversations();
    } catch (error) {
      const reason = error instanceof Error ? error.message : "Something went wrong";
      setStatus(reason);
      setMessages((current) =>
        current.map((message) =>
          message.id === assistantPlaceholderId
            ? { ...message, content: reason, pending: false }
            : message,
        ),
      );
    } finally {
      setIsSending(false);
    }
  }
  if (loading) {
    return <div className="auth-loading-screen">Loading Atlas...</div>;
  }

  if (!user) {
    return <Login />;
  }

  const activeConversation = sidebarConversations.find((conversation) => conversation.id === conversationId) ?? null;
  const activeConversationLabel = activeConversation?.title || (conversationId ? `Chat #${conversationId.slice(0, 8)}` : "New analysis");
  const isInitialState = messages.length <= 1;
  const workspaceVisible = Boolean(activeArtifact && !canvasMinimized);

  return (
    <div className={`atlas-app-shell ${theme === "dark" ? "theme-dark" : "theme-light"} ${density}-mode`}>
      {mobileOpen && <div className="mobile-overlay" onClick={() => setMobileOpen(false)} />}      {previewFile && <div className="workspace-preview-overlay" onClick={closeWorkspacePreview}><section className="workspace-preview-modal" onClick={(event) => event.stopPropagation()}><header><h3>{previewFile.name}</h3><button type="button" onClick={closeWorkspacePreview}>Close</button></header><WorkspaceFilePreview file={previewFile} />{previewFile.dataUrl && <a className="atlas-inline-action" href={previewFile.dataUrl} download={previewFile.name}>Download original</a>}</section></div>}

      <div className={`atlas-app-frame ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
        <nav className="atlas-dock">
          <div className="atlas-dock-logo" onClick={resetConversation} title="Atlas Studio">A</div>
          <div className="atlas-dock-menu">
            <button
              type="button"
              className={`atlas-dock-btn ${activeDockTab === "chat" && !sidebarCollapsed ? "active" : ""}`}
              onClick={() => {
                setActiveDockTab("chat");
                setSidebarCollapsed(false);
              }}
              title="AI Assistant Chat"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
              </svg>
            </button>
            <button
              type="button"
              className={`atlas-dock-btn ${activeDockTab === "files" && !sidebarCollapsed ? "active" : ""}`}
              onClick={() => {
                setActiveDockTab("files");
                setSidebarCollapsed(false);
              }}
              title="File Explorer"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path>
              </svg>
            </button>
            <button
              type="button"
              className="atlas-dock-btn"
              onClick={() => setMemoryVaultOpen(true)}
              title="Memory Vault"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <ellipse cx="12" cy="5" rx="9" ry="3"></ellipse>
                <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"></path>
                <path d="M3 12c0 1.66 4 3 9 3s9-1.34 9-3"></path>
              </svg>
            </button>
          </div>
          <div className="atlas-dock-footer">
            <button
              type="button"
              className="atlas-dock-btn"
              onClick={toggleTheme}
              title="Toggle Light/Dark Theme"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>
              </svg>
            </button>
            <div className="atlas-dock-avatar" title={`${user?.username ?? ""} (PV)`}>
              {user?.username?.[0]?.toUpperCase() ?? "U"}
            </div>
          </div>
        </nav>

        <aside className={`atlas-sidebar ${mobileOpen ? "open" : ""} ${sidebarCollapsed ? "collapsed" : ""}`}>
          <div className="atlas-sidebar-top">
            <button type="button" className="atlas-primary-button" onClick={resetConversation}>
              + New analysis
            </button>
          </div>

          {activeDockTab === "files" ? (
            <div className="atlas-sidebar-section">
              <div className="atlas-section-header">
                <span className="atlas-side-label">Workspace Files</span>
              </div>
              <div className="workspace-file-list">
                {workspaceFiles.length === 0 ? <p className="atlas-empty-copy">Uploaded files will appear here.</p> : null}
                {workspaceFiles.map((file, index) => (
                  <button key={file.id ?? `${file.name}-${index}`} type="button" draggable={Boolean(file.id)} onDragStart={(event) => { if (file.id) event.dataTransfer.setData("application/x-atlas-attachment", file.id); }} className="workspace-file-item" onClick={() => void openWorkspaceFile(file)}>
                    <span>{/\.pdf$/i.test(file.name) ? "PDF" : /\.docx$/i.test(file.name) ? "DOCX" : /\.csv$/i.test(file.name) ? "CSV" : /\.(xlsx|xls)$/i.test(file.name) ? "XLSX" : "FILE"}</span><strong title={file.name}>{file.name}</strong><small>{new Date(file.createdAt).toLocaleDateString()}</small>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="atlas-sidebar-section">
              <div className="atlas-section-header">
                <span className="atlas-side-label">Recent work</span>
                <button type="button" className="atlas-text-button" onClick={() => void loadConversations()}>
                  Refresh
                </button>
              </div>
              <div className="atlas-conversation-list">
                {sidebarConversations.length === 0 ? <p className="atlas-empty-copy">No recent conversations yet.</p> : null}
                {sidebarConversations.map((conversation) => (
                  <div
                    key={conversation.id}
                    className={`atlas-conversation ${conversation.id === conversationId ? "active" : ""}`}
                    onClick={() => void openConversation(conversation.id)}
                  >
                    <div className="atlas-conversation-copy">
                      <strong>{conversation.title || "Untitled chat"}</strong>
                      <span>{formatConversationMeta(conversation.updated_at, conversation.message_count)}</span>
                    </div>
                    <button
                      type="button"
                      className="atlas-conversation-delete"
                      onClick={(clickEvent) => {
                        clickEvent.stopPropagation();
                        void handleDeleteConversation(conversation.id);
                      }}
                      title="Delete chat"
                    >
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <polyline points="3 6 5 6 21 6"></polyline>
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                      </svg>
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="atlas-sidebar-footer">
            <button type="button" className="atlas-secondary-button" onClick={logout}>
              Log out
            </button>
          </div>
        </aside>

        <main className="atlas-main">
          <header className="atlas-topbar">
            <div>
              <button
                type="button"
                className="atlas-sidebar-toggle-trigger"
                onClick={() => setSidebarCollapsed((prev) => !prev)}
                title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
                  <line x1="9" y1="3" x2="9" y2="21" />
                </svg>
              </button>
              <div className="atlas-breadcrumbs">
                <span className="atlas-breadcrumb-segment">Atlas Studio</span>
                <span className="atlas-breadcrumb-separator">/</span>
                <span className="atlas-breadcrumb-segment">analysis</span>
                <span className="atlas-breadcrumb-separator">/</span>
                <span className="atlas-breadcrumb-segment active">{activeConversationLabel}</span>
              </div>
            </div>
            <div className="atlas-top-actions">
              <button
                type="button"
                className="atlas-outline-button"
                onClick={() => setDensity((prev) => (prev === "compact" ? "comfortable" : "compact"))}
                title="Toggle visual spacing density"
              >
                Density: {density === "compact" ? "Compact" : "Comfortable"}
              </button>
              <button
                type="button"
                className="atlas-outline-button"
                onClick={() => {
                  if (activeArtifact) {
                    setCanvasMinimized((prev) => !prev);
                  }
                }}
                disabled={!activeArtifact}
              >
                {workspaceVisible ? "Hide workspace" : "Open workspace"}
              </button>
              <span className={`atlas-status ${isSending ? "streaming" : ""}`}>{status}</span>
            </div>
          </header>

          <section className={`atlas-workspace ${workspaceVisible ? "" : "collapsed"}`}>
            <article className="atlas-card atlas-chat-card">
              <div className="atlas-card-head">
                <div>
                  <span className="atlas-card-title">Atlas Assistant</span>
                  <p className="atlas-card-subtitle">Chat, inspect outputs, and orchestrate tools from one thread.</p>
                </div>
                <span className={`atlas-status ${isSending ? "streaming" : ""}`}>{status}</span>
              </div>

              <section ref={messageStreamRef} className="atlas-messages" onClick={handleStreamClick} aria-live="polite">
                {isInitialState && (
                  <div className="atlas-welcome">
                    <div className="atlas-welcome-mark">A</div>
                    <h3>How can Atlas assist you today?</h3>
                    <p>Ask technical questions, draft cloud infrastructure, analyze datasets, or orchestrate a specialist agent team.</p>
                    <div className="atlas-suggestion-grid">
                      {SUGGESTION_PROMPTS.map((item, index) => (
                        <div key={index} className="atlas-suggestion-card" onClick={() => handlePromptSelect(item.prompt)}>
                          <div className="atlas-suggestion-title">{item.title}</div>
                          <p>{item.prompt}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {!isInitialState &&
                  messages.map((message) => (
                    <article key={message.id} className={`atlas-message ${message.role}`}>
                      <div className="atlas-message-label">
                        <span>{message.role === "user" ? "You" : "Atlas"}</span>
                        <time>{formatTime(message.created_at)}</time>
                      </div>
                      {message.image_base64 && (
                        <div className="message-image-container">
                          <img
                            src={message.image_base64}
                            alt="Attached content"
                            className="message-image clickable"
                            onClick={() => setLightboxImage(message.image_base64 ?? null)}
                          />
                        </div>
                      )}
                      <div className={`atlas-bubble ${message.pending ? "pending" : ""}`}>
                        {message.agentSteps && message.agentSteps.length > 0 && (
                          <AgentProgress steps={message.agentSteps} activeAgent={message.activeAgent ?? null} />
                        )}
                        {message.pending && !message.content ? (
                          <div className="typing-indicator">
                            <div className="typing-dot" />
                            <div className="typing-dot" />
                            <div className="typing-dot" />
                          </div>
                        ) : (
                          <div
                            dangerouslySetInnerHTML={{
                              __html: message.content ? renderMessageContent(message) : "",
                            }}
                          />
                        )}
                        {message.citations?.some((citation) => citation.kind === "web") && (
                          <div className="atlas-citations" aria-label="Sources">
                            <span className="atlas-citations-label">Sources</span>
                            {(message.citations ?? []).filter((citation) => citation.kind === "web" && citation.url).map((citation, index) => (
                              <a key={`${citation.label}-${index}`} className="atlas-citation" href={citation.url} target="_blank" rel="noopener noreferrer" title={citation.excerpt || citation.url}>
                                {citation.label}
                              </a>
                            ))}
                          </div>
                        )}
                        {message.dashboardArtifact && (
                          <button
                            type="button"
                            className="atlas-inline-action"
                            onClick={() => {
                              setActiveArtifact(message.dashboardArtifact ?? null);
                              setCanvasMinimized(false);
                            }}
                          >
                            Open Data Science workspace
                          </button>
                        )}
                      </div>
                    </article>
                  ))}
                <div ref={messageEndRef} />
              </section>

              <form className="atlas-composer" onSubmit={handleSubmit} onDragOver={(event) => event.preventDefault()} onDrop={handleComposerDrop}>
                {attachedImage && (
                  <div className="composer-image-preview">
                    <img
                      src={attachedImage.dataUrl}
                      alt="Upload preview"
                      className="clickable"
                      onClick={() => setLightboxImage(attachedImage.dataUrl)}
                    />
                    <span className="preview-file-name" title={attachedImage.file.name}>
                      {attachedImage.file.name}
                    </span>
                    <button type="button" className="remove-preview-btn" onClick={() => setAttachedImage(null)} title="Remove image">
                      x
                    </button>
                  </div>
                )}
                {attachedFile && (
                  <div className="composer-file-preview">
                    <div className="file-preview-icon">
                      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                        <polyline points="14 2 14 8 20 8" />
                      </svg>
                    </div>
                    <span className="preview-file-name" title={attachedFile.file.name}>
                      {attachedFile.file.name}
                    </span>
                    <button type="button" className="remove-preview-btn" onClick={() => setAttachedFile(null)} title="Remove file">
                      x
                    </button>
                  </div>
                )}

                <div className="composer-capsule">
                  <textarea
                    ref={textareaRef}
                    value={input}
                    onChange={(changeEvent) => setInput(changeEvent.target.value)}
                    onKeyDown={(keyEvent) => {
                      if (keyEvent.key === "Enter" && !keyEvent.shiftKey) {
                        keyEvent.preventDefault();
                        keyEvent.currentTarget.form?.requestSubmit();
                      }
                    }}
                    placeholder="Ask Atlas anything..."
                    rows={1}
                  />

                  <div className="composer-actions-row">
                    <div className="composer-actions-left">
                      <ComposerTools
                        open={composerMenuOpen}
                        onOpenChange={setComposerMenuOpen}
                        onAttach={() => {
                          setComposerMenuOpen(false);
                          fileInputRef.current?.click();
                        }}
                        webSearchEnabled={webSearchEnabled}
                        onWebSearchChange={setWebSearchEnabled}
                        agentTeamEnabled={agentTeamEnabled}
                        onAgentTeamChange={setAgentTeamEnabled}
                        documentRagEnabled={documentRagEnabled}
                        onDocumentRagChange={(enabled) => {
                          setDocumentRagEnabled(enabled);
                          if (enabled) setAgentTeamEnabled(false);
                        }}
                      />
                      <input
                        type="file"
                        accept=".png,.jpg,.jpeg,.gif,.webp,.csv,.xlsx,.xls,.pdf,.docx"
                        ref={fileInputRef}
                        style={{ display: "none" }}
                        onChange={(changeEvent) => {
                          const file = changeEvent.target.files?.[0];
                          if (file) {
                            const isImage = file.type.startsWith("image/") || /\.(png|jpe?g|gif|webp)$/i.test(file.name);
                            const isDataset = /\.(csv|xlsx|xls)$/i.test(file.name);
                            const isDocument = /\.(pdf|docx)$/i.test(file.name);
                            if (!isImage && !isDataset && !isDocument) {
                              alert("Please select a valid image, dataset, PDF, or DOCX file.");
                              changeEvent.target.value = "";
                              return;
                            }
                            const reader = new FileReader();
                            reader.onload = (loadEvent) => {
                              const dataUrl = loadEvent.target?.result as string;
                              if (!dataUrl) return;
                              if (isImage) {
                                setAttachedImage({ file, dataUrl });
                                setAttachedFile(null);
                              } else {
                                setAttachedFile({ file, dataUrl });
                                setAttachedImage(null);
                                if (isDocument) setDocumentRagEnabled(true);
                              }
                            };
                            reader.readAsDataURL(file);
                          }
                          changeEvent.target.value = "";
                        }}
                      />
                    </div>
                    <div className="composer-actions-right">
                      <button type="button" className="composer-action-btn mic-btn composer-voice-btn" title="Voice input is coming soon" disabled>
                        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
                          <path d="M19 10v2a7 7 0 0 1-14 0v-2M12 19v4M8 23h8" />
                        </svg>
                      </button>

                      <button
                        type="submit"
                        className="composer-send-circle"
                        disabled={isSending || (!input.trim() && !attachedImage && !attachedFile) || isLoadingConversation}
                        title="Send message"
                      >
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                          <line x1="12" y1="19" x2="12" y2="5"></line>
                          <polyline points="5 12 12 5 19 12"></polyline>
                        </svg>
                      </button>
                    </div>
                  </div>
                </div>
                <p className="composer-hint">Atlas can make mistakes. Verify important info.</p>
              </form>
            </article>

            {workspaceVisible && activeArtifact ? (
              <article className="atlas-card atlas-analysis-card">
                <div className="atlas-analysis-shell">
                  <Canvas
                    artifact={activeArtifact}
                    onClose={() => setCanvasMinimized(true)}
                    onImageClick={setLightboxImage}
                  />
                </div>
              </article>
            ) : null}
          </section>
        </main>
      </div>

      {activeArtifact && canvasMinimized && (
        <div className="canvas-restore-bar">
          <button type="button" className="restore-action-btn" onClick={() => setCanvasMinimized(false)} title="Expand Analytical Dashboard">
            <span>Open Dashboard</span>
          </button>
          <button type="button" className="restore-close-btn" onClick={() => setActiveArtifact(null)} title="Discard current dashboard">
            x
          </button>
        </div>
      )}

      {lightboxImage && (
        <div className="lightbox-overlay" onClick={() => setLightboxImage(null)}>
          <div className="lightbox-content" onClick={(clickEvent) => clickEvent.stopPropagation()}>
            <img src={lightboxImage} alt="Large preview" />
            <button type="button" className="lightbox-close" onClick={() => setLightboxImage(null)}>
              &times;
            </button>
          </div>
        </div>
      )}

      <MemoryVault isOpen={memoryVaultOpen} onClose={() => setMemoryVaultOpen(false)} />
    </div>
  );
}

function App() {
  return (
    <AuthProvider>
      <ChatDashboard />
    </AuthProvider>
  );
}

function formatTime(isoTimestamp: string): string {
  const date = new Date(isoTimestamp);
  return new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

function formatConversationMeta(updatedAt: string, messageCount: number): string {
  const date = new Date(updatedAt);
  const dateLabel = new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
  }).format(date);
  return `${messageCount} msgs Â· ${dateLabel}`;
}

export default App;





