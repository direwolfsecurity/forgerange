"use client";

// Browse a loaded catalog: search by ID or name, filter by kind, open an
// item to see its description and links (mitigations, detections,
// procedure examples, mappings to other catalogs).

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import {
  kindLabel,
  type FrameworkCatalog,
  type FrameworkItemDetail,
  type FrameworkItemRow,
  type FrameworkLinkRow,
} from "@/lib/api/frameworkCatalogs";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { ExternalLink } from "lucide-react";

const PAGE = 50;

// How a link reads, from the item's side.
const OUT_LABEL: Record<string, string> = {
  "in-tactic": "Tactic",
  "subtechnique-of": "Sub-technique of",
  "child-of": "Child of",
  childof: "Child of",
  mitigates: "Mitigates",
  detects: "Detects",
  uses: "Uses",
  "has-analytic": "Analytics",
  "uses-data-component": "Data components",
  "maps-to": "Maps to",
  engages: "Engages",
  "related-weakness": "Weaknesses",
  "related-attack-pattern": "Attack patterns",
  "has-member": "Members",
  "attributed-to": "Attributed to",
  targets: "Targets",
};
const IN_LABEL: Record<string, string> = {
  "in-tactic": "Techniques",
  "subtechnique-of": "Sub-techniques",
  "child-of": "Children",
  childof: "Children",
  mitigates: "Mitigations",
  detects: "Detections",
  uses: "Procedure examples (used by)",
  "has-analytic": "In detection",
  "uses-data-component": "Used by analytics",
  "maps-to": "Mapped from",
  engages: "Engage activities",
  "related-weakness": "Attack patterns (CAPEC)",
  "related-attack-pattern": "Weaknesses (CWE)",
  "has-member": "In category",
  "attributed-to": "Campaigns",
  targets: "Targeted by",
};

function groupLinks(links: FrameworkLinkRow[]): [string, FrameworkLinkRow[]][] {
  const map = new Map<string, FrameworkLinkRow[]>();
  for (const l of links) map.set(l.kind, [...(map.get(l.kind) ?? []), l]);
  return [...map.entries()];
}

function LinkGroups({
  links,
  labels,
  onOpen,
}: {
  links: FrameworkLinkRow[];
  labels: Record<string, string>;
  onOpen: (ref: string) => void;
}) {
  return (
    <>
      {groupLinks(links).map(([kind, rows]) => (
        <details key={kind} className="text-sm" open={rows.length <= 8}>
          <summary className="cursor-pointer font-medium">
            {labels[kind] ?? kind} ({rows.length})
          </summary>
          <ul className="mt-1 ml-4 space-y-1">
            {rows.map((l) => (
              <li key={`${kind}-${l.ref}`}>
                <button type="button" className="font-comp-mono hover:underline" onClick={() => onOpen(l.ref)}>
                  {l.ref}
                </button>{" "}
                {l.name ?? <span className="text-muted-foreground">(not loaded)</span>}
                {l.note && <p className="text-xs text-muted-foreground whitespace-pre-wrap">{l.note}</p>}
              </li>
            ))}
          </ul>
        </details>
      ))}
    </>
  );
}

