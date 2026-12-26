"use client";

// Check one team server. It tries the saved login first. When there is none, or
// it can't read enough, it shows the server's certificate and asks for the root
// password: used for this check only, never saved. "Lock down" then lists every
// change and makes them after the password is typed again.

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LockdownConfirm, LockdownDone } from "./LockdownPanel";
import { api } from "@/lib/api";
import type { FindingLevel, LockdownPlan, LockdownReport, LockdownResult, TeamServer } from "@/lib/api/teamProxmox";
import { cn } from "@/lib/utils";

const SECTIONS: { level: FindingLevel; title: string; tone: string }[] = [
  { level: "fix", title: "Different from lockdown", tone: "text-destructive" },
  { level: "unknown", title: "Could not be read", tone: "text-destructive" },
  { level: "look", title: "Worth a look", tone: "text-amber-500" },
  { level: "ok", title: "As expected", tone: "text-foreground" },
];

const KIND = {
  root: "root",
  forgerange: "ForgeRange",
  instructor: "backup instructor",
  admin: "administrator",
  helper: "teacher, through ForgeRange",
  team: "on the team",
  other: "not on the team",
} as const;

export function PermissionsCheckDialog({ server, onClose }: { server: TeamServer; onClose: () => void }) {
  const [busy, setBusy] = useState(true);
  const [reason, setReason] = useState<string | null>(null);
  const [fingerprint, setFingerprint] = useState("");
  const [username, setUsername] = useState("root@pam");
  const [password, setPassword] = useState("");
  const [report, setReport] = useState<LockdownReport | null>(null);
  const [plan, setPlan] = useState<LockdownPlan | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [result, setResult] = useState<LockdownResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const started = useRef(false);

  const fail = (err: unknown) => setError(err instanceof Error ? err.message : "The check failed");

  const begin = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.checkTeamServer(server.asset_id);
      if (res.status === "done") {
        setReport(res.report);
        setPlan(res.plan);
      } else {
        setFingerprint((await api.readFingerprint(server.address ?? "")).fingerprint);
        setReason(res.reason);
      }
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }, [server]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void begin();
  }, [begin]);

  async function checkWithPassword() {
    setBusy(true);
    setError(null);
    try {
      const res = await api.checkTeamServer(server.asset_id, { username: username.trim(), password, fingerprint });
      if (res.status === "done") {
        setReport(res.report);
        setPlan(res.plan);
      }
    } catch (err) {
      fail(err);
    } finally {
      setPassword("");
      setBusy(false);
    }
  }

  async function openLockdown() {
    setError(null);
    setBusy(true);
    try {
      if (!fingerprint) setFingerprint((await api.readFingerprint(server.address ?? "")).fingerprint);
      setConfirming(true);
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  async function lockDown() {
    if (!plan) return;
    setBusy(true);
    setError(null);
    try {
      setResult(
        await api.lockTeamServer(server.asset_id, { username: username.trim(), password, fingerprint, plan: plan.key }),
      );
    } catch (err) {
      fail(err);
    } finally {
      setPassword("");
      setBusy(false);
    }
  }

  const askLogin = !report && reason !== null;
  const canLock = report !== null && plan !== null && !plan.blocked && plan.steps.length > 0;
  // New passwords are shown once: a click beside the window must not lose them, or a lockdown half way.
  const keepOpen = (e: Event) => {
    if ((confirming && busy) || result) e.preventDefault();
  };

  return (
    <Dialog open onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent
        className="sm:max-w-3xl max-h-[85vh] overflow-y-auto"
        onInteractOutside={keepOpen}
        onEscapeKeyDown={keepOpen}
      >
        <DialogHeader>
          <DialogTitle>
            {confirming ? "Lock down" : "Check permissions"}: {server.name}
          </DialogTitle>
        </DialogHeader>

        {busy && (
          <p role="status" className="text-sm text-muted-foreground">
            {confirming ? `Locking down ${server.address}. Keep this window open…` : `Reading ${server.address}…`}
          </p>
        )}

        {askLogin && (
          <form
            id="permissions-login"
            className="min-w-0 space-y-3 text-sm"
            onSubmit={(e) => {
              e.preventDefault();
              void checkWithPassword();
            }}
          >
            <p>{reason}</p>
            <div className="space-y-1">
              <p>{server.address} presents this certificate (SHA-256):</p>
              <code className="block break-all text-xs">{fingerprint}</code>
              <p className="text-muted-foreground">
                Check it matches the server&apos;s own page (the node, then System, then Certificates) before you type
                the password.
              </p>
            </div>
            <div className="space-y-1">
              <Label htmlFor="pc-user">Proxmox login</Label>
              <Input id="pc-user" value={username} onChange={(e) => setUsername(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="pc-pw">Password</Label>
              <Input
                id="pc-pw"
                type="password"
                autoComplete="off"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">Used for this check only. ForgeRange never saves it.</p>
            </div>
          </form>
        )}

        {report && !confirming && <Report report={report} />}
        {report && !confirming && plan?.blocked && <p className="text-sm">Lockdown can&apos;t run: {plan.blocked}</p>}
        {confirming && plan && !result && !busy && (
          <LockdownConfirm
            plan={plan}
            address={server.address ?? ""}
            fingerprint={fingerprint}
            username={username}
            password={password}
            onUsername={setUsername}
            onPassword={setPassword}
            onSubmit={() => void lockDown()}
          />
        )}
        {result && <LockdownDone result={result} />}
        {result?.report && <Report report={result.report} after />}

        {error && (
          <div role="alert" className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
            {error}
          </div>
        )}

        <DialogFooter>
          {askLogin && (
            <Button type="submit" form="permissions-login" disabled={busy || !password || !username.trim()}>
              The certificate matches: check
            </Button>
          )}
          {canLock && !confirming && (
            <Button variant="outline" disabled={busy} onClick={() => void openLockdown()}>
              Lock down…
            </Button>
          )}
          {confirming && !result && (
            <>
              <Button variant="outline" disabled={busy} onClick={() => setConfirming(false)}>
                Back
              </Button>
              <Button type="submit" form="lockdown-login" disabled={busy || !password || !username.trim()}>
                {plan?.steps.length === 1 ? "Make this change" : `Make these ${plan?.steps.length} changes`}
              </Button>
            </>
          )}
          {!busy && !askLogin && !report && <Button onClick={() => void begin()}>Try again</Button>}
          {((report && !confirming) || result) && <Button onClick={onClose}>Close</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Report({ report, after = false }: { report: LockdownReport; after?: boolean }) {
  const fixes = report.findings.filter((f) => f.level === "fix").length;
  const unread = report.findings.filter((f) => f.level === "unknown").length;
  return (
    <div className="min-w-0 space-y-4 text-sm">
      <div>
        <p className="text-base font-medium">
          {report.locked
            ? "This server matches lockdown."
            : [
                fixes > 0 && `${fixes} ${fixes === 1 ? "thing differs" : "things differ"} from lockdown.`,
                unread > 0 && `${unread} could not be read.`,
              ]
                .filter(Boolean)
                .join(" ")}
        </p>
        <p className="text-muted-foreground">
          {report.node}, Proxmox {report.version}, read as {report.login}.{" "}
          {after ? "Read again after lockdown." : "Nothing was changed."}
        </p>
      </div>

      {SECTIONS.map(({ level, title, tone }) => {
        const found = report.findings.filter((f) => f.level === level);
        if (found.length === 0) return null;
        return (
          <section key={level}>
            <h3 className={cn("font-medium", tone)}>{title}</h3>
            <ul className="mt-1 list-disc space-y-1 pl-5 break-words">
              {found.map((f, i) => (
                <li key={i}>{f.text}</li>
              ))}
            </ul>
          </section>
        );
      })}

      <Details title={`Accounts (${report.accounts.length})`} head={["Account", "Who", "Groups", "Tokens"]}>
        {report.accounts.map((a) => (
          <Row
            key={a.userid}
            cells={[
              a.enabled ? a.userid : `${a.userid} (off)`,
              KIND[a.kind],
              a.groups.join(", ") || "none",
              a.tokens.join(", ") || "none",
            ]}
          />
        ))}
      </Details>

      <Details title={`Permissions (${report.grants.length})`} head={["Path", "Who", "Role", "Lockdown"]}>
        {report.grants.map((g, i) => (
          <Row
            key={i}
            bad={!g.expected}
            cells={[g.path, `${g.who} (${g.type})`, g.role, g.expected ? "expected" : "not expected"]}
          />
        ))}
      </Details>

      <Details title={`VMs and containers (${report.guests.length})`} head={["Number", "Name", "Network", "Pool"]}>
        {report.guests.map((g) => (
          <Row
            key={g.vmid}
            cells={[
              String(g.vmid),
              `${g.name || "no name"} (${g.template ? "template" : `${g.kind}, ${g.status}`})`,
              g.cards === null
                ? "could not be read"
                : g.cards.map((c) => `${c.bridge || "nothing"}${c.tag === null ? "" : ` tag ${c.tag}`}`).join(", ") ||
                  "none",
              g.pool || "none",
            ]}
          />
        ))}
      </Details>
    </div>
  );
}

function Details({ title, head, children }: { title: string; head: string[]; children: React.ReactNode }) {
  return (
    <details>
      <summary className="cursor-pointer font-medium">{title}</summary>
      <div className="mt-2 overflow-x-auto rounded-md border">
        <table className="w-full text-xs">
          <thead className="bg-muted/40">
            <tr>
              {head.map((h) => (
                <th key={h} className="px-2 py-1 text-left">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>{children}</tbody>
        </table>
      </div>
    </details>
  );
}

function Row({ cells, bad = false }: { cells: string[]; bad?: boolean }) {
  return (
    <tr className={cn("border-t", bad && "text-destructive")}>
      {cells.map((c, i) => (
        <td key={i} className="px-2 py-1 align-top break-words">
          {c}
        </td>
      ))}
    </tr>
  );
}
