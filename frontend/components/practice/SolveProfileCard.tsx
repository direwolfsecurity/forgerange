"use client";

// What the lab sensor saw during one finished Practice run: time to the first
// packet, traffic, flows, ports, IDS alerts, and the capture to open in
// Wireshark. It describes how the lab was played; it is never part of the
// score (Tim, 2026-12-21). Teachers also see the contradiction flag: a right
// answer with no traffic between the attacker and any target.

import { useEffect, useState } from "react";
import { Activity, Download, Radar, ShieldAlert } from "lucide-react";

import { api } from "@/lib/api";
import type { SolveProfile } from "@/lib/api/practice";
import { cn } from "@/lib/utils";

function size(bytes: number): string {
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(1)} MB`;
  if (bytes >= 1000) return `${Math.round(bytes / 1000)} KB`;
  return `${bytes} bytes`;
}

function at(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "none";
  const s = Math.round(seconds);
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, "0")}`;
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-sm border border-comp-line px-3 py-2">
      <div className="text-xs text-comp-text-faint">{label}</div>
      <div className="font-comp-mono text-base">{value}</div>
      {sub && <div className="text-xs text-comp-text-dim">{sub}</div>}
    </div>
  );
}

// Shown while the sensor's report is on its way: a box that stands out, with a
// countdown, so nobody thinks the lab is missing its report.
function Waiting({ note, readyAfter }: { note: string; readyAfter?: string | null }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);
  let left: string | null = null;
  if (readyAfter) {
    const s = Math.round((new Date(readyAfter).getTime() - now) / 1000);
    left = s > 0 ? `Ready in about ${at(s)}` : "Almost ready";
  }
  return (
    <div
      className="flex items-start gap-2 rounded-sm border border-comp-telemetry/60 bg-comp-telemetry/10 px-3 py-2"
      role="status"
      aria-live="polite"
    >
      <Radar className="mt-0.5 h-5 w-5 shrink-0 animate-pulse text-comp-telemetry" aria-hidden />
      <div className="space-y-0.5">
        <div className="text-sm font-semibold">
          Sensor report coming{left ? ` · ${left}` : ""}
        </div>
        <div className="text-xs text-comp-text-dim">
          {note} This page shows it when it arrives, no refresh needed.
        </div>
      </div>
    </div>
  );
}

export function SolveProfileCard({
  runId,
  fileName,
  teacher = false,
}: {
  runId: string;
  fileName: string;
  teacher?: boolean;
}) {
  const [profile, setProfile] = useState<SolveProfile | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    let timer: number | undefined;
    let reads = 0;
    const read = async () => {
      reads += 1;
      try {
        const p = teacher ? await api.getLabRunProfile(runId) : await api.getPracticeRunProfile(runId);
        if (!live) return;
        setProfile(p);
        // The sensor's view comes about two minutes after the run ends: look again for up to 10 minutes.
        if ((p === null || p.state === "waiting") && reads < 40) timer = window.setTimeout(read, 15000);
      } catch {
        if (live) setProfile(null);
      }
    };
    void read();
    return () => {
      live = false;
      if (timer) window.clearTimeout(timer);
    };
  }, [runId, teacher]);

  async function download() {
    setError(null);
    try {
      if (teacher) await api.downloadLabRunCapture(runId, fileName);
      else await api.downloadPracticeRunCapture(runId, fileName);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not download the capture");
    }
  }

  if (profile === undefined || profile === null) return null;
  if (profile.state !== "done") {
    if (profile.state === "no_sensor" && !teacher) return null;
    if (profile.state === "waiting") return <Waiting note={profile.note} readyAfter={profile.ready_after} />;
    return <p className="text-xs text-comp-text-faint">{profile.note}</p>;
  }

  const d = profile.descriptors;
  const flows = d.flow_count ?? 0;
  const alerts = d.alert_count ?? 0;
  return (
    <section className="space-y-2" aria-label="What the sensor saw">
      <h3 className="flex items-center gap-1.5 text-sm font-semibold">
        <Activity className="h-4 w-4 text-comp-telemetry" aria-hidden /> What the sensor saw
      </h3>
      {teacher && profile.contradiction && (
        <p className="flex items-start gap-1.5 rounded-sm border border-comp-signal px-2 py-1 text-sm text-comp-signal" role="note">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          A right answer, but no traffic between Kali and any target. The flag may have come from somewhere else. Worth
          asking about.
        </p>
      )}
      {d.copied === false && (
        <p className="rounded-sm border border-comp-line px-2 py-1 text-sm text-comp-text-dim" role="note">
          This practice server was not copying lab traffic to its sensor, so the numbers below only show background
          noise, not how the lab was played.
          {teacher ? " On that server: bash sensor-host.sh --go (range repo, practice-proxmox folder)." : ""}
        </p>
      )}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat
          label="First packet to a lab machine"
          value={at(d.first_packet_after_up_s ?? d.first_packet_s)}
          sub={
            d.attacker_up_s !== null && d.attacker_up_s !== undefined && d.first_packet_after_up_s !== null && d.first_packet_after_up_s !== undefined
              ? `after Kali was up (it took ${at(d.attacker_up_s)} to start)`
              : `of ${at(d.duration_s)} played`
          }
        />
        <Stat label="Traffic" value={size(d.bytes_on_wire ?? 0)} sub={`${(d.packets ?? 0).toLocaleString()} packets`} />
        <Stat
          label="Connections"
          value={flows.toLocaleString()}
          sub={`${(d.ports_touched ?? 0).toLocaleString()} port${d.ports_touched === 1 ? "" : "s"} tried, ${(d.flows_answered ?? 0).toLocaleString()} answered`}
        />
        <Stat
          label="IDS alerts"
          value={alerts.toLocaleString()}
          sub={alerts ? `first at ${at(d.first_alert_s)}` : (d.rules_loaded ?? 0) > 0 ? "none set off" : "no rules loaded"}
        />
      </div>
      {(d.neighbors ?? 0) > 0 && (
        <p className="text-sm text-comp-text-dim">
          Other machines on the network: Kali contacted {d.neighbors_touched ?? 0} of {d.neighbors}.
        </p>
      )}
      {profile.alerts.length > 0 && (
        <ul className="space-y-0.5 text-sm">
          {profile.alerts.map((a) => (
            <li key={`${a.sid}`} className="flex justify-between gap-3">
              <span className="truncate" title={a.category}>{a.signature}</span>
              <span className="whitespace-nowrap font-comp-mono text-xs text-comp-text-faint">
                ×{a.count} · first {at(a.first_s)}
              </span>
            </li>
          ))}
        </ul>
      )}
      {(d.protocols ?? []).length > 0 && (
        <p className="text-xs text-comp-text-dim">Protocols: {(d.protocols ?? []).join(", ")}</p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        {profile.has_capture && (
          <button
            type="button"
            onClick={() => void download()}
            className="inline-flex items-center gap-1.5 rounded-sm border border-comp-line px-3 py-1 text-sm hover:border-comp-line-strong"
          >
            <Download className="h-4 w-4" aria-hidden /> {teacher ? "Capture" : "Your traffic"} (.pcap
            {profile.capture_bytes ? `, ${size(profile.capture_bytes)}` : ""})
          </button>
        )}
        <span className={cn("text-xs text-comp-text-faint")}>
          {profile.has_capture ? "Opens in Wireshark. Kept 7 days. " : ""}
          This shows how the lab was played. It is not part of the score.
          {profile.capture_truncated ? " The capture was cut at 50 MB." : ""}
        </span>
      </div>
      {error && (
        <p className="text-xs text-comp-signal" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
