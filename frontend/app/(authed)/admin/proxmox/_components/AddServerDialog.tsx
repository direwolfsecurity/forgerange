"use client";

// Add server: one way in for every kind of Proxmox server. Practice servers and
// the grey core have their own setup, so those go there. A student team's server
// is set up here: address, certificate and root password, the list of changes,
// then the team's bridge, ForgeRange's own login, one login and lockdown in one go.
//
// The password stays in this window until it closes. It is sent with each step
// and never saved.

import Link from "next/link";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { HostKey } from "@/lib/api/coreBuilds";
import type { LockdownResult, TeamServer, TeamServerDownloads, TeamServerLook } from "@/lib/api/teamProxmox";
import type { NodeRole } from "@/lib/proxmox/roles";
import type { Team } from "@/lib/types";
import { LockdownDone } from "./LockdownPanel";

type Step = "kind" | "address" | "login" | "list" | "running" | "added" | "done";

const KINDS: { value: NodeRole; label: string; help: string }[] = [
  { value: "practice", label: "Practice labs", help: "Students press Play, and a lab is built here for them." },
  { value: "blue", label: "A student team", help: "The team builds and defends its own servers here." },
  { value: "red", label: "The red team", help: "The attackers build and work from here." },
  { value: "infrastructure", label: "The range itself", help: "The range's own services: internet, scoring, control." },
];

const BRIDGE = "vmbr1";
const selectStyle = "h-9 w-full rounded-md border border-input bg-popover px-3 text-sm text-popover-foreground";

