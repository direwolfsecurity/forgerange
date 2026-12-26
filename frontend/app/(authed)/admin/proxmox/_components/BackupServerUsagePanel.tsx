"use client";

// How full the backup server is, and when each team's server was last backed up.

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { BackupServerUsage } from "@/lib/api/practiceServers";

const LATE_AFTER_S = 2 * 24 * 3600;
const YEAR_S = 365 * 24 * 3600;

/** Like the backup server's own page: 1 TB is 1000 GB. */
function space(bytes: number): string {
  const gb = bytes / 1e9;
  return gb >= 1000 ? `${(gb / 1000).toFixed(2)} TB` : `${gb.toFixed(gb < 10 ? 1 : 0)} GB`;
}

function fullIn(at: number | null, now: number): string {
  if (at === null) return "too early to say";
  if (at <= now) return "not filling up";
  const years = (at - now) / YEAR_S;
  if (years > 10) return "more than 10 years";
  if (years >= 2) return `about ${Math.round(years)} years`;
  const days = Math.round((at - now) / 86400);
  return days > 60 ? `about ${Math.round(days / 30)} months` : `about ${days} days`;
}

export function BackupServerUsagePanel() {
  const [usage, setUsage] = useState<BackupServerUsage | null>(null);
  const [now, setNow] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getBackupServerUsage()
      .then((next) => {
        setNow(Date.now() / 1000);
        setUsage(next);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not read the backup server"));
  }, []);

  if (error) return <p className="text-destructive">Could not read how full it is: {error}</p>;
  if (!usage) return <p className="text-muted-foreground">Reading how full it is…</p>;

  const percent = (usage.used / usage.total) * 100;
  const facts = [
    ["Size", space(usage.total)],
    ["Used", `${space(usage.used)} (${percent.toFixed(1)}%)`],
    ["Free", space(usage.avail)],
    ["Full in", fullIn(usage.full_at, now)],
  ];

  return (
    <div className="space-y-3">
      <div
        role="meter"
        aria-label="Space used"
        aria-valuenow={Math.round(percent)}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-2 overflow-hidden rounded bg-muted"
      >
        <div
          className={`h-full ${percent >= 85 ? "bg-destructive" : "bg-primary"}`}
          style={{ width: `${Math.max(percent, 0.5)}%` }}
        />
      </div>
      <dl className="flex flex-wrap gap-x-8 gap-y-2">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt className="text-xs text-muted-foreground">{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {usage.sections.length > 0 && (
        <table className="w-full">
          <thead>
            <tr className="text-left text-xs text-muted-foreground">
              <th className="py-1 font-normal">Team server</th>
              <th className="py-1 font-normal">VMs and containers</th>
              <th className="py-1 font-normal">Newest backup</th>
            </tr>
          </thead>
          <tbody>
            {usage.sections.map((s) => (
              <tr key={s.section} className="border-t">
                <td className="py-1">{s.server}</td>
                <td className="py-1">{s.guests}</td>
                <td className={`py-1 ${s.newest !== null && now - s.newest > LATE_AFTER_S ? "text-destructive" : ""}`}>
                  {s.newest === null
                    ? "None yet"
                    : new Date(s.newest * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
