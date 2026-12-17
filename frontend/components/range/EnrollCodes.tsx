"use client";

// One-time codes for dw-register. A student installs the range package
// direwolf-register (red Kali boxes: direwolf-redcell) from mirror.lab and
// runs `dw-register`; the box adds itself to the Range inventory and to the
// team whose company network it comes from (Teams page equipment), so a team
// needs no code. A team code is only for a box whose address names no team;
// red Kali boxes always use a red code. A code is shown once, right after it
// is made: ForgeRange keeps only a hash of it.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { EnrollCode } from "@/lib/api/selfRegister";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { KeyRound, Trash2 } from "lucide-react";

function when(iso: string | null): string {
  if (!iso) return "never";
  return new Date(iso).toLocaleString([], {
    month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
  });
}

function isLive(c: EnrollCode): boolean {
  return c.uses_left > 0 && new Date(c.expires_at).getTime() > Date.now();
}

export function EnrollCodes({
  teamId,
  canWrite,
}: {
  // A team's codes; without a team, the red cell's codes (platform admin).
  teamId?: string;
  canWrite: boolean;
}) {
  const red = !teamId;
  const pkg = red ? "direwolf-redcell" : "direwolf-register";
  const [codes, setCodes] = useState<EnrollCode[]>([]);
  const [fresh, setFresh] = useState<EnrollCode | null>(null);
  const [hours, setHours] = useState("24");
  const [uses, setUses] = useState(red ? "5" : "10");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const list = teamId
        ? await api.listTeamEnrollCodes(teamId)
        : (await api.listEnrollCodes()).filter((c) => c.side === "red");
      setCodes(list ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the codes");
    }
  }, [teamId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function make() {
    setBusy(true);
    setError(null);
    const body = { hours: Number(hours) || 24, uses: Number(uses) || 1, label: "" };
    try {
      const made = teamId
        ? await api.makeTeamEnrollCode(teamId, body)
        : await api.makeRedEnrollCode(body);
      setFresh(made);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not make a code");
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    setError(null);
    try {
      await api.deleteEnrollCode(id);
      if (fresh?.id === id) setFresh(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not take the code back");
    }
  }

  const live = codes.filter(isLive);

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">
            {red ? "Red cell Kali codes" : "Register a server"}
          </h2>
          <p className="text-sm text-muted-foreground max-w-2xl">
            {red ? (
              <>
                On the Kali box: <code className="font-mono">sudo apt install {pkg}</code>, then{" "}
              </>
            ) : (
              <>
                On the team&apos;s server, as root:{" "}
                <code className="font-mono">apt install dw-site-starter</code>, then{" "}
              </>
            )}
            {red ? (
              <>
                <code className="font-mono">sudo dw-redcell enroll CODE</code>. It adds itself to the
                Range inventory in the red zone. Codes are shown once.
              </>
            ) : (
              <>
                <code className="font-mono">dw-register</code>. No code needed: ForgeRange finds this
                team from the company network the server comes from (the seat network of the team&apos;s
                equipment). It then shows up above, under Servers and services. Make a code only for a server on a network that is not the team&apos;s:{" "}
                <code className="font-mono">dw-register CODE</code>. Codes are shown once.
              </>
            )}
          </p>
        </div>
        {canWrite && (
          <div className="flex items-end gap-2">
            <label className="text-xs text-muted-foreground">
              Hours
              <Input className="w-20" value={hours} onChange={(e) => setHours(e.target.value)} />
            </label>
            <label className="text-xs text-muted-foreground">
              Uses
              <Input className="w-20" value={uses} onChange={(e) => setUses(e.target.value)} />
            </label>
            <Button variant="outline" disabled={busy} onClick={() => void make()}>
              <KeyRound className="w-4 h-4 mr-1" />
              New code
            </Button>
          </div>
        )}
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      {fresh?.code && (
        <div className="rounded-md border px-4 py-3">
          <div className="text-xs text-muted-foreground">
            New code (write it down: it will not be shown again)
          </div>
          <div className="font-mono text-2xl tracking-widest">{fresh.code}</div>
          <div className="text-xs text-muted-foreground">
            {fresh.uses_left} uses, until {when(fresh.expires_at)}
          </div>
        </div>
      )}

      <div className="rounded-md border overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="px-3 py-2 text-left">Made</th>
              <th className="px-3 py-2 text-left">Uses left</th>
              <th className="px-3 py-2 text-left">Runs out</th>
              <th className="px-3 py-2 text-left">Last used</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {live.map((c) => (
              <tr key={c.id} className="border-t">
                <td className="px-3 py-2">{when(c.created_at)}</td>
                <td className="px-3 py-2">{c.uses_left}</td>
                <td className="px-3 py-2">{when(c.expires_at)}</td>
                <td className="px-3 py-2 text-muted-foreground">{when(c.last_used_at)}</td>
                <td className="px-3 py-2 text-right">
                  {canWrite && (
                    <Button variant="ghost" size="sm" onClick={() => void remove(c.id)}>
                      <Trash2 className="w-4 h-4" />
                      <span className="sr-only">Take this code back</span>
                    </Button>
                  )}
                </td>
              </tr>
            ))}
            {live.length === 0 && (
              <tr>
                <td colSpan={5} className="px-3 py-4 text-center text-muted-foreground">
                  No codes that still work.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
