"use client";

// Live status on the Range Inventory page: does a device answer, and is
// its config backed up? The backend checks (ping or a TCP connect, and the
// backup server's API) and keeps the answer for a minute. No green here:
// green means territory held, nothing else (design rule).

import type { AssetLive, RangeStatus } from "@/lib/api/rangeAssets";
import { Button } from "@/components/ui/button";
import { RefreshCw } from "lucide-react";

function clock(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const sameDay = d.toDateString() === new Date().toDateString();
  return sameDay
    ? d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })
    : d.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

const BACKUP_TEXT: Record<string, string> = {
  success: "Backed up",
  no_connection: "Backup can't log in",
  fail: "Backup failed",
  never: "Not backed up yet",
  not_in_oxidized: "Not on the backup server",
};

export function LiveCell({
  live,
  loading,
  planned,
}: {
  live: AssetLive | undefined;
  loading: boolean;
  planned: boolean;
}) {
  if (!live) {
    return <span className="text-comp-text-faint">{loading ? "Checking…" : "Unknown"}</span>;
  }
  let reach: React.ReactNode;
  switch (live.reach) {
    case "up":
      reach = (
        <span className="text-comp-telemetry" title={`Answered ${live.how}${live.ms != null ? `, ${live.ms} ms` : ""}`}>
          ● Answering
        </span>
      );
      break;
    case "down":
      // A planned device that does not answer yet is expected, not an alarm.
      reach = planned ? (
        <span className="text-comp-text-faint">Not answering yet</span>
      ) : (
        <span className="text-destructive">● Not answering</span>
      );
      break;
    case "degraded":
      reach = (
        <span className="text-comp-signal" title="Some of its services answer, some don't">
          ● Partly up
        </span>
      );
      break;
    case "not_checked":
      reach =
        live.how === "service checker" ? (
          <span
            className="text-comp-text-faint"
            title="This server is behind its team's firewall. The service checker has no result for it yet."
          >
            Not checked yet
          </span>
        ) : (
          <span className="text-comp-text-faint">Not checked</span>
        );
      break;
    default:
      reach = <span className="text-comp-text-faint">No address</span>;
  }
  const b = live.backup;
  let backup: React.ReactNode = null;
  if (b) {
    const bad = b.status === "fail" || b.status === "no_connection";
    const tone = bad ? "text-destructive" : b.late ? "text-comp-signal" : "text-comp-text-dim";
    backup = (
      <div className={`text-xs ${tone}`}>
        {BACKUP_TEXT[b.status] ?? b.status}
        {b.late && " (late)"}
        {b.status === "success" && b.last_end && ` ${clock(b.last_end)}`}
      </div>
    );
  }
  return (
    <div className="whitespace-nowrap">
      {reach}
      {backup}
    </div>
  );
}

export function LiveSummary({
  status,
  loading,
  error,
  onRefresh,
}: {
  status: RangeStatus | null;
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
}) {
  const lives = status ? Object.values(status.assets) : [];
  const up = lives.filter((l) => l.reach === "up").length;
  const partly = lives.filter((l) => l.reach === "degraded").length;
  const down = lives.filter((l) => l.reach === "down").length;
  const ox = status?.oxidized;

  let backups: React.ReactNode;
  if (!ox) backups = null;
  else if (!ox.configured)
    backups = (
      <span className="text-comp-text-faint">
        Config backups: not set up (FORGERANGE_OXIDIZED_URL and _TOKEN in .env)
      </span>
    );
  else if (ox.error) backups = <span className="text-comp-signal">Config backups: unknown, {ox.error}</span>;
  else
    backups = (
      <span className={ox.healthy ? "text-comp-text-dim" : "text-comp-signal"}>
        Config backups: {ox.ok ?? 0} of {ox.devices ?? 0} working
        {ox.failing.length > 0 && `, failing: ${ox.failing.join(", ")}`}
        {ox.late.length > 0 && `, late: ${ox.late.join(", ")}`}
      </span>
    );

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-md border border-comp-line px-3 py-2 text-sm">
      {status ? (
        <span>
          <span className="text-comp-telemetry">{up} answering</span>
          {", "}
          {partly > 0 && <span className="text-comp-signal">{partly} partly up, </span>}
          <span className={down ? "text-destructive" : "text-comp-text-dim"}>{down} not answering</span>
          <span className="text-comp-text-faint"> · checked {clock(status.checked_at)}</span>
        </span>
      ) : (
        <span className="text-comp-text-faint">{loading ? "Checking every device…" : "Live status unknown"}</span>
      )}
      {backups}
      {error && <span className="text-destructive">{error}</span>}
      <Button size="sm" variant="ghost" className="ml-auto" onClick={onRefresh} disabled={loading}>
        <RefreshCw className={`w-4 h-4 mr-1 ${loading ? "animate-spin" : ""}`} />
        Check now
      </Button>
    </div>
  );
}
