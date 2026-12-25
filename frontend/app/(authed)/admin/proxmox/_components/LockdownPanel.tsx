"use client";

// The two lockdown screens in the permissions dialog: every change before it
// happens, and what happened, with the new accounts' passwords shown once.

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { LockdownPlan, LockdownResult } from "@/lib/api/teamProxmox";

export function LockdownConfirm(props: {
  plan: LockdownPlan;
  address: string;
  fingerprint: string;
  username: string;
  password: string;
  onUsername: (v: string) => void;
  onPassword: (v: string) => void;
  onSubmit: () => void;
}) {
  const { plan } = props;
  return (
    <form
      id="lockdown-login"
      className="min-w-0 space-y-4 text-sm"
      onSubmit={(e) => {
        e.preventDefault();
        props.onSubmit();
      }}
    >
      <p>
        No VM or container is stopped or deleted, and accounts are turned off, not deleted. Students can only use
        their new accounts afterwards. If any get a password, it is shown once, so be ready to hand it out.
      </p>
      <section>
        <h3 className="font-medium">What will change, in this order</h3>
        <ol className="mt-1 list-decimal space-y-1 pl-6 break-words">
          {plan.steps.map((s, i) => (
            <li key={i}>{s}</li>
          ))}
        </ol>
      </section>
      {plan.by_hand.length > 0 && (
        <section>
          <h3 className="font-medium text-amber-500">Lockdown doesn&apos;t fix these: do them by hand</h3>
          <ul className="mt-1 list-disc space-y-1 pl-5 break-words">
            {plan.by_hand.map((t, i) => (
              <li key={i}>{t}</li>
            ))}
          </ul>
        </section>
      )}
      <div className="space-y-1">
        <p>{props.address} presents this certificate (SHA-256):</p>
        <code className="block break-all text-xs">{props.fingerprint}</code>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor="ld-user">Proxmox login</Label>
          <Input id="ld-user" value={props.username} onChange={(e) => props.onUsername(e.target.value)} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="ld-pw">Password</Label>
          <Input
            id="ld-pw"
            type="password"
            autoComplete="off"
            value={props.password}
            onChange={(e) => props.onPassword(e.target.value)}
          />
          <p className="text-xs text-muted-foreground">Used once. ForgeRange never saves it.</p>
        </div>
      </div>
    </form>
  );
}

export function LockdownDone({ result }: { result: LockdownResult }) {
  const [copied, setCopied] = useState(false);
  const total = result.done.length + result.not_run.length + (result.failed ? 1 : 0);

  async function copy() {
    const text = result.passwords.map((p) => `${p.account}\t${p.password}`).join("\n");
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="min-w-0 space-y-4 text-sm">
      {result.failed ? (
        <div role="alert" className="space-y-1 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2">
          <p className="font-medium">
            Stopped after {result.done.length} of {total} changes.
          </p>
          <p className="break-words">
            This one failed: {result.failed}. {result.error}
          </p>
          <p>The changes before it stay. Fix the cause, then check permissions and lock down again.</p>
        </div>
      ) : (
        <p role="status" className="text-base font-medium">
          Done: {result.done.length} changes made.
        </p>
      )}

      {result.passwords.length > 0 && (
        <section className="space-y-2 rounded-md border border-amber-500/50 px-3 py-2">
          <h3 className="font-medium text-amber-500">Write these passwords down now</h3>
          <p>
            They are shown once and ForgeRange keeps no copy. At login, choose the realm &quot;Proxmox VE
            authentication server&quot; and leave out the part from the @. Students with one login turned on have no password here.
          </p>
          <div className="overflow-x-auto">
            <table className="w-full">
              <tbody>
                {result.passwords.map((p) => (
                  <tr key={p.account} className="border-t">
                    <td className="py-1 pr-4">{p.account}</td>
                    <td className="py-1 font-mono select-all">{p.password}</td>
                    <td className="py-1 pl-4 text-muted-foreground">{p.sure ? "" : "may not have been made"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Button type="button" size="sm" variant="outline" onClick={() => void copy()}>
            {copied ? "Copied" : "Copy all"}
          </Button>
        </section>
      )}
    </div>
  );
}
