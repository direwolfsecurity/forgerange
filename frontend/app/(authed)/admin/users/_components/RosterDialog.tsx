"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { saveTextFile, type RosterResult } from "@/lib/api/teamEquipment";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

const EXAMPLE = "alias,team,role,class\nwolf01,Red,player,Period 3\nwolf02,Red,,Period 3\nwolf03,Blue,,Period 3";

// Make player logins from a class roster. Aliases only. Each new player gets
// a one-time setup code, shown ONCE here: hand it out, and the player
// chooses their own password at first login.
export function RosterDialog({
  open,
  onOpenChange,
  onImported,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onImported: () => void;
}) {
  const [csv, setCsv] = useState<string | null>(null);
  const [fileName, setFileName] = useState("");
  const [result, setResult] = useState<RosterResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setCsv(null);
    setFileName("");
    setResult(null);
    setError(null);
  }, [open]);

  async function run(text: string, apply: boolean) {
    setBusy(true);
    setError(null);
    try {
      const out = await api.importRoster(text, apply);
      setResult(out);
      if (out.applied) onImported();
    } catch (err) {
      setError(err instanceof Error ? err.message.replace(/^API error \d+: /, "") : "Import failed");
    } finally {
      setBusy(false);
    }
  }

  async function pick(file: File | undefined) {
    setResult(null);
    if (!file) return;
    setFileName(file.name);
    const text = await file.text();
    setCsv(text);
    await run(text, false);
  }

  const created = result?.rows.filter((r) => r.setup_code) ?? [];
  const newCount = result?.rows.filter((r) => r.result === "new").length ?? 0;
  const errors = result?.rows.filter((r) => r.result === "error") ?? [];
  const canApply = !!csv && !!result && !result.applied && errors.length === 0 && newCount > 0;

  function downloadCodes() {
    const lines = ["alias,team,setup_code", ...created.map((r) => `${r.alias},${r.team ?? ""},${r.setup_code}`)];
    saveTextFile(lines.join("\n") + "\n", "setup-codes.csv");
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Import a class roster</DialogTitle>
        </DialogHeader>

        <div className="space-y-3 py-2 text-sm">
          {!result?.applied && (
            <>
              <p className="text-muted-foreground">
                A CSV with an <code>alias</code> column, and optionally <code>team</code> and{" "}
                <code>role</code> (player, observer or instructor) and <code>class</code> (a class
                that already exists, from the Classes page). Aliases only: no real names or emails.
                Missing teams are created. Aliases that already exist are left alone, but are
                added to the class.
              </p>
              <pre className="rounded-md border bg-muted/30 px-3 py-2 text-xs">{EXAMPLE}</pre>
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => void pick(e.target.files?.[0])}
                className="block w-full text-sm"
              />
            </>
          )}

          {error && (
            <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 whitespace-pre-wrap">
              {error}
            </div>
          )}
          {busy && <p className="text-muted-foreground">Checking {fileName}…</p>}

          {result && !result.applied && (
            <div className="space-y-2 rounded-md border px-3 py-2">
              <p className="font-medium">
                {fileName}: {newCount} new, {result.rows.filter((r) => r.result === "exists").length} already exist
                {result.teams_created.length > 0 && `, new teams: ${result.teams_created.join(", ")}`}.
              </p>
              {errors.length > 0 && (
                <div className="text-destructive">
                  <p className="font-medium">Fix these rows first. Nothing is saved while any row has an error.</p>
                  <ul className="list-disc pl-5">
                    {errors.map((r) => (
                      <li key={r.line}>
                        Line {r.line} ({r.alias || "no alias"}): {r.message}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {result?.applied && (
            <div className="space-y-3">
              <p className="font-medium">
                {created.length} logins made. Write these setup codes down or download them now:
                they are shown only this once.
              </p>
              <table className="w-full text-sm" id="setup-codes">
                <thead className="text-left text-xs uppercase text-muted-foreground">
                  <tr>
                    <th className="py-1 pr-4">Alias</th>
                    <th className="py-1 pr-4">Team</th>
                    <th className="py-1">Setup code</th>
                  </tr>
                </thead>
                <tbody>
                  {created.map((r) => (
                    <tr key={r.alias} className="border-t">
                      <td className="py-1 pr-4">{r.alias}</td>
                      <td className="py-1 pr-4">{r.team ?? "—"}</td>
                      <td className="py-1 font-mono">{r.setup_code}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="text-muted-foreground">
                Each player logs in with their alias and setup code, then chooses their own
                password. A lost code: use the key button next to the player for a new one.
              </p>
            </div>
          )}
        </div>

        <DialogFooter>
          {result?.applied ? (
            <>
              <Button variant="outline" onClick={downloadCodes} disabled={!created.length}>
                Download codes
              </Button>
              <Button onClick={() => onOpenChange(false)}>Done</Button>
            </>
          ) : (
            <>
              <Button variant="ghost" onClick={() => onOpenChange(false)}>
                Cancel
              </Button>
              <Button onClick={() => csv && void run(csv, true)} disabled={!canApply || busy}>
                Make {newCount > 0 ? `${newCount} login${newCount === 1 ? "" : "s"}` : "logins"}
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
