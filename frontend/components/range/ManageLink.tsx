"use client";

// "Manage it at": a device's management address as a link.
//   Proxmox (hypervisor)  -> https://ADDRESS:8006 in a new tab
//                            (or openUrl, which signs the student in first)
//   everything else       -> ssh://ADDRESS, which opens PuTTY on a PC that
//                            ran ssh-links.ps1 once (see SshLinksHelp)
// A copy button sits next to it for when links are not set up.

import { useState } from "react";
import { Check, Copy } from "lucide-react";

export function manageUrl(kind: string, address: string, user?: string | null): string {
  if (kind === "hypervisor") return `https://${address}:8006`;
  return user ? `ssh://${encodeURIComponent(user)}@${address}` : `ssh://${address}`;
}

export function ManageLink({
  kind,
  address,
  user,
  openUrl,
}: {
  kind: string;
  address: string | null | undefined;
  user?: string | null;
  openUrl?: string | null;
}) {
  const [copied, setCopied] = useState(false);
  if (!address) return <span>—</span>;
  const url = manageUrl(kind, address, user);
  const web = url.startsWith("https://");

  async function copy() {
    try {
      await navigator.clipboard.writeText(address ?? "");
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard blocked (plain http): the address is on screen anyway.
    }
  }

  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap">
      <a
        href={openUrl || url}
        target={web ? "_blank" : undefined}
        rel={web ? "noopener noreferrer" : undefined}
        title={web ? `Open ${url}` : `Open in PuTTY (${url})`}
        className="underline decoration-dotted underline-offset-4 hover:decoration-solid"
      >
        {address}
        {web && ":8006"}
      </a>
      <button
        type="button"
        onClick={() => void copy()}
        aria-label={`Copy ${address}`}
        title="Copy the address"
        className="p-1 opacity-60 hover:opacity-100"
      >
        {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
      </button>
    </span>
  );
}

export function SshLinksHelp({ className = "" }: { className?: string }) {
  return (
    <p className={`text-xs opacity-70 ${className}`}>
      Proxmox links open its web page. The other links open PuTTY once this PC is set up:
      download <a className="underline" href="/tools/ssh-links.ps1" download>ssh-links.ps1</a>,
      right-click it and pick <b>Run with PowerShell</b> (once per Windows user, no admin needed).
    </p>
  );
}