export function AddServerDialog({
  server,
  onClose,
  onChanged,
  onPractice,
  onByHand,
  onGreyCore,
}: {
  /** A team server that is in the list but not set up yet; null for a new one. */
  server: TeamServer | null;
  onClose: () => void;
  onChanged: () => void;
  onPractice: () => void;
  onByHand: (role: NodeRole) => void;
  onGreyCore: () => void;
}) {
  const site = window.location.origin;
  const https = window.location.protocol === "https:";

  const [step, setStep] = useState<Step>(server ? "address" : "kind");
  const [rangeItself, setRangeItself] = useState(false);
  const [ip, setIp] = useState(server?.address ?? "");
  const [name, setName] = useState(server?.name ?? "");
  const [teams, setTeams] = useState<Team[]>([]);
  const [teamId, setTeamId] = useState("");
  const [fingerprint, setFingerprint] = useState("");
  const [hostKey, setHostKey] = useState<HostKey | null>(null);
  const [password, setPassword] = useState("");
  const [oneLogin, setOneLogin] = useState(https);
  const [look, setLook] = useState<TeamServerLook | null>(null);
  const [card, setCard] = useState("");
  const [assetId, setAssetId] = useState<string | null>(null);
  const [doing, setDoing] = useState("");
  const [finished, setFinished] = useState<string[]>([]);
  // One login could not be turned on: why, and the command that fixes it by hand.
  const [loginProblem, setLoginProblem] = useState<{ error: string; command: string } | null>(null);
  const [result, setResult] = useState<LockdownResult | null>(null);
  const [ubuntu, setUbuntu] = useState(true);
  const [kali, setKali] = useState(false);
  // Why the flag helper could not be installed: "" when it was, null when it was not tried.
  const [helperProblem, setHelperProblem] = useState<string | null>(null);
  const [downloads, setDownloads] = useState<TeamServerDownloads | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (server) return;
    api
      .listTeams()
      .then((t) => setTeams(t ?? []))
      .catch(() => setTeams([]));
  }, [server]);

  const where = { ip: ip.trim(), name: name.trim(), ...(teamId ? { team_id: teamId } : {}) };
  const login = { username: "root@pam", password, fingerprint };
  const hasTeam = !!teamId || !!server?.team_name;

  async function attempt(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work");
    } finally {
      setBusy(false);
    }
  }

  const connect = () =>
    attempt(async () => {
      setFingerprint((await api.readFingerprint(where.ip)).fingerprint);
      // For one login's certificate step and the flag helper. A server without SSH can still be set up.
      setHostKey(await api.readHostKey(where.ip).catch(() => null));
      setStep("login");
    });

  const justAdd = () =>
    attempt(async () => {
      await api.justAddTeamServer(where);
      onChanged();
      setStep("added");
    });

  async function readServer(withOneLogin: boolean) {
    const seen = await api.lookAtTeamServer({ ...where, ...login, one_login: withOneLogin });
    setLook(seen);
    setCard(seen.bridge.cards.length === 1 ? seen.bridge.cards[0] : "");
    setStep("list");
  }

  const showList = () => attempt(() => readServer(oneLogin));

  async function setUp(withOneLogin: boolean) {
    if (!look) return;
    setStep("running");
    setBusy(true);
    setError(null);
    const steps = assetId ? [...finished] : [];
    const did = (text: string) => {
      steps.push(text);
      setFinished([...steps]);
    };
    try {
      let id = assetId;
      if (!id) {
        setDoing("Adding the server and getting it ready");
        const begun = await api.startTeamServer({ ...where, ...login, ...(card ? { bridge_card: card } : {}) });
        onChanged();
        begun.done.forEach(did);
        if (begun.error) throw new Error(begun.error);
        id = begun.asset_id;
        setAssetId(id);
      }
      if (withOneLogin) {
        setDoing("Turning on One login");
        const on = await api.turnOnOneLogin(id, {
          ...login,
          site,
          ...(hostKey ? { ssh_fingerprint: hostKey.fingerprint } : {}),
        });
        if (!on.on) {
          // Lockdown is different without it, so show that list before going on.
          setLoginProblem(on);
          setOneLogin(false);
          await readServer(false);
          return;
        }
        did("One login is on");
        setOneLogin(true);
        setLoginProblem(null);
      }
      // Also with nothing left to change: ForgeRange then knows the server is locked down.
      setDoing("Locking the server down");
      setResult(await api.lockTeamServer(id, { ...login, plan: look.plan.key }));
      if (https && hostKey) {
        setDoing("Installing the flag helper");
        // Like the downloads below: never stop here, the passwords above have to be shown.
        const helper = await api
          .installFlagHelper(id, { password, ssh_fingerprint: hostKey.fingerprint, site })
          .catch((err: unknown) => ({ installed: false, error: err instanceof Error ? err.message : "It did not work" }));
        setHelperProblem(helper.installed ? "" : helper.error);
        if (helper.installed) did("The flag helper is running");
      }
      if (ubuntu) {
        setDoing("Starting the downloads");
        // The server is set up by now, and the passwords above have to be shown: never stop here.
        const failed = (err: unknown) => ({
          started: [],
          already: [],
          failed: [err instanceof Error ? err.message : "The downloads could not be started"],
        });
        setDownloads(await api.downloadToTeamServer({ ...where, ...login, kali }).catch(failed));
      }
      setPassword("");
      onChanged();
      setStep("done");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Setup stopped");
      setStep("list");
    } finally {
      setDoing("");
      setBusy(false);
    }
  }

  const tryOneLoginAgain = () =>
    attempt(async () => {
      setOneLogin(true);
      setLoginProblem(null);
      await readServer(true);
    });

  function another() {
    setStep("address");
    setIp("");
    setName("");
    setTeamId("");
    setFingerprint("");
    setHostKey(null);
    setPassword("");
    setOneLogin(https);
    setLook(null);
    setCard("");
    setAssetId(null);
    setFinished([]);
    setLoginProblem(null);
    setResult(null);
    setHelperProblem(null);
    setDownloads(null);
    setError(null);
  }

  // New passwords are shown once: a click beside the window must not lose them, or a setup half way.
  const keepOpen = (e: Event) => {
    if (busy || step === "running" || step === "done") e.preventDefault();
  };
  // Setup does these itself when asked to, so they aren't left for the teacher.
  const covered = [
    ...(card ? [`The bridge ${BRIDGE} is missing.`] : []),
    ...(ubuntu ? ["No installer ISOs on local.", "No container templates on local."] : []),
  ];
  const byHand = (look?.plan.by_hand ?? []).filter((t) => !covered.includes(t));
  const needsCard = !!look?.bridge.missing && look.bridge.cards.length > 0 && !card && !assetId;

  return (
    <Dialog open onOpenChange={(open) => (open || busy ? undefined : onClose())}>
      <DialogContent
        className="sm:max-w-2xl max-h-[85vh] overflow-y-auto"
        onInteractOutside={keepOpen}
        onEscapeKeyDown={keepOpen}
      >
        <DialogHeader>
          <DialogTitle>
            {step === "kind" ? "Add server" : server ? `Set up ${server.name}` : "Add a student team's server"}
          </DialogTitle>
        </DialogHeader>

        {step === "kind" && (
          <div className="space-y-3 text-sm">
            <p>What is this Proxmox server for?</p>
            <div className="grid gap-2 sm:grid-cols-2">
              {KINDS.map((k) => (
                <button
                  key={k.value}
                  type="button"
                  className="rounded-md border px-3 py-2 text-left hover:border-foreground/40"
                  onClick={() => {
                    setRangeItself(k.value === "infrastructure");
                    if (k.value === "practice") onPractice();
                    if (k.value === "blue") setStep("address");
                    if (k.value === "red") onByHand("red");
                  }}
                >
                  <span className="font-medium">{k.label}</span>
                  <span className="block text-xs text-muted-foreground">{k.help}</span>
                </button>
              ))}
            </div>
            {rangeItself && (
              <div className="space-y-2 rounded-md border px-3 py-3">
                <p>Are the range&apos;s services already on it?</p>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" onClick={onGreyCore}>
                    No, build them
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => onByHand("infrastructure")}>
                    Yes, only add it
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}

        {step === "address" && (
          <form
            id="as-address"
            className="space-y-3 text-sm"
            onSubmit={(e) => {
              e.preventDefault();
              void connect();
            }}
          >
            <p>A server with Proxmox VE 8 or 9 on it. Nothing is changed until you have seen the list of changes.</p>
            <div className="space-y-1">
              <Label htmlFor="as-ip">IP address</Label>
              <Input id="as-ip" value={ip} disabled={!!server} onChange={(e) => setIp(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="as-name">Name</Label>
              <Input
                id="as-name"
                value={name}
                disabled={!!server}
                placeholder="its Proxmox name"
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            {server ? (
              <p>Team: {server.team_name ?? "none yet. You can give it to a team later."}</p>
            ) : (
              <div className="space-y-1">
                <Label htmlFor="as-team">Team</Label>
                <select id="as-team" className={selectStyle} value={teamId} onChange={(e) => setTeamId(e.target.value)}>
                  <option value="">No team yet</option>
                  {teams.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </select>
                <p className="text-xs text-muted-foreground">You can also make teams later and give them the server then.</p>
              </div>
            )}
          </form>
        )}

        {step === "login" && (
          <form
            id="as-login"
            className="min-w-0 space-y-3 text-sm"
            onSubmit={(e) => {
              e.preventDefault();
              void showList();
            }}
          >
            <div className="space-y-1">
              <p>{where.ip} answered. Is this really your server? Its certificate (SHA-256):</p>
              <code className="block break-all text-xs">{fingerprint}</code>
              <p className="text-muted-foreground">
                Compare it with the server&apos;s own page: the node, then System, then Certificates.
              </p>
            </div>
            {https && hostKey && (
              <div className="space-y-1">
                <p>And its SSH key:</p>
                <code className="block break-all text-xs">{hostKey.fingerprint}</code>
                <p className="text-muted-foreground">
                  To compare, run <code>{hostKey.check_command}</code> in the server&apos;s shell.
                </p>
              </div>
            )}
            <div className="space-y-1">
              <Label htmlFor="as-pw">Password of root</Label>
              <Input
                id="as-pw"
                type="password"
                autoComplete="off"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                Used for this setup only. ForgeRange never saves it, and makes its own login, which can read and take snapshots.
              </p>
            </div>
            {https ? (
              <label className="flex items-start gap-2">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={oneLogin}
                  onChange={(e) => setOneLogin(e.target.checked)}
                />
                <span>
                  One login: students open this server from ForgeRange without a second password. They have to use
                  ForgeRange at <b>{site}</b>.
                </span>
              </label>
            ) : (
              <p className="text-muted-foreground">
                One login needs ForgeRange on HTTPS. You can turn it on later. Until then, lockdown makes Proxmox
                passwords for the team&apos;s players.
              </p>
            )}
          </form>
        )}

        {step === "list" && look && (
          <div className="min-w-0 space-y-4 text-sm">
            {loginProblem && (
              <div role="alert" className="space-y-2 rounded-md border border-amber-500/50 px-3 py-2">
                <p className="font-medium">One login could not be turned on, so it is still off.</p>
                <p className="break-words">{loginProblem.error}</p>
                {loginProblem.command && (
                  <>
                    <p>Most often this helps. Run it as root in the shell of {where.ip}, then try again:</p>
                    <code className="block break-all rounded bg-muted px-2 py-1 text-xs">{loginProblem.command}</code>
                  </>
                )}
                <p>Or go on without it, with the list below, and turn it on later.</p>
              </div>
            )}
            {look.in_use && !assetId && (
              <div className="rounded-md border border-amber-500/50 px-3 py-2">
                <p className="font-medium">This server is already in use.</p>
                <p>
                  It has {look.guests} VMs and containers. Read the list first, or press <b>Just add it</b> and set it
                  up later. No VM or container is stopped, moved to another network or deleted.
                </p>
              </div>
            )}
            {look.plan.blocked ? (
              <p role="alert" className="text-destructive">
                {look.plan.blocked}
              </p>
            ) : (
              <>
                {look.bridge.missing && look.bridge.cards.length > 0 && (
                  <div className="space-y-1">
                    <Label htmlFor="as-card">Which network card goes to the team&apos;s firewall?</Label>
                    <select id="as-card" className={selectStyle} value={card} onChange={(e) => setCard(e.target.value)}>
                      <option value="">Pick one</option>
                      {look.bridge.cards.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
                {look.bridge.missing && look.bridge.cards.length === 0 && (
                  <p>
                    There is no free network card for the team&apos;s network ({BRIDGE}), so that part is skipped. The
                    students can&apos;t connect their VMs until it is there.
                  </p>
                )}
                <section>
                  <h3 className="font-medium">What will happen, in this order</h3>
                  <ol className="mt-1 list-decimal space-y-1 pl-6 break-words">
                    {!assetId && <li>Add the server to ForgeRange</li>}
                    {!assetId && card && (
                      <li>
                        Make the team&apos;s network {BRIDGE} on {card}
                      </li>
                    )}
                    {!assetId && <li>Make ForgeRange&apos;s own login, to read and take snapshots</li>}
                    {oneLogin && <li>Turn on One login{hostKey && ", and make the server trust the range's certificate"}</li>}
                    {look.plan.steps.map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                    {https && hostKey && <li>Install the flag helper, which puts event flags on the team&apos;s boxes</li>}
                    {ubuntu && <li>Start the downloads below</li>}
                  </ol>
                </section>
                <section className="space-y-1">
                  <h3 className="font-medium">Something to build with</h3>
                  <label className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      className="mt-1"
                      checked={ubuntu}
                      onChange={(e) => {
                        setUbuntu(e.target.checked);
                        if (!e.target.checked) setKali(false);
                      }}
                    />
                    <span>Ubuntu Server 24.04: the installer and the container template (about 4 GB)</span>
                  </label>
                  <label className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      className="mt-1"
                      checked={kali}
                      disabled={!ubuntu}
                      onChange={(e) => setKali(e.target.checked)}
                    />
                    <span>Kali installer too (about 5 GB more)</span>
                  </label>
                  <p className="text-xs text-muted-foreground">
                    The server downloads them itself, so it needs the internet. Without it, setup still finishes.
                  </p>
                </section>
                {byHand.length > 0 && (
                  <section>
                    <h3 className="font-medium text-amber-500">Left for you to do by hand</h3>
                    <ul className="mt-1 list-disc space-y-1 pl-5 break-words">
                      {byHand.map((t, i) => (
                        <li key={i}>{t}</li>
                      ))}
                    </ul>
                  </section>
                )}
              </>
            )}
          </div>
        )}

        {(step === "running" || step === "done") && finished.length > 0 && (
          <ul className="space-y-1 text-sm">
            {finished.map((t, i) => (
              <li key={i}>✓ {t}</li>
            ))}
          </ul>
        )}
        {step === "running" && (
          <p role="status" className="text-sm">
            {doing}… Leave this window open.
          </p>
        )}

        {step === "added" && (
          <div role="status" className="space-y-2 text-sm">
            <p className="text-base font-medium">Added. Nothing on the server was changed.</p>
            <p>When you are ready, press Set up in its row under Team servers.</p>
          </div>
        )}

        {step === "done" && (
          <div className="min-w-0 space-y-4">
            {result && <LockdownDone result={result} />}
            {!result?.failed && (
              <section className="space-y-1 text-sm">
                <h3 className="font-medium">What&apos;s next</h3>
                <ul className="list-disc space-y-1 pl-5">
                  {!hasTeam && (
                    <li>
                      Give the server to a team: open the team under{" "}
                      <Link className="underline" href="/admin/teams">
                        Teams
                      </Link>{" "}
                      and choose its equipment.
                    </li>
                  )}
                  {oneLogin ? (
                    <li>Students open the server from My team. Their account is made the first time.</li>
                  ) : (
                    <li>
                      {hasTeam
                        ? "Turn on One login when you can, then lock the server down again."
                        : "When the team has players, turn on One login or run Lock down again to make their accounts."}
                    </li>
                  )}
                  {helperProblem && (
                    <li className="break-words">
                      The flag helper is not installed: {helperProblem} You only need it for events. Install it later
                      from the server&apos;s ⋯ menu.
                    </li>
                  )}
                  {downloads && downloads.started.length > 0 && (
                    <li>
                      The server is downloading: {downloads.started.join(", ")}. Proxmox shows the progress under Tasks.
                    </li>
                  )}
                  {downloads?.failed.map((t, i) => (
                    <li key={`d${i}`}>Not downloaded. {t}. You can add it on the server&apos;s own page, under local.</li>
                  ))}
                  {byHand.map((t, i) => (
                    <li key={i}>By hand: {t}</li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        )}

        {error && (
          <div role="alert" className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
            {error}
          </div>
        )}

        <DialogFooter>
          {step === "address" && (
            <>
              {!server && (
                <Button variant="outline" disabled={busy || !where.ip} onClick={() => void justAdd()}>
                  Just add it
                </Button>
              )}
              <Button type="submit" form="as-address" disabled={busy || !where.ip}>
                {busy ? "Connecting…" : "Next"}
              </Button>
            </>
          )}
          {step === "login" && (
            <>
              <Button variant="ghost" disabled={busy} onClick={() => setStep("address")}>
                Back
              </Button>
              <Button type="submit" form="as-login" disabled={busy || !password}>
                {busy ? "Reading the server…" : "It matches: show me the changes"}
              </Button>
            </>
          )}
          {step === "list" && look && (
            <>
              {!assetId && !server && (
                <Button variant="outline" disabled={busy} onClick={() => void justAdd()}>
                  Just add it
                </Button>
              )}
              {loginProblem && (
                <Button variant="outline" disabled={busy} onClick={() => void tryOneLoginAgain()}>
                  Try One login again
                </Button>
              )}
              {error && (
                <Button variant="outline" disabled={busy} onClick={() => void showList()}>
                  Read the server again
                </Button>
              )}
              {!look.plan.blocked && (
                <Button disabled={busy || needsCard} onClick={() => void setUp(oneLogin)}>
                  {loginProblem ? "Go on without One login" : "Set it up"}
                </Button>
              )}
            </>
          )}
          {(step === "added" || step === "done") && (
            <>
              {!server && (
                <Button variant="outline" onClick={another}>
                  Add another like this
                </Button>
              )}
              <Button onClick={onClose}>Close</Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
