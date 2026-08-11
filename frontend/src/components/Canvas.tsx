import React, { useEffect, useRef, useState } from "react";
import mermaid from "mermaid";

export type Artifact = {
  id: string;
  type: "mermaid" | "code" | "html" | "markdown" | "dashboard";
  title: string;
  language?: string;
  content: string;
};

type CanvasProps = {
  artifact: Artifact | null;
  onClose: () => void;
  onImageClick?: (src: string) => void;
};

type DashboardTab = "profile" | "charts" | "code" | "metrics";

type DashboardData = {
  eda_logs?: string;
  eda_stderr?: string;
  eda_exit_code?: number;
  eda_script?: string;
  plot_script?: string;
  ml_script?: string;
  visualizations?: Record<string, string>;
  ml_metrics?: Record<string, unknown>;
};

const renderMetricValue = (value: unknown): React.ReactNode => {
  if (typeof value === "number") {
    return Number.isInteger(value) ? value : value.toFixed(4);
  }
  if (typeof value === "string") {
    return value;
  }
  if (Array.isArray(value)) {
    return (
      <ul className="metric-list">
        {value.map((item, idx) => {
          if (typeof item === "object" && item !== null) {
            const entries = Object.entries(item);
            if (entries.length === 2) {
              const nameEntry = entries.find(([k]) => ["feature", "name", "label", "key"].includes(k.toLowerCase()));
              const valEntry = entries.find(([k]) => ["importance", "score", "value", "val"].includes(k.toLowerCase()));
              if (nameEntry && valEntry) {
                const valNum = typeof valEntry[1] === "number" ? valEntry[1].toFixed(4) : String(valEntry[1]);
                return <li key={idx}><strong>{String(nameEntry[1])}</strong>: {valNum}</li>;
              }
            }
            return (
              <li key={idx}>
                {entries.map(([k, v]) => `${k}: ${typeof v === 'number' ? v.toFixed(4) : v}`).join(", ")}
              </li>
            );
          }
          return <li key={idx}>{String(item)}</li>;
        })}
      </ul>
    );
  }
  if (typeof value === "object" && value !== null) {
    return (
      <ul className="metric-list">
        {Object.entries(value).map(([k, v]) => (
          <li key={k}>
            <strong>{k}</strong>: {typeof v === "number" ? v.toFixed(4) : String(v)}
          </li>
        ))}
      </ul>
    );
  }
  return String(value);
};

