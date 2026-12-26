"use client";

// Lab templates on every practice server. A lab only starts on a server that
// holds all its templates. The lab worker copies missing ones through the
// backup server every 15 minutes; "Copy to every server now" does it at once.
// Looking (the table) changes nothing.

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { TemplateCopyJob, TemplateReport, TemplateState } from "@/lib/api/practiceServers";

const LABEL: Record<TemplateState, string> = {
  here: "here",
  restored: "copied",
  missing: "missing",
  failed: "failed",
  blocked: "number in use",
  unknown: "can't read",
};

const TONE: Record<TemplateState, string> = {
  here: "text-foreground",
  restored: "text-foreground font-medium",
  missing: "text-amber-500",
  failed: "text-destructive",
  blocked: "text-destructive",
  unknown: "text-muted-foreground",
};

export function LabTemplatesPanel({ backupConfigured }: { backupConfigured: boolean }) {
  const [report, setReport] = useState<TemplateReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [job, setJob] = useState<TemplateCopyJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const look = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setReport(await api.getLabTemplates());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read the practice servers");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void look();
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [look]);

  // Poll the copy every 3 seconds until it ends.
  async function follow(jobId: string) {
    try {
      for (;;) {
        const next = await api.getTemplateCopy(jobId);
        setJob(next);
        if (next.state !== "running") {
          if (next.result) setReport(next.result);
          return;
        }
        await new Promise<void>((resolve) => {
          timer.current = setTimeout(resolve, 3000);
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lost track of the copy");
    }
  }

  async function copyNow() {
    setError(null);
    try {
      const { job_id } = await api.startTemplateCopy();
      void follow(job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the copy");
    }
  }

  const copying = job?.state === "running";

  return (
    <div className="rounded-xl border bg-card p-4 space-y-3 text-sm">
      <p className="text-muted-foreground">
        A lab starts only on a server that has all its templates. Build a lab&apos;s template once, on any
        practice server; ForgeRange backs it up to the backup server and copies it to the others (every
        15 minutes, or now). Each template keeps one VM number on every server.
      </p>
      {!backupConfigured && (
        <p className="text-amber-500">Connect the backup server first, on the White tab: templates travel through it.</p>
      )}

      <div className="flex gap-2">
        <Button size="sm" onClick={() => void copyNow()} disabled={copying || !backupConfigured}>
          {copying ? "Copying..." : "Copy to every server now"}
        </Button>
        <Button size="sm" variant="outline" onClick={() => void look()} disabled={loading || copying}>
          {loading ? "Looking..." : "Look again"}
        </Button>
      </div>

      {error && <p className="text-destructive">{error}</p>}

      {report && report.templates.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="text-muted-foreground">
              <tr>
                <th className="py-1 pr-3 font-medium">Template</th>
                <th className="py-1 pr-3 font-medium">VM number</th>
                {report.servers.map((s) => (
                  <th key={s} className="py-1 pr-3 font-medium">{s}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {report.templates.map((t) => (
                <tr key={t.name} className="border-t">
                  <td className="py-1 pr-3 font-mono">{t.name}</td>
                  <td className="py-1 pr-3">{t.number ?? "not backed up yet"}</td>
                  {report.servers.map((s) => {
                    const state = t.where[s] ?? "unknown";
                    return (
                      <td key={s} className={`py-1 pr-3 ${TONE[state]}`}>{LABEL[state]}</td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {report && report.templates.length === 0 && (
        <p className="text-muted-foreground">No practice servers yet.</p>
      )}

      {report && report.problems.length > 0 && (
        <ul className="list-disc pl-5 space-y-1">
          {report.problems.map((p) => (
            <li key={p} className="text-amber-500">{p}</li>
          ))}
        </ul>
      )}

      {job && (
        <div className="rounded-md bg-muted p-2 font-mono text-xs space-y-0.5 max-h-56 overflow-y-auto">
          {job.lines.map((line, i) => (
            <div key={i}>{line}</div>
          ))}
          {job.error && <div className="text-destructive">{job.error}</div>}
        </div>
      )}
    </div>
  );
}
