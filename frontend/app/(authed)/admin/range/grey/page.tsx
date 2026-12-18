"use client";

// Admin > Range > Grey control: greyctl, the range control server, without SSH.
// Shows the grey servers greyctl drives, its snapshots and exercises, the MQTT
// broker and the package mirror, and makes the changes ForgeRange's token may
// make. Reset to zero stays on the control server: sudo greyctl reset.
//
// Design rules: no green. A grey server that is fine is plain text; a problem
// gets the destructive colour and its own words.

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import type { GreyChange, GreyOverview } from "@/lib/api/greyctl";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canManageInfrastructure } from "@/lib/capabilities/infrastructure";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

function when(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export default function GreyControlPage() {
  const { capabilities } = useAppShell();
  const allowed = canManageInfrastructure(capabilities);
  const [data, setData] = useState<GreyOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [report, setReport] = useState<string[]>([]);
  const [snapName, setSnapName] = useState("");
  const [snapNote, setSnapNote] = useState("");

  const load = useCallback(async () => {
    try {
      setData(await api.greyOverview());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach ForgeRange");
    }
  }, []);

  useEffect(() => {
    if (!allowed) return;
    void load();
  }, [allowed, load]);

  async function change(name: string, run: () => Promise<GreyChange>, confirmText?: string) {
    if (confirmText && !window.confirm(confirmText)) return;
    setBusy(name);
    setError(null);
    try {
      const answer = await run();
      setReport(answer.report);
      setData(answer.overview);
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work");
    } finally {
      setBusy(null);
    }
  }

  if (!allowed) {
    return <div className="p-6 text-sm text-comp-text-dim">Only range admins can use grey control.</div>;
  }

  return (
    <div className="p-6 space-y-6 max-w-6xl">
      <div>
        <Link
          href="/admin/range"
          className="inline-flex items-center gap-1 font-comp-mono text-xs text-comp-text-dim hover:text-comp-text"
        >
          <ArrowLeft className="w-3 h-3" /> Range
        </Link>
        <div className="flex items-center justify-between mt-2">
          <h1 className="font-comp-display text-2xl text-comp-text">Grey control</h1>
          <Button size="sm" variant="outline" onClick={() => void load()} disabled={busy !== null}>
            <RefreshCw className="w-4 h-4 mr-1" /> Refresh
          </Button>
        </div>
        <p className="mt-1 text-sm text-comp-text-dim">
          The fake internet: GeoIP, whois, DNS, the registrar, MQTT and the package mirror, through greyctl.
          A change waits until every grey server is done, which can take a few minutes.
        </p>
        <p className="mt-1 text-sm text-comp-text-dim">
          This page runs the <strong>live range&apos;s</strong> grey core, the one already built
          {data?.url ? <> (control server <code className="font-comp-mono">{data.url}</code>)</> : null}. Nothing
          here builds a core: that is the &quot;Build the grey core&quot; button on Proxmox Nodes, for a new or test
          server.
        </p>
      </div>

      {error && (
        <p className="text-sm text-destructive" role="alert">
          {error}
        </p>
      )}

      {data && !data.configured && (
        <Panel>
          <PanelBody className="text-sm text-comp-text-dim space-y-2">
            <p>greyctl is not set up in ForgeRange. On the control server make a token:</p>
            <pre className="font-comp-mono text-xs bg-comp-panel-alt rounded p-2">
              sudo greyctl token add forgerange exercise
            </pre>
            <p>
              Then put <code>FORGERANGE_GREYCTL_URL=https://172.16.12.40:8443</code>,{" "}
              <code>FORGERANGE_GREYCTL_TOKEN</code> and <code>FORGERANGE_GREYCTL_CA</code> (the range CA file) in
              ForgeRange&apos;s .env and restart it.
            </p>
          </PanelBody>
        </Panel>
      )}

      {data?.configured && data.info && (
        <>
          <div className="space-y-3">
            <SectionHead label="Grey servers" />
            <Panel>
              <PanelBody>
                <table className="w-full text-sm">
                  <tbody>
                    {Object.entries(data.info.targets).map(([name, state]) => (
                      <tr key={name} className="border-t border-comp-line first:border-t-0">
                        <td className="py-1.5 pr-4 font-comp-mono">{name}</td>
                        <td className={`py-1.5 ${state.startsWith("PROBLEM") ? "text-destructive" : "text-comp-text"}`}>
                          {state}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="mt-3 text-xs text-comp-text-faint">
                  greyctl {data.info.version} · last change {when(data.info.changed_at)} ·{" "}
                  {data.info.teams.length} teams, {data.info.domains.length} domains added through greyctl ·{" "}
                  {data.info.zero_saved ? "clean core (zero) saved" : "zero is NOT saved yet"}
                </p>
                <Button
                  size="sm"
                  variant="outline"
                  className="mt-3"
                  disabled={busy !== null}
                  onClick={() => void change("apply", () => api.greyApply())}
                >
                  {busy === "apply" ? "Sending…" : "Send everything to the grey servers again"}
                </Button>
              </PanelBody>
            </Panel>
          </div>

          <div className="space-y-3">
            <SectionHead label="Snapshots" count={data.snapshots.length} />
            <Panel>
              <PanelBody className="space-y-4">
                <table className="w-full text-sm">
                  <thead className="text-left text-comp-text-dim">
                    <tr>
                      <th className="py-1 pr-4">Name</th>
                      <th className="py-1 pr-4">Saved</th>
                      <th className="py-1 pr-4">Note</th>
                      <th className="py-1 pr-4">Registrar domains</th>
                      <th className="py-1" />
                    </tr>
                  </thead>
                  <tbody>
                    {data.snapshots.map((s) => (
                      <tr key={s.name} className="border-t border-comp-line">
                        <td className="py-1.5 pr-4 font-comp-mono">{s.name}</td>
                        <td className="py-1.5 pr-4">{when(s.saved_at)}</td>
                        <td className="py-1.5 pr-4 text-comp-text-dim">{s.note || "—"}</td>
                        <td className="py-1.5 pr-4 font-comp-mono">{s.registrar_domains ?? "—"}</td>
                        <td className="py-1.5 text-right">
                          {s.name === "zero" ? (
                            <span className="text-xs text-comp-text-faint">on the control server only</span>
                          ) : (
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={busy !== null}
                              onClick={() =>
                                void change(
                                  "restore",
                                  () => api.greyRestoreSnapshot(s.name),
                                  `Put the whole fake internet back to ${s.name}? Domains students registered since then are removed.`,
                                )
                              }
                            >
                              Restore
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="grid gap-2 sm:grid-cols-[12rem_1fr_auto] items-end">
                  <Input
                    placeholder="before-lab4"
                    value={snapName}
                    onChange={(e) => setSnapName(e.target.value.toLowerCase())}
                    aria-label="Snapshot name"
                  />
                  <Input placeholder="Note" value={snapNote} onChange={(e) => setSnapNote(e.target.value)} aria-label="Note" />
                  <Button
                    size="sm"
                    disabled={busy !== null || !snapName}
                    onClick={() =>
                      void change("save", async () => {
                        const answer = await api.greySaveSnapshot(snapName, snapNote);
                        setSnapName("");
                        setSnapNote("");
                        return answer;
                      })
                    }
                  >
                    {busy === "save" ? "Saving…" : "Save a snapshot"}
                  </Button>
                </div>
                <p className="text-xs text-comp-text-faint">
                  A snapshot holds greyctl&apos;s teams and domains, every registrar domain and the MQTT mode. Not CA
                  certificates, MQTT logins or VMs. A defense event saves its own when it starts.
                </p>
              </PanelBody>
            </Panel>
          </div>

          {data.exercises.length > 0 && (
            <div className="space-y-3">
              <SectionHead label="Exercises" count={data.exercises.length} />
              <Panel>
                <PanelBody>
                  <ul className="text-sm space-y-1">
                    {data.exercises.map((x) => (
                      <li key={x.tag}>
                        <span className="font-comp-mono">{x.tag}</span>: {x.teams.join(", ") || "no teams"}
                        {x.domains.length > 0 && ` · ${x.domains.join(", ")}`}
                      </li>
                    ))}
                  </ul>
                </PanelBody>
              </Panel>
            </div>
          )}

          <div className="grid gap-6 md:grid-cols-2">
            <div className="space-y-3">
              <SectionHead label="MQTT broker" />
              <Panel>
                <PanelBody className="space-y-3 text-sm">
                  {data.mqtt ? (
                    <>
                      <p>
                        Mode <span className="font-comp-mono">{data.mqtt.mode}</span> · anonymous read{" "}
                        <span className="font-comp-mono">{data.mqtt.anonymous_read}</span>
                      </p>
                      <div className="flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={busy !== null}
                          onClick={() =>
                            void change("mqtt", () =>
                              api.greySetMqtt({ mode: data.mqtt?.mode === "secure" ? "open" : "secure" }),
                            )
                          }
                        >
                          Switch to {data.mqtt.mode === "secure" ? "open" : "secure"}
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={busy !== null}
                          onClick={() =>
                            void change("mqtt", () =>
                              api.greySetMqtt({ anonymous_read: data.mqtt?.anonymous_read === "yes" ? "no" : "yes" }),
                            )
                          }
                        >
                          Anonymous read {data.mqtt.anonymous_read === "yes" ? "off" : "on"}
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={busy !== null}
                          onClick={() => void change("mqtt", () => api.greyClearMqtt())}
                        >
                          Forget retained messages
                        </Button>
                      </div>
                    </>
                  ) : (
                    <p className="text-comp-text-dim">Not set up on the control server (MQTT= in control.conf).</p>
                  )}
                </PanelBody>
              </Panel>
            </div>
            <div className="space-y-3">
              <SectionHead label="Package mirror" />
              <Panel>
                <PanelBody className="space-y-3 text-sm">
                  {data.mirror ? (
                    <>
                      <p>
                        {data.mirror.offline === "yes"
                          ? "Closed: mirror.lab never asks the internet."
                          : "Open: mirror.lab fetches what it does not have."}
                        {data.mirror.cache && ` Cache ${data.mirror.cache}.`}
                      </p>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busy !== null}
                        onClick={() =>
                          void change("mirror", () => api.greySetMirror(data.mirror?.offline === "yes" ? "no" : "yes"))
                        }
                      >
                        {data.mirror.offline === "yes" ? "Open the mirror" : "Close the mirror"}
                      </Button>
                    </>
                  ) : (
                    <p className="text-comp-text-dim">Not set up on the control server (MIRROR= in control.conf).</p>
                  )}
                </PanelBody>
              </Panel>
            </div>
          </div>
        </>
      )}

      {data?.configured && data.error && !data.info && (
        <p className="text-sm text-destructive">{data.error}</p>
      )}

      {report.length > 0 && (
        <div className="space-y-3">
          <SectionHead label="What greyctl did" />
          <Panel>
            <PanelBody>
              <pre className="font-comp-mono text-xs whitespace-pre-wrap text-comp-text-dim">{report.join("\n")}</pre>
            </PanelBody>
          </Panel>
        </div>
      )}

      <p className="text-xs text-comp-text-faint">
        Reset to the clean core (zero) is done on the control server: <code>sudo greyctl reset</code>.
      </p>
    </div>
  );
}