export function CatalogBrowser({ catalogs }: { catalogs: FrameworkCatalog[] }) {
  const [key, setKey] = useState(catalogs[0]?.key ?? "attack");
  const [kind, setKind] = useState("");
  const [q, setQ] = useState("");
  const [retired, setRetired] = useState(false);
  const [offset, setOffset] = useState(0);
  const [rows, setRows] = useState<FrameworkItemRow[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [detail, setDetail] = useState<FrameworkItemDetail | null>(null);

  const catalog = catalogs.find((c) => c.key === key) ?? catalogs[0];

  useEffect(() => {
    const timer = setTimeout(() => {
      api
        .listFrameworkItems(key, { q: q.trim() || undefined, kind: kind || undefined, includeRetired: retired, offset, limit: PAGE })
        .then((out) => {
          setRows(out.items);
          setTotal(out.total);
          setError(null);
        })
        .catch((err) => setError(err instanceof Error ? err.message : "Could not search"));
    }, 250);
    return () => clearTimeout(timer);
  }, [key, kind, q, retired, offset]);

  async function open(ref: string) {
    const [k, ...rest] = ref.split(":");
    try {
      setDetail(await api.getFrameworkItem(k, rest.join(":")));
    } catch {
      setError(`${ref} is not loaded.`);
    }
  }

  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">Browse</h2>
      <div className="flex flex-wrap items-center gap-2">
        <select
          className="h-9 rounded-md border bg-background px-2 text-sm"
          value={key}
          onChange={(e) => {
            setKey(e.target.value);
            setKind("");
            setOffset(0);
          }}
        >
          {catalogs.map((c) => (
            <option key={c.key} value={c.key}>
              {c.name}
            </option>
          ))}
        </select>
        <select
          className="h-9 rounded-md border bg-background px-2 text-sm"
          value={kind}
          onChange={(e) => {
            setKind(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">Everything</option>
          {Object.entries(catalog?.kinds ?? {}).map(([k, n]) => (
            <option key={k} value={k}>
              {kindLabel(k)} ({n})
            </option>
          ))}
        </select>
        <Input
          className="w-64"
          placeholder="Search ID or name (T1046, phishing…)"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setOffset(0);
          }}
        />
        <label className="flex items-center gap-1 text-sm text-muted-foreground">
          <input type="checkbox" checked={retired} onChange={(e) => setRetired(e.target.checked)} />
          Show retired
        </label>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}

      <div className="rounded-md border overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-muted/40 text-left">
            <tr>
              <th className="px-3 py-2">ID</th>
              <th className="px-3 py-2">Name</th>
              <th className="px-3 py-2">Kind</th>
              <th className="px-3 py-2">Where</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.ref} className={`border-t ${r.deprecated || r.revoked || !r.in_latest ? "opacity-60" : ""}`}>
                <td className="px-3 py-1.5 font-comp-mono whitespace-nowrap">
                  <button type="button" className="hover:underline" onClick={() => void open(r.ref)}>
                    {r.external_id}
                  </button>
                </td>
                <td className="px-3 py-1.5">
                  {r.name}
                  {(r.deprecated || r.revoked) && (
                    <span className="ml-2 text-xs text-muted-foreground">{r.revoked ? "revoked" : "deprecated"}</span>
                  )}
                  {!r.in_latest && <span className="ml-2 text-xs text-muted-foreground">not in latest</span>}
                </td>
                <td className="px-3 py-1.5 text-muted-foreground">{kindLabel(r.kind, 1)}</td>
                <td className="px-3 py-1.5 text-xs text-muted-foreground">
                  {[...r.domains.map((d) => d.replace("-attack", "")), ...r.platforms].slice(0, 6).join(", ")}
                </td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={4} className="px-3 py-3 text-muted-foreground">
                  Nothing matches.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {total > PAGE && (
        <div className="flex items-center gap-2 text-sm">
          <Button size="sm" variant="outline" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
            Previous
          </Button>
          <span className="text-muted-foreground">
            {offset + 1}–{Math.min(offset + PAGE, total)} of {total.toLocaleString()}
          </span>
          <Button size="sm" variant="outline" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
            Next
          </Button>
        </div>
      )}

      <Dialog open={detail !== null} onOpenChange={(o) => !o && setDetail(null)}>
        <DialogContent className="sm:max-w-2xl max-h-[85vh] overflow-y-auto">
          {detail && (
            <>
              <DialogHeader>
                <DialogTitle>
                  <span className="font-comp-mono">{detail.ref}</span> {detail.name}
                </DialogTitle>
              </DialogHeader>
              <p className="text-xs text-muted-foreground">
                {kindLabel(detail.kind, 1)}
                {detail.parent && ` · under ${detail.parent}`}
                {detail.domains.length > 0 && ` · ${detail.domains.join(", ")}`}
                {detail.platforms.length > 0 && ` · ${detail.platforms.join(", ")}`}
                {(detail.deprecated || detail.revoked) && ` · ${detail.revoked ? "revoked" : "deprecated"}`}
                {!detail.in_latest && " · no longer in the catalog"}
                {detail.first_version && ` · since ${detail.first_version}`}
              </p>
              {detail.url && (
                <a href={detail.url} target="_blank" rel="noreferrer" className="inline-flex items-center text-sm hover:underline">
                  Open on MITRE&apos;s site <ExternalLink className="w-3 h-3 ml-1" />
                </a>
              )}
              {detail.description && <p className="text-sm whitespace-pre-wrap">{detail.description}</p>}
              <div className="space-y-2">
                <LinkGroups links={detail.links_out} labels={OUT_LABEL} onOpen={(r) => void open(r)} />
                <LinkGroups links={detail.links_in} labels={IN_LABEL} onOpen={(r) => void open(r)} />
                {detail.links_truncated && <p className="text-xs text-muted-foreground">Showing the first 300 links each way.</p>}
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </section>
  );
}
