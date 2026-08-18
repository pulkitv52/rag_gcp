import { getAuth } from "firebase/auth";
import { app } from "./firebase";

function getApiBaseUrl(): string {
  const envUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "");
  if (typeof window !== "undefined" && window.location.hostname !== "localhost" && window.location.hostname !== "127.0.0.1") {
    if (envUrl && envUrl.startsWith("https://")) return envUrl;
    return "https://rag-backend-272318884094.us-central1.run.app";
  }
  return envUrl || "http://localhost:8000";
}

export const API_BASE_URL = getApiBaseUrl();

const auth = getAuth(app);

export type PersistedDashboardArtifact = {
  id: string;
  type: "dashboard";
  title: string;
  content: string;
};

export type Citation = {
  kind: "web" | "document";
  label: string;
  url?: string;
  excerpt?: string;
  document_id?: string;
  file_name?: string;
  chunk_index?: number;
};

export type ChatMessage = {
  role: "system" | "user" | "assistant";
  content: string;
  created_at: string;
  image_base64?: string;
  file_base64?: string;
  file_name?: string;
  dashboard_artifact?: PersistedDashboardArtifact;
  citations?: Citation[];
};

export type ChatResponse = {
  conversation_id: string;
  assistant_message: ChatMessage;
  messages: ChatMessage[];
};

export type ConversationSummary = {
  id: string;
  title: string;
  message_count: number;
  updated_at: string;
};

export type ConversationDetail = ConversationSummary & {
  messages: ChatMessage[];
};

export type ConversationAttachment = {
  id: string;
  original_name: string;
  content_type: string;
  size_bytes: number;
  upload_status: string;
  created_at: string;
};

async function getAuthHeaders(): Promise<Record<string, string>> {
  const currentUser = auth.currentUser;
  let token: string | null = null;
  if (currentUser) {
    try {
      token = await currentUser.getIdToken();
      if (token) localStorage.setItem("token", token);
    } catch {
      token = localStorage.getItem("token");
    }
  } else {
    token = localStorage.getItem("token");
  }

  if (token) {
    return { Authorization: `Bearer ${token}` };
  }
  return {};
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const headers = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/chat/conversations`, {
    headers,
  });
  if (!response.ok) {
    throw new Error("Failed to load conversations");
  }
  return response.json() as Promise<ConversationSummary[]>;
}

export async function getConversation(conversationId: string): Promise<ConversationDetail> {
  const headers = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/chat/conversations/${conversationId}`, {
    headers,
  });
  if (!response.ok) {
    throw new Error("Failed to load conversation");
  }
  return response.json() as Promise<ConversationDetail>;
}

export async function listConversationAttachments(conversationId: string): Promise<ConversationAttachment[]> {
  const headers = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/chat/conversations/${conversationId}/attachments`, { headers });
  if (!response.ok) throw new Error("Failed to load uploaded files");
  return response.json() as Promise<ConversationAttachment[]>;
}

export async function listUserAttachments(): Promise<ConversationAttachment[]> {
  const headers = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/chat/attachments`, { headers });
  if (!response.ok) throw new Error("Failed to load workspace files");
  return response.json() as Promise<ConversationAttachment[]>;
}

export async function getAttachmentBlob(attachmentId: string): Promise<Blob> {
  const headers = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/chat/attachments/${attachmentId}/download`, { headers });
  if (!response.ok) throw new Error("Failed to load file");
  return response.blob();
}

export async function getAttachmentPreview(attachmentId: string): Promise<string> {
  const headers = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/chat/attachments/${attachmentId}/preview`, { headers });
  if (!response.ok) throw new Error("Failed to load file preview");
  const payload = await response.json() as { text?: string };
  return payload.text ?? "";
}

export async function sendChatMessage(
  conversationId: string | null,
  message: string,
  imageBase64: string | undefined,
  onDelta: (delta: string, rawEvent?: string) => void,
  agentTeamEnabled: boolean = false,
  webSearchEnabled: boolean = false,
  fileBase64?: string,
  fileName?: string,
  documentRagEnabled: boolean = false,
): Promise<{ conversationId: string; reply: string; citations: Citation[] }> {
  const headers = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...headers,
    },
    body: JSON.stringify({
      conversation_id: conversationId,
      message,
      image_base64: imageBase64,
      file_base64: fileBase64,
      file_name: fileName,
      agent_team_enabled: agentTeamEnabled,
      web_search_enabled: webSearchEnabled,
      document_rag_enabled: documentRagEnabled,
    }),
  });

  if (!response.ok) {
    const errData = (await response.json().catch(() => ({}))) as Record<string, unknown>;
    const detail = (errData?.detail as string) || "Failed to generate chat response";
    throw new Error(detail);
  }

  const reader = response.body?.getReader();
  if (!reader) throw new Error("No response body from server");

  const decoder = new TextDecoder();
  let buffer = "";
  let reply = "";
  let convId = conversationId ?? "";
  let currentEventType = "";
  let currentDataLine = "";
  let citations: Citation[] = [];

  const toText = (value: unknown): string => {
    if (typeof value === "string") return value;
    if (value == null) return "";
    return JSON.stringify(value, null, 2);
  };

  const dispatchSseMessage = (eventType: string, dataStr: string) => {
    if (!dataStr.trim()) return;
    try {
      const parsed = JSON.parse(dataStr) as Record<string, unknown>;
      const jsonType = (parsed.type as string | undefined) ?? eventType;

      if (jsonType === "conversation") {
        convId = (parsed.conversation_id as string) ?? convId;
        citations = Array.isArray(parsed.citations) ? (parsed.citations as Citation[]) : citations;
      } else if (jsonType === "delta") {
        const delta = toText(parsed.delta);
        reply += delta;
        onDelta(delta);
      } else if (jsonType === "done") {
        const completedReply = toText(parsed.reply);
        reply = completedReply || reply;
        convId = (parsed.conversation_id as string) ?? convId;
        citations = Array.isArray(parsed.citations) ? (parsed.citations as Citation[]) : citations;
      } else if (jsonType === "agent_start" || jsonType === "agent_step" || jsonType === "agent_done") {
        onDelta("", dataStr);
      } else if (jsonType === "error") {
        throw new Error((parsed.detail as string) || "Stream error from server");
      }
    } catch (err) {
      if (err instanceof Error && err.message.includes("Stream error")) throw err;
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      if (line.startsWith("event: ")) {
        currentEventType = line.slice(7).trim();
      } else if (line.startsWith("data: ")) {
        currentDataLine = line.slice(6).trim();
      } else if (line === "" || line === "\r") {
        if (currentDataLine) {
          dispatchSseMessage(currentEventType, currentDataLine);
        }
        currentEventType = "";
        currentDataLine = "";
      }
    }
  }

  return { conversationId: convId, reply, citations };
}

export async function deleteConversation(conversationId: string): Promise<void> {
  const headers = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/chat/conversations/${conversationId}`, {
    method: "DELETE",
    headers,
  });
  if (!response.ok) {
    throw new Error("Failed to delete conversation");
  }
}



