"use client";

// Optional: a code from your phone at login, for teacher and admin accounts.
// Players never see this section.

import { useEffect, useState } from "react";

import { SectionHead } from "@/components/competition/SectionHead";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { plainError, type PhoneCodeState } from "@/lib/api/auth";

type Step =
  | { at: "idle" }
  | { at: "scan"; secret: string; picture: string }
  | { at: "saved"; codes: string[] };

export function PhoneCode() {
  const [state, setState] = useState<PhoneCodeState | null>(null);
  const [step, setStep] = useState<Step>({ at: "idle" });
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.phoneCode().then(setState).catch(() => setState(null));
  }, []);

  if (!state?.allowed) return null;

  async function run(e: React.FormEvent, work: () => Promise<void>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await work();
      setPassword("");
    } catch (err) {
      setError(plainError(err, "That did not work"));
    } finally {
      setCode("");
      setBusy(false);
    }
  }

  const begin = (e: React.FormEvent) =>
    run(e, async () => setStep({ at: "scan", ...(await api.startPhoneCode(password)) }));
  const confirm = (e: React.FormEvent) =>
    run(e, async () => {
      setStep({ at: "saved", codes: (await api.confirmPhoneCode(code)).recovery_codes });
      setState(await api.phoneCode());
    });
  const turnOff = (e: React.FormEvent) =>
    run(e, async () => {
      await api.turnOffPhoneCode(password, code);
      setState(await api.phoneCode());
    });

  const passwordBox = (
    <div className="space-y-1">
      <Label htmlFor="pc-password">Your password</Label>
      <Input
        id="pc-password"
        type="password"
        autoComplete="current-password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
    </div>
  );
  const codeBox = (
    <div className="space-y-1">
      <Label htmlFor="pc-code">Code from your phone</Label>
      <Input id="pc-code" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} />
    </div>
  );

  return (
    <section className="space-y-3">
      <SectionHead label="Phone code (optional)" />
      <div className="max-w-md space-y-3 text-sm">
        {step.at === "saved" ? (
          <div role="status" className="space-y-3">
            <p>
              Your phone code is on. Write these recovery codes down: they are shown once. Each one works one time, if
              you lose your phone.
            </p>
            <ul className="grid grid-cols-2 gap-1 font-comp-mono">
              {step.codes.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
            <Button size="sm" onClick={() => setStep({ at: "idle" })}>
              I saved them
            </Button>
          </div>
        ) : step.at === "scan" ? (
          <form onSubmit={confirm} className="space-y-3">
            <p>
              Scan this with an authenticator app, such as Google Authenticator or Microsoft Authenticator. Then type
              the code it shows.
            </p>
            {/* eslint-disable-next-line @next/next/no-img-element -- a data: picture made by the server */}
            <img src={step.picture} alt="QR code for your authenticator app" className="w-48 h-48 rounded" />
            <p className="text-comp-text-dim">
              Can&apos;t scan it? Type this key in the app:{" "}
              <span className="font-comp-mono break-all">{step.secret.match(/.{1,4}/g)?.join(" ")}</span>
            </p>
            {codeBox}
            <div className="flex gap-2">
              <Button type="submit" size="sm" disabled={busy || !code}>
                Turn it on
              </Button>
              <Button type="button" size="sm" variant="outline" onClick={() => setStep({ at: "idle" })}>
                Cancel
              </Button>
            </div>
          </form>
        ) : state.on ? (
          <form onSubmit={turnOff} className="space-y-3">
            <p>
              On. You need your phone each time you log in. {state.recovery_left} recovery code
              {state.recovery_left === 1 ? "" : "s"} left.
            </p>
            {passwordBox}
            {codeBox}
            <Button type="submit" size="sm" variant="outline" disabled={busy || !password || !code}>
              Turn it off
            </Button>
          </form>
        ) : (
          <form onSubmit={begin} className="space-y-3">
            <p>
              Off. Turn it on and logging in also asks for a code from an app on your phone, so a stolen password is not
              enough. It works without internet. Worth it if your login opens the teams&apos; servers.
            </p>
            {passwordBox}
            <Button type="submit" size="sm" variant="outline" disabled={busy || !password}>
              Set it up
            </Button>
          </form>
        )}
        {error && (
          <p role="alert" className="text-destructive">
            {error}
          </p>
        )}
      </div>
    </section>
  );
}
