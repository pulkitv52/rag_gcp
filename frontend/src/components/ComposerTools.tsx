import { FileSearch, Image, Paperclip, Search, Telescope, Users } from "lucide-react";
import { Button } from "./ui/button";

type ComposerToolsProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onAttach: () => void;
  webSearchEnabled: boolean;
  onWebSearchChange: (enabled: boolean) => void;
  agentTeamEnabled: boolean;
  onAgentTeamChange: (enabled: boolean) => void;
  documentRagEnabled: boolean;
  onDocumentRagChange: (enabled: boolean) => void;
};

export function ComposerTools({
  open,
  onOpenChange,
  onAttach,
  webSearchEnabled,
  onWebSearchChange,
  agentTeamEnabled,
  onAgentTeamChange,
  documentRagEnabled,
  onDocumentRagChange,
}: ComposerToolsProps) {
  return (
    <div className="composer-tools-shell">
      <Button type="button" variant="ghost" size="icon" className={open ? "composer-plus-button is-open" : "composer-plus-button"} onClick={() => onOpenChange(!open)} aria-label="Open composer tools" aria-expanded={open}>
        <span aria-hidden="true">+</span>
      </Button>
      {open && (
        <div className="composer-tools-menu" role="menu">
          <Button type="button" variant="ghost" className="composer-tool-row" onClick={onAttach}>
            <Paperclip className="composer-tool-icon" />
            <span><strong>Add photos &amp; files</strong><small>Upload from computer</small></span>
          </Button>
          <Button type="button" variant="ghost" className={webSearchEnabled ? "composer-tool-row selected" : "composer-tool-row"} onClick={() => onWebSearchChange(!webSearchEnabled)}>
            <Search className="composer-tool-icon" />
            <span><strong>Web search</strong><small>Find real-time news and info</small></span>
            <em>{webSearchEnabled ? "On" : "Off"}</em>
          </Button>
          <Button type="button" variant="ghost" className={documentRagEnabled ? "composer-tool-row selected" : "composer-tool-row"} onClick={() => onDocumentRagChange(!documentRagEnabled)}>
            <FileSearch className="composer-tool-icon" />
            <span><strong>Document RAG</strong><small>Chat with an attached PDF or DOCX</small></span>
            <em>{documentRagEnabled ? "On" : "Off"}</em>
          </Button>
          <Button type="button" variant="ghost" className="composer-tool-row" disabled>
            <Image className="composer-tool-icon" />
            <span><strong>Create image</strong><small>Visualize anything</small></span><em>Connect</em>
          </Button>
          <Button type="button" variant="ghost" className="composer-tool-row" disabled>
            <Telescope className="composer-tool-icon" />
            <span><strong>Deep research</strong><small>Get a detailed report</small></span><em>Connect</em>
          </Button>
          <Button type="button" variant="ghost" className={agentTeamEnabled ? "composer-tool-row selected" : "composer-tool-row"} onClick={() => onAgentTeamChange(!agentTeamEnabled)}>
            <Users className="composer-tool-icon" />
            <span><strong>Agent Team</strong><small>Coordinate specialist agents</small></span>
            <em>{agentTeamEnabled ? "On" : "Off"}</em>
          </Button>
        </div>
      )}
    </div>
  );
}
