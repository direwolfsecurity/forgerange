// frontend/app/(authed)/sessions/[sessionId]/_components/NetworkSection.tsx
//
// This participant's scoped Zeek evidence — neutral fact, not a verdict.
// Text stays in text tokens (per dataviz mark-spec rules, text never wears
// the data color); comp-telemetry (the existing "data/sensor" token) marks
// the protocol chip only, not the whole row.

import { Panel, PanelBody, PanelHeader, SectionHead } from "@/components/competition";
import type { NetworkFlow } from "@/lib/api/read/sessionCompletion";

type NetworkSectionProps = {
  flows: NetworkFlow[];
};

function formatBytes(value?: number | null): string {
  if (value == null) return "—";
  if (value >= 1024) return `${(value / 1024).toFixed(1)}K`;
  return `${Math.round(value)}`;
}

export function NetworkSection({ flows }: NetworkSectionProps) {
  return (
    <Panel>
      <PanelHeader>
        <SectionHead label="Network truth" count={flows.length} />
      </PanelHeader>
      <PanelBody>
        {flows.length === 0 ? (
          <p className="font-comp-mono text-xs text-comp-text-faint">
            No relevant traffic observed for this session.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-comp-line">
                  {["Time", "Source", "Destination", "Proto", "Duration", "Bytes"].map(
                    (h) => (
                      <th
                        key={h}
                        className="whitespace-nowrap px-2 py-1.5 font-comp-mono text-[10px] uppercase tracking-wide text-comp-text-faint"
                      >
                        {h}
                      </th>
                    )
                  )}
                </tr>
              </thead>
              <tbody>
                {flows.map((flow, i) => (
                  <tr key={i} className="border-b border-comp-line/60 last:border-0">
                    <td className="whitespace-nowrap px-2 py-1.5 font-comp-mono text-xs tabular-nums text-comp-text-dim">
                      {new Date(flow.timestamp).toLocaleTimeString()}
                    </td>
                    <td className="whitespace-nowrap px-2 py-1.5 font-comp-mono text-xs tabular-nums text-comp-text-dim">
                      {flow.source_ip ?? "—"}
                    </td>
                    <td className="whitespace-nowrap px-2 py-1.5 font-comp-mono text-xs tabular-nums text-comp-text-dim">
                      {flow.destination_ip ?? "—"}
                      {flow.destination_port != null ? `:${flow.destination_port}` : ""}
                    </td>
                    <td className="whitespace-nowrap px-2 py-1.5">
                      <span className="rounded-sm border border-comp-telemetry/40 px-1.5 py-0.5 font-comp-mono text-[10px] uppercase text-comp-telemetry">
                        {flow.protocol ?? "?"}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-2 py-1.5 font-comp-mono text-xs tabular-nums text-comp-text-dim">
                      {flow.duration_s != null ? `${flow.duration_s.toFixed(2)}s` : "—"}
                    </td>
                    <td className="whitespace-nowrap px-2 py-1.5 font-comp-mono text-xs tabular-nums text-comp-text-dim">
                      {formatBytes(flow.bytes_orig)} / {formatBytes(flow.bytes_resp)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </PanelBody>
    </Panel>
  );
}
