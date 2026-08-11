import React, { useState, useEffect } from "react";
import { API_BASE_URL } from "../lib/api";

export type MemoryItem = {
  id: string;
  user_id: string;
  fact: string;
  category: string;
  created_at: string;
};

type MemoryVaultProps = {
  isOpen: boolean;
  onClose: () => void;
};

export function MemoryVault({ isOpen, onClose }: MemoryVaultProps) {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [newFact, setNewFact] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      void fetchMemories();
    }
  }, [isOpen]);

  async function getHeaders(): Promise<Record<string, string>> {
    const token = localStorage.getItem("token");
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  async function fetchMemories() {
    setLoading(true);
    try {
      const headers = await getHeaders();
      const res = await fetch(`${API_BASE_URL}/api/memory`, { headers });
      if (res.ok) {
        const data = (await res.json()) as MemoryItem[];
        setMemories(data);
      }
    } catch (err) {
      console.error("Failed to fetch memories:", err);
    } finally {
      setLoading(false);
    }
  }

  async function handleAddMemory(e: React.FormEvent) {
    e.preventDefault();
    if (!newFact.trim() || submitting) return;

    setSubmitting(true);
    try {
      const headers = await getHeaders();
      const res = await fetch(`${API_BASE_URL}/api/memory`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...headers },
        body: JSON.stringify({ fact: newFact.trim(), category: "user_preference" }),
      });
      if (res.ok) {
        setNewFact("");
        await fetchMemories();
      }
    } catch (err) {
      console.error("Failed to add memory:", err);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDeleteMemory(memoryId: string) {
    try {
      const headers = await getHeaders();
      const res = await fetch(`${API_BASE_URL}/api/memory/${memoryId}`, {
        method: "DELETE",
        headers,
      });
      if (res.ok) {
        setMemories((prev) => prev.filter((m) => m.id !== memoryId));
      }
    } catch (err) {
      console.error("Failed to delete memory:", err);
    }
  }

  if (!isOpen) return null;

  return (
    <div className="memory-modal-overlay" onClick={onClose}>
      <div className="memory-modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="memory-modal-header">
          <div className="memory-title-wrap">
            <span className="memory-brain-icon">🧠</span>
            <div>
              <h2>Memory Vault</h2>
              <p className="muted" style={{ fontSize: "0.8rem", margin: 0 }}>
                Facts, preferences & tech stack automatically remembered across turns
              </p>
            </div>
          </div>
          <button className="close-btn" onClick={onClose}>
            ✕
          </button>
        </div>

        <form className="add-memory-form" onSubmit={(e) => void handleAddMemory(e)}>
          <input
            type="text"
            placeholder="Add explicit preference (e.g., 'Prefer TypeScript and concise explanations')"
            value={newFact}
            onChange={(e) => setNewFact(e.target.value)}
            disabled={submitting}
          />
          <button type="submit" className="add-fact-btn" disabled={submitting || !newFact.trim()}>
            {submitting ? "Saving..." : "Add Memory"}
          </button>
        </form>

        <div className="memory-list-container">
          {loading ? (
            <div className="memory-loading">Loading remembered facts...</div>
          ) : memories.length === 0 ? (
            <div className="empty-memory-state">
              <span style={{ fontSize: "1.8rem" }}>✨</span>
              <p>No stored memories yet.</p>
              <p className="muted" style={{ fontSize: "0.78rem" }}>
                Atlas automatically extracts key details during conversation, or you can add them above!
              </p>
            </div>
          ) : (
            <div className="memory-grid">
              {memories.map((item) => (
                <div key={item.id} className="memory-item-card">
                  <div className="memory-item-header">
                    <span className={`memory-cat-pill cat-${item.category || "user_preference"}`}>
                      {item.category || "preference"}
                    </span>
                    <button
                      className="delete-mem-btn"
                      title="Delete memory"
                      onClick={() => void handleDeleteMemory(item.id)}
                    >
                      🗑️
                    </button>
                  </div>
                  <div className="memory-fact-text">{item.fact}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
