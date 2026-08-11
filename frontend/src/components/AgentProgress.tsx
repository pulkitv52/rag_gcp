import React from "react";

export type AgentRole = "supervisor" | "researcher" | "coder" | "critic";

export interface AgentStepEvent {
  type: "agent_start" | "agent_step" | "agent_done";
  agent: AgentRole;
  agent_label: string;
  message: string;
  simple_response?: boolean;
  final_response?: string;
  eda_logs?: string;
  eda_stderr?: string;
  eda_exit_code?: number;
  eda_script?: string;
  plot_script?: string;
  ml_script?: string;
  visualizations?: Record<string, string>;
  ml_metrics?: Record<string, any>;
}


interface AgentProgressProps {
  steps: AgentStepEvent[];
  activeAgent: AgentRole | null;
}

interface NodeConfig {
  role: AgentRole;
  title: string;
  icon: string;
  color: string;
  glow: string;
}

const AGENTS: NodeConfig[] = [
  { role: "supervisor", title: "Supervisor", icon: "👑", color: "#a78bfa", glow: "rgba(167, 139, 250, 0.4)" },
  { role: "researcher", title: "Researcher", icon: "🔍", color: "#38bdf8", glow: "rgba(56, 189, 248, 0.4)" },
  { role: "coder", title: "Coder", icon: "💻", color: "#4ade80", glow: "rgba(74, 222, 128, 0.4)" },
  { role: "critic", title: "Auditor", icon: "🧐", color: "#fb923c", glow: "rgba(251, 146, 60, 0.4)" },
];

export default function AgentProgress({ steps, activeAgent }: AgentProgressProps) {
  if (steps.length === 0) return null;

  // Track the highest index completed or active in the pipeline
  // to light up connection lines dynamically.
  const activeAgentIndex = AGENTS.findIndex((a) => a.role === activeAgent);
  const completedRoles = new Set<string>();

  steps.forEach((s) => {
    if (s.type === "agent_step" || s.type === "agent_done") {
      completedRoles.add(s.agent);
    }
  });

  // Get the most recent message to display as the active log description
  const activeLog = steps[steps.length - 1]?.message || "Awaiting task assignment...";

  return (
    <div className="agent-pipeline-board">
      <div className="agent-pipeline-header">
        <div className="pipeline-indicator">
          <span className="pulse-dot" />
          <span>Multi-Agent Task Routing</span>
        </div>
        <span className="pipeline-badge">Gemini-2.5-Flash</span>
      </div>

      {/* The Visual Node Connection Map */}
      <div className="pipeline-visual-map">
        {AGENTS.map((agent, index) => {
          const isCompleted = completedRoles.has(agent.role);
          const isActive = activeAgent === agent.role;
          const isPending = !isCompleted && !isActive;

          let statusClass = "pending";
          if (isActive) statusClass = "active";
          if (isCompleted) statusClass = "completed";

          return (
            <React.Fragment key={agent.role}>
              {/* SVG Connector Line */}
              {index > 0 && (
                <div className="pipeline-connector-wrapper">
                  <svg className="connector-svg" viewBox="0 0 100 10" preserveAspectRatio="none">
                    <line
                      x1="0%"
                      y1="50%"
                      x2="100%"
                      y2="50%"
                      className={`connector-line ${
                        isCompleted || (isActive && activeAgentIndex >= index) ? "active" : ""
                      }`}
                    />
                  </svg>
                </div>
              )}

              {/* Agent Node */}
              <div
                className={`agent-node-card ${statusClass}`}
                style={
                  {
                    "--theme-color": agent.color,
                    "--theme-glow": agent.glow,
                  } as React.CSSProperties
                }
              >
                <div className="agent-node-icon">
                  {agent.icon}
                  {isActive && <div className="node-pulse-ring" />}
                </div>
                <div className="agent-node-details">
                  <span className="node-title">{agent.title}</span>
                  <span className="node-status-badge">
                    {isActive ? "Running..." : isCompleted ? "Success" : "Idle"}
                  </span>
                </div>
              </div>
            </React.Fragment>
          );
        })}
      </div>

      {/* Active Agent Log Details */}
      <div className="pipeline-log-console">
        <div className="console-prompt-line">
          <span className="console-user-tag">atlas-system:~$</span>
          <span className="console-typing-text">{activeLog}</span>
        </div>
      </div>
    </div>
  );
}

