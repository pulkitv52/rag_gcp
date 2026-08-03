import { FormEvent, useEffect, useRef, useState } from "react";
import { marked } from "marked";
import {
  getConversation,
  listConversations,
  sendChatMessage,
  deleteConversation,
  type ChatMessage,
  type ConversationSummary,
} from "./lib/api";
import { AuthProvider, useAuth } from "./lib/auth";
import { Login } from "./components/Login";

type Message = ChatMessage & { id: string; pending?: boolean };

const welcomeMessage: Message = {
  id: "welcome",
  role: "assistant",
  content: "I'm Atlas. Ask for help with product thinking, system architecture, debugging, or implementation.",
  created_at: new Date().toISOString(),
};

// Configure marked with custom code block renderer
const customRenderer = new marked.Renderer();
customRenderer.code = ({ text, lang }) => {
  const language = lang || "code";
  const encodedCode = encodeURIComponent(text);
  const escapedHtml = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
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

const SUGGESTION_PROMPTS = [
  {
    title: "System Architecture",
    icon: "⚡",
    prompt: "How should I structure a resilient microservices architecture in Google Cloud Platform?",
  },
  {
    title: "Code Optimization",
    icon: "🚀",
    prompt: "Write a high-performance TypeScript async queue worker with exponential retries.",
  },
  {
    title: "Debugging & Fixes",
    icon: "🔍",
    prompt: "Help me diagnose and resolve an intermittent memory leak in a Node server.",
  },
  {
    title: "RAG & AI Workflows",
    icon: "🧠",
    prompt: "Explain how hybrid vector search with BM25 reranking improves RAG retrieval accuracy.",
  },
];

function ChatDashboard() {
  const { user, loading, logout } = useAuth();
  const [messages, setMessages] = useState<Message[]>([welcomeMessage]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [isSending, setIsSending] = useState(false);
  const [sidebarConversations, setSidebarConversations] = useState<ConversationSummary[]>([]);
  const [status, setStatus] = useState("Ready");
  const [isLoadingConversation, setIsLoadingConversation] = useState(false);
  const messageEndRef = useRef<HTMLDivElement | null>(null);
  const [attachedImage, setAttachedImage] = useState<{ file: File; dataUrl: string } | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const [lightboxImage, setLightboxImage] = useState<string | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (user) {
      void loadConversations();
    } else {
      setSidebarConversations([]);
      setMessages([welcomeMessage]);
      setConversationId(null);
    }
  }, [user]);

  async function handleDeleteConversation(id: string) {
    try {
      await deleteConversation(id);
      await loadConversations();
      if (conversationId === id) {
        resetConversation();
      }
    } catch {
      alert("Failed to delete conversation");
    }
  }

  useEffect(() => {
    messageEndRef.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [messages]);

  async function loadConversations() {
    try {
      const items = await listConversations();
      setSidebarConversations(items);
    } catch {
      setSidebarConversations([]);
    }
  }

  async function openConversation(nextConversationId: string) {
    setIsLoadingConversation(true);
    setStatus("Loading conversation...");
    setMobileOpen(false);

    try {
      const detail = await getConversation(nextConversationId);
      setConversationId(detail.id);
      setMessages(
        detail.messages.map((message, index) => ({
          ...message,
          id: `${detail.id}-${index}-${message.created_at}`,
        })),
      );
      setStatus("Ready");
    } catch {
      setStatus("Failed to load conversation");
    } finally {
      setIsLoadingConversation(false);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = input.trim();
    if ((!trimmed && !attachedImage) || isSending || isLoadingConversation) {
      return;
    }

    const currentImage = attachedImage;
    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: "user",
      content: trimmed,
      created_at: new Date().toISOString(),
      image_base64: currentImage?.dataUrl,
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
    setIsSending(true);
    setStatus("Streaming response...");

    try {
      let latestReply = "";
      const result = await sendChatMessage(conversationId, trimmed, currentImage?.dataUrl, (delta) => {
        latestReply += delta;
        setMessages((current) =>
          current.map((message) =>
            message.id === assistantPlaceholderId
              ? { ...message, content: latestReply, pending: true }
              : message,
          ),
        );
      });

      setConversationId(result.conversationId);
      setMessages((current) =>
        current.map((message) =>
          message.id === assistantPlaceholderId
            ? { ...message, content: result.reply, pending: false }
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
            ? {
                ...message,
                content: reason,
                pending: false,
              }
            : message,
        ),
      );
    } finally {
      setIsSending(false);
    }
  }

  function resetConversation() {
    setMessages([welcomeMessage]);
    setConversationId(null);
    setStatus("Ready");
    setMobileOpen(false);
  }

  function handlePromptSelect(promptText: string) {
    setInput(promptText);
    textareaRef.current?.focus();
  }

  // Code Copy Event Handler
  function handleStreamClick(e: React.MouseEvent<HTMLElement>) {
    const target = e.target as HTMLElement;
    const copyBtn = target.closest(".copy-code-btn") as HTMLButtonElement | null;
    if (copyBtn) {
      const encodedCode = copyBtn.getAttribute("data-code");
      if (encodedCode) {
        const decodedCode = decodeURIComponent(encodedCode);
        navigator.clipboard.writeText(decodedCode);
        const originalHtml = copyBtn.innerHTML;
        copyBtn.innerHTML = `<span>Copied!</span>`;
        setTimeout(() => {
          copyBtn.innerHTML = originalHtml;
        }, 2000);
      }
    }
  }

  const activeConversationLabel = conversationId
    ? `Chat #${conversationId.slice(0, 8)}`
    : "New Chat Session";

  if (loading) {
    return (
      <div className="login-container">
        <p className="muted">Loading workspace...</p>
      </div>
    );
  }

  if (!user) {
    return <Login />;
  }

  const isInitialState = messages.length <= 1;

  return (
    <div className="app-shell">
      {mobileOpen && (
        <div className="mobile-overlay" onClick={() => setMobileOpen(false)} />
      )}

      <aside className={`sidebar ${mobileOpen ? "open" : ""}`}>
        <div className="sidebar-top">
          <div className="brand">
            <div className="brand-badge">A</div>
            <div>
              <p className="sidebar-label">AI Assistant</p>
              <h1>Atlas</h1>
            </div>
          </div>
          <button type="button" className="new-chat-button" onClick={resetConversation}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
              <line x1="12" y1="5" x2="12" y2="19"></line>
              <line x1="5" y1="12" x2="19" y2="12"></line>
            </svg>
            New Chat
          </button>
        </div>

        <div className="sidebar-section">
          <div className="section-header">
            <h2>Recent Chats</h2>
            <button type="button" className="ghost-button" onClick={() => void loadConversations()}>
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21.5 2v6h-6M2.5 22v-6h6M2 11.5a10 10 0 0 1 18.8-4.3M22 12.5a10 10 0 0 1-18.8 4.2" />
              </svg>
              Refresh
            </button>
          </div>
          <div className="conversation-list">
            {sidebarConversations.length === 0 ? (
              <p className="muted" style={{ padding: "10px", fontSize: "0.82rem" }}>
                No recent conversations.
              </p>
            ) : null}
            {sidebarConversations.map((conversation) => (
              <div
                key={conversation.id}
                className={`conversation-item ${conversation.id === conversationId ? "active" : ""}`}
                onClick={() => void openConversation(conversation.id)}
              >
                <div className="conversation-info">
                  <strong>{conversation.title || "Untitled Chat"}</strong>
                  <span>{formatConversationMeta(conversation.updated_at, conversation.message_count)}</span>
                </div>
                <button
                  type="button"
                  className="conv-delete-btn"
                  onClick={(e) => {
                    e.stopPropagation();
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

        <div className="sidebar-user">
          <div className="user-info">
            <div className="avatar-wrapper">
              <div className="user-avatar">{user.username[0].toUpperCase()}</div>
              <div className="user-status-dot" title="Online" />
            </div>
            <strong>{user.username}</strong>
          </div>
          <button type="button" className="logout-button" onClick={logout}>
            Log out
          </button>
        </div>
      </aside>

      <main className="chat-panel">
        <header className="chat-header">
          <div className="chat-header-left">
            <button
              type="button"
              className="mobile-toggle-btn"
              onClick={() => setMobileOpen(!mobileOpen)}
              aria-label="Toggle menu"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="3" y1="12" x2="21" y2="12"></line>
                <line x1="3" y1="6" x2="21" y2="6"></line>
                <line x1="3" y1="18" x2="21" y2="18"></line>
              </svg>
            </button>
            <div className="chat-title-wrap">
              <h2>{activeConversationLabel}</h2>
              <p className="muted">Powered by LiteLLM &amp; NVIDIA AI Acceleration</p>
            </div>
          </div>
          <div className="chat-meta">
            <span className={`status-pill ${isSending ? "streaming" : ""}`}>
              <span className="status-dot" />
              {status}
            </span>
          </div>
        </header>

        <section className="message-stream" onClick={handleStreamClick} aria-live="polite">
          {isInitialState && (
            <div className="welcome-hero">
              <div className="welcome-badge-icon">
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M12 2a10 10 0 1 0 10 10H12V2z"></path>
                  <path d="M12 12L2.5 7.5"></path>
                  <path d="M12 12v10"></path>
                </svg>
              </div>
              <h2>How can Atlas assist you today?</h2>
              <p>
                Ask technical questions, draft cloud infrastructure code, analyze errors, or explore system designs.
              </p>
              <div className="suggestion-chips-grid">
                {SUGGESTION_PROMPTS.map((item, idx) => (
                  <div
                    key={idx}
                    className="suggestion-card"
                    onClick={() => handlePromptSelect(item.prompt)}
                  >
                    <div className="suggestion-card-header">
                      <span>{item.icon}</span>
                      <span>{item.title}</span>
                    </div>
                    <p>{item.prompt}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {!isInitialState &&
            messages.map((message) => (
              <article key={message.id} className={`message-row ${message.role}`}>
                <div className="message-inner">
                  <div className="message-meta">
                    <span className="message-author">{message.role === "user" ? "You" : "Atlas"}</span>
                    <span className="message-time">{formatTime(message.created_at)}</span>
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
                  <div className={`message-bubble ${message.pending ? "pending" : ""}`}>
                    {message.pending && !message.content ? (
                      <div className="typing-indicator">
                        <div className="typing-dot" />
                        <div className="typing-dot" />
                        <div className="typing-dot" />
                      </div>
                    ) : (
                      <div
                        dangerouslySetInnerHTML={{
                          __html: message.content ? (marked.parse(message.content) as string) : "",
                        }}
                      />
                    )}
                  </div>
                </div>
              </article>
            ))}
          <div ref={messageEndRef} />
        </section>

        <form className="composer" onSubmit={handleSubmit}>
          {attachedImage && (
            <div className="composer-image-preview">
              <img
                src={attachedImage.dataUrl}
                alt="Upload preview"
                className="clickable"
                onClick={() => setLightboxImage(attachedImage.dataUrl)}
              />
              <button
                type="button"
                className="remove-preview-btn"
                onClick={() => setAttachedImage(null)}
                title="Remove image"
              >
                ×
              </button>
            </div>
          )}
          <div className="composer-shell">
            <button
              type="button"
              className="attach-btn"
              onClick={() => fileInputRef.current?.click()}
              title="Attach image"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
              </svg>
            </button>
            <input
              type="file"
              accept="image/*"
              ref={fileInputRef}
              style={{ display: "none" }}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) {
                  const reader = new FileReader();
                  reader.onload = (event) => {
                    const dataUrl = event.target?.result as string;
                    setAttachedImage({ file, dataUrl });
                  };
                  reader.readAsDataURL(file);
                }
                e.target.value = "";
              }}
            />
            <textarea
              ref={textareaRef}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  event.currentTarget.form?.requestSubmit();
                }
              }}
              placeholder="Ask Atlas anything..."
              rows={1}
            />
            <button
              type="submit"
              className="send-btn"
              disabled={isSending || (!input.trim() && !attachedImage) || isLoadingConversation}
            >
              <span>{isSending ? "Thinking..." : "Send"}</span>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <line x1="22" y1="2" x2="11" y2="13"></line>
                <polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>
              </svg>
            </button>
          </div>
          <p className="composer-hint">Press Enter to send. Use Shift+Enter for a new line.</p>
        </form>
      </main>

      {lightboxImage && (
        <div className="lightbox-overlay" onClick={() => setLightboxImage(null)}>
          <div className="lightbox-content" onClick={(e) => e.stopPropagation()}>
            <img src={lightboxImage} alt="Large preview" />
            <button
              type="button"
              className="lightbox-close"
              onClick={() => setLightboxImage(null)}
            >
              &times;
            </button>
          </div>
        </div>
      )}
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
  return `${messageCount} msgs · ${dateLabel}`;
}

export default App;
