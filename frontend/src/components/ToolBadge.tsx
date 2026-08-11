import React, { useState } from "react";

export type ToolExecution = {
  id: string;
  name: string;
  query?: string;
  url?: string;
  code?: string;
  status: "running" | "done" | "error";
  output?: string;
  results?: Array<{ title: string; url: string; snippet: string }>;
};

type ToolBadgeProps = {
  tool: ToolExecution;
};

export function ToolBadge({ tool }: ToolBadgeProps) {
  const [expanded, setExpanded] = useState(false);

  const getToolIcon = () => {
    switch (tool.name) {
      case "web_search":
        return "🌐";
      case "fetch_url":
        return "📄";
      case "python_interpreter":
        return "⚡";
      default:
        return "⚙️";
    }
  };

  const getToolLabel = () => {
    switch (tool.name) {
      case "web_search":
        return `Web Search: "${tool.query || "Querying..."}"`;
      case "fetch_url":
        return `Reading Page: ${tool.url || "URL"}`;
      case "python_interpreter":
        return "Executing Python Calculation";
      default:
        return tool.name;
    }
  };

  return (
    <div className={`tool-badge-card ${tool.status} ${expanded ? "expanded" : ""}`}>
      <div className="tool-badge-header" onClick={() => setExpanded(!expanded)}>
        <div className="tool-badge-info">
          <span className="tool-badge-icon">{getToolIcon()}</span>
          <span className="tool-badge-title">{getToolLabel()}</span>
          {tool.status === "running" && <span className="tool-badge-spinner" />}
          {tool.status === "done" && <span className="tool-badge-check">✓</span>}
        </div>
        <button type="button" className="tool-badge-chevron" aria-label="Toggle details">
          <svg
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            style={{ transform: expanded ? "rotate(180deg)" : "rotate(0deg)", transition: "transform 0.2s" }}
          >
            <polyline points="6 9 12 15 18 9" />
          </svg>
        </button>
      </div>

      {expanded && (
        <div className="tool-badge-details">
          {tool.name === "web_search" && tool.results && (
            <div className="search-results-list">
              <span className="details-heading">Search Sources:</span>
              {tool.results.map((res, idx) => (
                <a
                  key={idx}
                  href={res.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="search-result-item"
                >
                  <strong className="result-title">{res.title}</strong>
                  <span className="result-url">{res.url}</span>
                  {res.snippet && <p className="result-snippet">{res.snippet}</p>}
                </a>
              ))}
            </div>
          )}

          {tool.name === "python_interpreter" && (
            <div className="code-details">
              {tool.code && (
                <div className="code-input-block">
                  <span className="details-heading">Input Code:</span>
                  <pre><code>{tool.code}</code></pre>
                </div>
              )}
              {tool.output && (
                <div className="code-output-block">
                  <span className="details-heading">Output:</span>
                  <pre><code>{tool.output}</code></pre>
                </div>
              )}
            </div>
          )}

          {tool.output && tool.name !== "python_interpreter" && (
            <div className="text-output-block">
              <span className="details-heading">Execution Result:</span>
              <p>{tool.output}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
