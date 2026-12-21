// frontend/app/(authed)/admin/authoring/page.tsx
//
// One menu link for the older authoring pages (menu plan, Tim 2026-12-18):
// they are kept for now and will be simplified later.

"use client";

import Link from "next/link";

import { useAppShell } from "@/components/shell/AppShellContext";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";

const PAGES = [
  { href: "/admin/experiences", title: "Experiences", text: "Scenario drafts and their lifecycle (draft to operational)." },
  { href: "/targets", title: "Targets", text: "Target machines that experiences provision." },
  { href: "/sensors", title: "Sensors", text: "Sensors that collect evidence during an experience." },
  { href: "/admin/frameworks", title: "Frameworks", text: "MITRE ATT&CK and the other skill frameworks." },
];

export default function AuthoringPage() {
  const { capabilities } = useAppShell();
  const allowed = capabilities.includes("*") || capabilities.includes("platform:admin");

  if (!allowed) {
    return <p className="p-6 text-sm text-comp-text-dim">Only the admin can open the authoring pages.</p>;
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4 p-6">
      <SectionHead label="Authoring (old)" />
      <p className="text-sm text-comp-text-dim">
        The older authoring pages. They still work and will be simplified later.
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        {PAGES.map((page) => (
          <Link key={page.href} href={page.href} className="block">
            <Panel>
              <PanelBody>
                <div className="font-medium">{page.title}</div>
                <p className="mt-1 text-sm text-comp-text-dim">{page.text}</p>
              </PanelBody>
            </Panel>
          </Link>
        ))}
      </div>
    </div>
  );
}
