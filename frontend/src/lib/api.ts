export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "http://localhost:8000";

export type ChatMessage = {
  role: "system" | "user" | "assistant";
  content: string;
  created_at: string;
  image_base64?: string;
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

function getAuthHeaders(): Record<string, string> {
  const token = localStorage.getItem("token");
  if (token) {
    return { "Authorization": `Bearer ${token}` };
  }
  return {};
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const response = await fetch(`${API_BASE_URL}/api/chat/conversations`, {
    headers: {
      ...getAuthHeaders(),
    },
  });
  if (!response.ok) {
    throw new Error("Failed to load conversations");
  }
  return response.json() as Promise<ConversationSummary[]>;
}

export async function getConversation(conversationId: string): Promise<ConversationDetail> {
  const response = await fetch(`${API_BASE_URL}/api/chat/conversations/${conversationId}`, {
    headers: {
      ...getAuthHeaders(),
    },
  });
  if (!response.ok) {
    throw new Error("Failed to load conversation");
  }
  return response.json() as Promise<ConversationDetail>;
}

export async function sendChatMessage(
  conversationId: string | null,
  message: string,
  imageBase64: string | undefined,
  onDelta: (delta: string) => void,
): Promise<{ conversationId: string; reply: string }> {
  const response = await fetch(`${API_BASE_URL}/api/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...getAuthHeaders(),
    },
    body: JSON.stringify({
      conversation_id: conversationId,
      message,
      image_base64: imageBase64,
    }),
  });

  if (!response.ok) {
    const errData = await response.json().catch(() => ({}));
    const detail = errData?.detail || "Failed to generate chat response";
    throw new Error(detail);
  }

  const payload = (await response.json()) as ChatResponse;
  const reply = payload.assistant_message.content;
  onDelta(reply);
  return { conversationId: payload.conversation_id, reply };
}

export async function deleteConversation(conversationId: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/chat/conversations/${conversationId}`, {
    method: "DELETE",
    headers: {
      ...getAuthHeaders(),
    },
  });
  if (!response.ok) {
    throw new Error("Failed to delete conversation");
  }
}


