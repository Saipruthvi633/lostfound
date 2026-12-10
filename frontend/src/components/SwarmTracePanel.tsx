import { AlertTriangle, Bot, CheckCircle2, Clock, ShieldAlert } from 'lucide-react';
import type { AgentRunEntry, AgentRunOutput } from '../types';

interface SwarmTracePanelProps {
  runs: AgentRunEntry[];
  title?: string;
}

export function SwarmTracePanel({ runs, title = 'Multi-Agent Collaboration Trace' }: SwarmTracePanelProps) {
  if (!runs || runs.length === 0) {
    return (
      <div className="empty-state">
        <Bot size={18} />
        <span>No agent runs recorded yet. Generate a proposal for a supply request to inspect the swarm trace.</span>
      </div>
    );
  }

  return (
    <div className="swarm-panel">
      <div className="section-header-row">
        <h4>
          <Bot size={16} /> {title}
        </h4>
        <span className="muted-sm">{runs.length} trace record(s)</span>
      </div>
      <div className="swarm-list">
        {runs.map((run) => {
          const out: AgentRunOutput | undefined = run.output || run.output_summary;
          return (
            <div key={run.id} className={`swarm-step status-${run.status}`}>
              <div className="swarm-step-top">
                <div className="swarm-agent-name">
                  {run.status === 'success' ? (
                    <CheckCircle2 size={15} className="icon-ok" />
                  ) : run.status === 'failed' ? (
                    <ShieldAlert size={15} className="icon-err" />
                  ) : (
                    <AlertTriangle size={15} className="icon-warn" />
                  )}
                  <strong>{run.agent_name}</strong>
                  <span className={`badge badge-${run.status}`}>{run.status.toUpperCase()}</span>
                </div>
                <span className="timestamp-tag">
                  <Clock size={12} /> {new Date(run.completed_at).toLocaleTimeString()}
                </span>
              </div>
              {out && (
                <>
                  <p className="swarm-summary">{out.summary}</p>
                  <div className="swarm-meta-row">
                    <span>
                      <strong>Confidence:</strong> {out.confidence_or_uncertainty}
                    </span>
                    <span>
                      <strong>Sources:</strong> {out.source_references.join(', ')}
                    </span>
                    <span>
                      <strong>Observed:</strong> {new Date(out.observed_at).toLocaleString()}
                    </span>
                  </div>
                  {out.warnings.length > 0 && (
                    <ul className="warning-list">
                      {out.warnings.map((w, idx) => (
                        <li key={idx}>
                          <AlertTriangle size={12} /> {w}
                        </li>
                      ))}
                    </ul>
                  )}
                </>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