export function Canvas({ artifact, onClose, onImageClick }: CanvasProps) {
  const [activeTab, setActiveTab] = useState<"diagram" | "code" | "preview" | "dashboard">("code");
  const [dashboardTab, setDashboardTab] = useState<DashboardTab>("profile");
  const [copied, setCopied] = useState(false);
  const mermaidRef = useRef<HTMLDivElement>(null);
  const [svgContent, setSvgContent] = useState<string>("");
  const [renderError, setRenderError] = useState<string>("");

  useEffect(() => {
    mermaid.initialize({
      startOnLoad: false,
      theme: "dark",
      securityLevel: "loose",
      fontFamily: "'Plus Jakarta Sans', sans-serif",
    });
  }, []);

  useEffect(() => {
    if (!artifact) return;

    if (artifact.type === "dashboard") {
      setActiveTab("dashboard");
      setDashboardTab("profile");
    } else if (artifact.type === "mermaid" || artifact.language === "mermaid") {
      setActiveTab("diagram");
      setRenderError("");
      const renderDiagram = async () => {
        try {
          const uniqueId = `mermaid-${Date.now()}`;
          const { svg } = await mermaid.render(uniqueId, artifact.content.trim());
          setSvgContent(svg);
        } catch (err) {
          console.error("Mermaid rendering error:", err);
          setRenderError("Failed to render architectural diagram.");
        }
      };
      void renderDiagram();
    } else if (artifact.type === "html" || artifact.language === "html") {
      setActiveTab("preview");
    } else {
      setActiveTab("code");
    }
  }, [artifact]);

  if (!artifact) return null;

  let dashboardData: DashboardData = {};
  if (artifact.type === "dashboard") {
    try {
      dashboardData = JSON.parse(artifact.content) as DashboardData;
    } catch (error) {
      console.error("Failed to parse dashboard data:", error);
    }
  }

  const codeSections = [
    { title: "EDA Script", code: dashboardData.eda_script },
    { title: "Visualization Script", code: dashboardData.plot_script },
    { title: "ML Script", code: dashboardData.ml_script },
  ].filter((section): section is { title: string; code: string } => Boolean(section.code?.trim()));

  const profileText =
    dashboardData.eda_logs?.trim() ||
    dashboardData.eda_stderr?.trim() ||
    (dashboardData.eda_exit_code !== undefined
      ? `EDA run exited with code ${dashboardData.eda_exit_code} without producing logs.`
      : "No profiling logs generated.");

  const getCopyText = () => {
    if (artifact.type !== "dashboard") {
      return artifact.content;
    }

    if (dashboardTab === "profile") {
      return profileText;
    }
    if (dashboardTab === "metrics") {
      return JSON.stringify(dashboardData.ml_metrics ?? {}, null, 2);
    }
    if (dashboardTab === "code") {
      return codeSections.map((section) => `# ${section.title}\n\n${section.code}`).join("\n\n");
    }
    return artifact.content;
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(getCopyText());
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = () => {
    const blob = new Blob([getCopyText()], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${artifact.title.toLowerCase().replace(/\s+/g, "_")}.${
      artifact.type === "dashboard" ? "txt" : artifact.language || "txt"
    }`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="canvas-container">
      <div className="canvas-header">
        <div className="canvas-title-wrap">
          <span className="canvas-badge">
            {artifact.type === "dashboard" ? "Data Science Panel" : "Artifact"}
          </span>
          <h3 className="canvas-title">{artifact.title}</h3>
        </div>
        <div className="canvas-actions">
          {artifact.type === "dashboard" ? (
            <div className="canvas-tabs">
              <button
                type="button"
                className={`canvas-tab ${dashboardTab === "profile" ? "active" : ""}`}
                onClick={() => setDashboardTab("profile")}
              >
                Profile
              </button>
              <button
                type="button"
                className={`canvas-tab ${dashboardTab === "charts" ? "active" : ""}`}
                onClick={() => setDashboardTab("charts")}
              >
                Charts
              </button>
              <button
                type="button"
                className={`canvas-tab ${dashboardTab === "code" ? "active" : ""}`}
                onClick={() => setDashboardTab("code")}
              >
                Code
              </button>
              <button
                type="button"
                className={`canvas-tab ${dashboardTab === "metrics" ? "active" : ""}`}
                onClick={() => setDashboardTab("metrics")}
              >
                ML Model
              </button>
            </div>
          ) : (
            <div className="canvas-tabs">
              {(artifact.type === "mermaid" || artifact.language === "mermaid") && (
                <button
                  type="button"
                  className={`canvas-tab ${activeTab === "diagram" ? "active" : ""}`}
                  onClick={() => setActiveTab("diagram")}
                >
                  Diagram
                </button>
              )}
              <button
                type="button"
                className={`canvas-tab ${activeTab === "code" ? "active" : ""}`}
                onClick={() => setActiveTab("code")}
              >
                Code
              </button>
              {(artifact.type === "html" || artifact.language === "html") && (
                <button
                  type="button"
                  className={`canvas-tab ${activeTab === "preview" ? "active" : ""}`}
                  onClick={() => setActiveTab("preview")}
                >
                  Preview
                </button>
              )}
            </div>
          )}
          <button type="button" className="canvas-btn" onClick={handleCopy} title="Copy Content">
            {copied ? "Copied!" : "Copy"}
          </button>
          <button type="button" className="canvas-btn" onClick={handleDownload} title="Download File">
            Download
          </button>
          <button type="button" className="canvas-close-btn" onClick={onClose} title="Close Canvas">
            x
          </button>
        </div>
      </div>

      <div className="canvas-body">
        {activeTab === "diagram" && artifact.type !== "dashboard" && (
          <div className="canvas-diagram-view">
            {renderError ? (
              <div className="diagram-error">{renderError}</div>
            ) : (
              <div
                ref={mermaidRef}
                className="mermaid-svg-container"
                dangerouslySetInnerHTML={{ __html: svgContent }}
              />
            )}
          </div>
        )}

        {activeTab === "code" && artifact.type !== "dashboard" && (
          <div className="canvas-code-view">
            <pre>
              <code>{artifact.content}</code>
            </pre>
          </div>
        )}

        {activeTab === "preview" && artifact.type !== "dashboard" && (
          <div className="canvas-preview-view">
            <iframe
              title="Artifact Preview"
              srcDoc={artifact.content}
              sandbox="allow-scripts"
              className="canvas-iframe"
            />
          </div>
        )}

        {activeTab === "dashboard" && (
          <div className="canvas-dashboard-view">
            {dashboardTab === "profile" && (
              <div className="dashboard-console-panel">
                <div className="console-panel-header">
                  <span className="console-dot red" />
                  <span className="console-dot yellow" />
                  <span className="console-dot green" />
                  <span className="console-title">Pandas Profiler Logs</span>
                </div>
                <div className="console-panel-body">
                  <pre>{profileText}</pre>
                </div>
              </div>
            )}

            {dashboardTab === "charts" && (
              <div className="dashboard-charts-grid">
                {dashboardData.visualizations && Object.keys(dashboardData.visualizations).length > 0 ? (
                  Object.entries(dashboardData.visualizations).map(([filename, b64]) => (
                    <div key={filename} className="dashboard-chart-card">
                      <div className="chart-card-header">{filename}</div>
                      <div className="chart-card-body">
                        <img
                          src={`data:image/png;base64,${b64}`}
                          alt={filename}
                          className="clickable"
                          onClick={() => onImageClick?.(`data:image/png;base64,${b64}`)}
                        />
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="dashboard-no-charts">No visualization plots generated yet.</div>
                )}
              </div>
            )}

            {dashboardTab === "code" && (
              <div className="canvas-code-view">
                {codeSections.length > 0 ? (
                  codeSections.map((section) => (
                    <div key={section.title} style={{ marginBottom: "1.5rem" }}>
                      <div className="chart-card-header" style={{ marginBottom: "0.75rem" }}>
                        {section.title}
                      </div>
                      <pre>
                        <code>{section.code}</code>
                      </pre>
                    </div>
                  ))
                ) : (
                  <div className="dashboard-no-metrics">No generated scripts captured.</div>
                )}
              </div>
            )}

            {dashboardTab === "metrics" && (
              <div className="dashboard-metrics-container">
                <h4 className="metrics-title">Scikit-Learn Evaluation Scores</h4>
                {dashboardData.ml_metrics && Object.keys(dashboardData.ml_metrics).length > 0 ? (
                  <div className="metrics-grid">
                    {Object.entries(dashboardData.ml_metrics).map(([key, value]) => {
                      const isComplex = typeof value === "object" && value !== null;
                      return (
                        <div key={key} className={`metric-score-card ${isComplex ? "complex-metric-card" : ""}`}>
                          <div className="metric-score-label">{key.toUpperCase().replace(/_/g, " ")}</div>
                          <div className="metric-score-value">
                            {renderMetricValue(value)}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="dashboard-no-metrics">No model metrics captured.</div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
