// frontend/app/admin/targets/[target_id]/page.tsx
"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import {
  targets,
  Target,
  Industry,
  TargetService,
  TargetCve,
  TargetScoring,
  MitreMapping,
  ProxmoxMeta,
  IcsMeta,
} from "@/lib/api/targets";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from "@/components/ui/card";
import {
  Tabs,
  TabsList,
  TabsTrigger,
  TabsContent,
} from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import {
  ArrowLeft,
  MapPin,
  Server,
  Bug,
  ShieldCheck,
  Activity,
  Network,
  FileSearch,
} from "lucide-react";

export default function TargetDetailPage() {
  const params = useParams<{ target_id: string }>();
  const router = useRouter();
  const targetId = params?.target_id;

  const [target, setTarget] = useState<Target | null>(null);
  const [industries, setIndustries] = useState<Industry[]>([]);
  const [services, setServices] = useState<TargetService[]>([]);
  const [cves, setCves] = useState<TargetCve[]>([]);
  const [scoring, setScoring] = useState<TargetScoring | null>(null);
  const [mitre, setMitre] = useState<MitreMapping[]>([]);
  const [proxmoxMeta, setProxmoxMeta] = useState<ProxmoxMeta | null>(null);
  const [icsMeta, setIcsMeta] = useState<IcsMeta | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async (id: string) => {
    try {
      setLoading(true);
      setError(null);

      const [
        t,
        inds,
        svcs,
        cv,
        sc,
        mm,
        pm,
        im,
      ] = await Promise.allSettled([
        targets.get(id),
        targets.getIndustries(id),
        targets.getServices(id),
        targets.getCves(id),
        targets
          .getScoring(id)
          .then((v) => v)
          .catch(() => null),
        targets.getMitre(id),
        targets
          .getProxmox(id)
          .then((v) => v)
          .catch(() => null),
        targets
          .getIcs(id)
          .then((v) => v)
          .catch(() => null),
      ]);

      if (t.status === "fulfilled") setTarget(t.value);
      else
        setError(
          t.reason?.message || "Failed to load target",
        );

      if (inds.status === "fulfilled") setIndustries(inds.value);
      if (svcs.status === "fulfilled") setServices(svcs.value);
      if (cv.status === "fulfilled") setCves(cv.value);
      if (sc.status === "fulfilled" && sc.value) setScoring(sc.value);
      if (mm.status === "fulfilled") setMitre(mm.value);
      if (pm.status === "fulfilled" && pm.value) setProxmoxMeta(pm.value);
      if (im.status === "fulfilled" && im.value) setIcsMeta(im.value);
    } catch (err: unknown) {
  console.error("Error loading target detail:", err);
  const message =
    err instanceof Error ? err.message : "Failed to load target detail";
  setError(message);
}
 finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (typeof targetId === "string") {
      void loadAll(targetId);
    }
  }, [targetId]);

  const renderLocation = (t: Target) => {
    if (t.latitude == null || t.longitude == null) return "—";
    return `${t.latitude.toFixed(4)}, ${t.longitude.toFixed(4)}`;
  };

  if (!targetId) {
    return (
      <div className="p-8">
        <p className="text-sm text-fr-text-muted">Missing target id.</p>
      </div>
    );
  }

  return (
    <div className="p-8 space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Button
            variant="ghost"
            size="icon"
            onClick={() => router.push("/admin/targets")}
          >
            <ArrowLeft className="w-4 h-4" />
          </Button>
          <div>
            <h1 className="text-2xl font-bold">
              {target ? target.name : "Target Detail"}
            </h1>
            {target && (
              <p className="text-xs text-fr-text-muted">
                Type:{" "}
                <Badge
                  variant="outline"
                  className="uppercase text-[10px] align-middle"
                >
                  {target.target_type}
                </Badge>{" "}
                · ID:{" "}
                <span className="font-mono text-[10px]">
                  {target.id}
                </span>
              </p>
            )}
          </div>
        </div>
        {target && (
          <div className="flex flex-col items-end gap-1 text-xs">
            <div>
              Status:{" "}
              {target.is_active ? (
                <span className="rounded-full bg-emerald-500/10 px-2 py-0.5 text-emerald-300">
                  Active
                </span>
              ) : (
                <span className="rounded-full bg-slate-500/10 px-2 py-0.5 text-slate-300">
                  Inactive
                </span>
              )}
            </div>
            <div className="flex items-center gap-1 text-fr-text-muted">
              <MapPin className="w-3 h-3" />
              <span>{target ? renderLocation(target) : "—"}</span>
            </div>
          </div>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-red-600/40 bg-red-950/40 px-4 py-3 text-sm text-red-200">
          {error}
        </div>
      )}

      {loading || !target ? (
        <p className="text-sm text-fr-text-muted">Loading target…</p>
      ) : (
        <Tabs defaultValue="summary" className="space-y-4">
          <TabsList>
            <TabsTrigger value="summary">Summary</TabsTrigger>
            <TabsTrigger value="industries">Industries</TabsTrigger>
            <TabsTrigger value="services">Services</TabsTrigger>
            <TabsTrigger value="cves">CVEs</TabsTrigger>
            <TabsTrigger value="scoring">Scoring</TabsTrigger>
            <TabsTrigger value="ics">ICS / OT</TabsTrigger>
            <TabsTrigger value="proxmox">Proxmox</TabsTrigger>
            <TabsTrigger value="mitre">MITRE</TabsTrigger>
          </TabsList>

          {/* SUMMARY */}
          <TabsContent value="summary">
            <Card>
              <CardHeader>
                <CardTitle>Target Overview</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <div>
                  <div className="text-xs text-fr-text-muted">Name</div>
                  <div>{target.name}</div>
                </div>
                <div>
                  <div className="text-xs text-fr-text-muted">Type</div>
                  <div>{target.target_type}</div>
                </div>
                <div>
                  <div className="text-xs text-fr-text-muted">
                    Description
                  </div>
                  <div>
                    {target.description || (
                      <span className="text-fr-text-muted">
                        No description set.
                      </span>
                    )}
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <div className="text-xs text-fr-text-muted">
                      Latitude
                    </div>
                    <div>
                      {target.latitude != null
                        ? target.latitude.toFixed(5)
                        : "—"}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-fr-text-muted">
                      Longitude
                    </div>
                    <div>
                      {target.longitude != null
                        ? target.longitude.toFixed(5)
                        : "—"}
                    </div>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3 text-xs text-fr-text-muted">
                  <div>
                    Created:{" "}
                    {new Date(
                      target.created_at,
                    ).toLocaleString(undefined, {
                      dateStyle: "medium",
                      timeStyle: "short",
                    })}
                  </div>
                  <div>
                    Updated:{" "}
                    {new Date(
                      target.updated_at,
                    ).toLocaleString(undefined, {
                      dateStyle: "medium",
                      timeStyle: "short",
                    })}
                  </div>
                </div>
              </CardContent>
            </Card>
          </TabsContent>

          {/* INDUSTRIES */}
          <TabsContent value="industries">
            <Card>
              <CardHeader>
                <CardTitle>Critical Infrastructure Sectors</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-sm">
                {industries.length === 0 ? (
                  <p className="text-fr-text-muted">
                    No industries assigned to this target yet.
                  </p>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    {industries.map((ind) => (
                      <Badge
                        key={ind.id}
                        variant="outline"
                        className="text-[11px]"
                      >
                        {ind.name}
                      </Badge>
                    ))}
                  </div>
                )}
                <p className="text-[11px] text-fr-text-muted mt-2">
                  Editing of industries will be added in a later
                  iteration (multi-select with all 16 sectors).
                </p>
              </CardContent>
            </Card>
          </TabsContent>

          {/* SERVICES */}
          <TabsContent value="services">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Server className="w-4 h-4" />
                  Exposed Services
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                {services.length === 0 ? (
                  <p className="text-fr-text-muted">
                    No services recorded for this target.
                  </p>
                ) : (
                  <div className="rounded-xl border border-fr-border overflow-hidden">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Service</TableHead>
                          <TableHead>Protocol</TableHead>
                          <TableHead>Port</TableHead>
                          <TableHead>Banner / Meta</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {services.map((s) => (
                          <TableRow key={s.id}>
                            <TableCell>
                              {s.service?.name || "—"}
                            </TableCell>
                            <TableCell>
                              {s.service?.protocol || "—"}
                            </TableCell>
                            <TableCell>
                              {s.port ?? s.service?.default_port ?? "—"}
                            </TableCell>
                            <TableCell>
                              <span className="text-xs text-fr-text-muted">
                                {s.metadata_json
                                  ? JSON.stringify(
                                      s.metadata_json,
                                    )
                                  : "—"}
                              </span>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                )}
                <p className="text-[11px] text-fr-text-muted">
                  Future enhancement: add / remove services directly
                  from this view.
                </p>
              </CardContent>
            </Card>
          </TabsContent>

          {/* CVES */}
          <TabsContent value="cves">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Bug className="w-4 h-4" />
                  Vulnerabilities (CVEs)
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                {cves.length === 0 ? (
                  <p className="text-fr-text-muted">
                    No CVEs attached to this target.
                  </p>
                ) : (
                  <div className="rounded-xl border border-fr-border overflow-hidden">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>CVE</TableHead>
                          <TableHead>CVSS</TableHead>
                          <TableHead>Summary</TableHead>
                          <TableHead>Notes</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {cves.map((c) => (
                          <TableRow key={c.id}>
                            <TableCell>
                              {c.cve?.cve_id || "—"}
                            </TableCell>
                            <TableCell>
                              {c.cve?.cvss_score ?? "—"}
                            </TableCell>
                            <TableCell>
                              <span className="text-xs text-fr-text-muted line-clamp-2">
                                {c.cve?.summary || "—"}
                              </span>
                            </TableCell>
                            <TableCell>
                              <span className="text-xs text-fr-text-muted line-clamp-2">
                                {c.notes || "—"}
                              </span>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                )}
                <p className="text-[11px] text-fr-text-muted">
                  Future enhancement: add CVE search and attach by ID
                  with live CVSS lookup.
                </p>
              </CardContent>
            </Card>
          </TabsContent>

          {/* SCORING */}
          <TabsContent value="scoring">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4" />
                  Scoring Configuration
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                {scoring ? (
                  <>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          Enabled
                        </div>
                        <div>
                          {scoring.enabled ? "Yes" : "No"}
                        </div>
                      </div>
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          Base Points
                        </div>
                        <div>{scoring.base_points}</div>
                      </div>
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          First Blood Bonus
                        </div>
                        <div>{scoring.first_blood_bonus}</div>
                      </div>
                    </div>
                    <div>
                      <div className="text-xs text-fr-text-muted">
                        Flag Regex
                      </div>
                      <div>
                        <code className="text-xs">
                          {scoring.flag_regex || "—"}
                        </code>
                      </div>
                    </div>
                    <div>
                      <div className="text-xs text-fr-text-muted">
                        Dynamic Flag URL
                      </div>
                      <div>
                        {scoring.dynamic_flag_url || "—"}
                      </div>
                    </div>
                  </>
                ) : (
                  <p className="text-fr-text-muted">
                    No scoring configuration set for this target yet.
                  </p>
                )}
                <p className="text-[11px] text-fr-text-muted">
                  Future enhancement: inline scoring editor with
                  validation.
                </p>
              </CardContent>
            </Card>
          </TabsContent>

          {/* ICS / OT */}
          <TabsContent value="ics">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Activity className="w-4 h-4" />
                  ICS / OT Metadata
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                {icsMeta ? (
                  <>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          Type
                        </div>
                        <div>{icsMeta.ics_type}</div>
                      </div>
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          Address
                        </div>
                        <div>{icsMeta.address || "—"}</div>
                      </div>
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          Unit ID
                        </div>
                        <div>{icsMeta.unit_id ?? "—"}</div>
                      </div>
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          Register
                        </div>
                        <div>
                          {icsMeta.register_address ?? "—"}
                        </div>
                      </div>
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          Data Type
                        </div>
                        <div>{icsMeta.data_type || "—"}</div>
                      </div>
                    </div>
                    <div>
                      <div className="text-xs text-fr-text-muted">
                        Metadata
                      </div>
                      <div className="text-xs text-fr-text-muted">
                        {icsMeta.metadata_json
                          ? JSON.stringify(
                              icsMeta.metadata_json,
                            )
                          : "—"}
                      </div>
                    </div>
                  </>
                ) : (
                  <p className="text-fr-text-muted">
                    No ICS/OT metadata set for this target yet.
                  </p>
                )}
                <p className="text-[11px] text-fr-text-muted">
                  Future enhancement: full Modbus mapping editor with
                  registers and coils.
                </p>
              </CardContent>
            </Card>
          </TabsContent>

          {/* PROXMOX */}
          <TabsContent value="proxmox">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Network className="w-4 h-4" />
                  Proxmox Guest Metadata
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                {proxmoxMeta ? (
                  <>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          Node ID
                        </div>
                        <div>{proxmoxMeta.node_id || "—"}</div>
                      </div>
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          VM / CT
                        </div>
                        <div>
                          VM: {proxmoxMeta.vm_id ?? "—"}, CT:{" "}
                          {proxmoxMeta.ct_id ?? "—"}
                        </div>
                      </div>
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          Hostname
                        </div>
                        <div>{proxmoxMeta.hostname || "—"}</div>
                      </div>
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          OS Type
                        </div>
                        <div>{proxmoxMeta.os_type || "—"}</div>
                      </div>
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          CPU / RAM / Disk
                        </div>
                        <div>
                          {proxmoxMeta.cpu_count ?? "?"} vCPU ·{" "}
                          {proxmoxMeta.ram_mb ?? "?"} MB ·{" "}
                          {proxmoxMeta.disk_gb ?? "?"} GB
                        </div>
                      </div>
                      <div>
                        <div className="text-xs text-fr-text-muted">
                          Last Refresh
                        </div>
                        <div>
                          {proxmoxMeta.last_refresh
                            ? new Date(
                                proxmoxMeta.last_refresh,
                              ).toLocaleString()
                            : "—"}
                        </div>
                      </div>
                    </div>
                    <div>
                      <div className="text-xs text-fr-text-muted">
                        IP Addresses
                      </div>
                      <div className="text-xs text-fr-text-muted">
                        {proxmoxMeta.ip_addresses &&
                        proxmoxMeta.ip_addresses.length > 0
                          ? proxmoxMeta.ip_addresses.join(", ")
                          : "—"}
                      </div>
                    </div>
                  </>
                ) : (
                  <p className="text-fr-text-muted">
                    No Proxmox metadata available. Guest agent may not
                    be configured yet.
                  </p>
                )}
                <Button
                  variant="outline"
                  size="sm"
                  className="mt-2"
                  onClick={() =>
                    targets
                      .refreshProxmox(target.id)
                      .then(() => loadAll(target.id))
                      .catch((err) =>
                        console.error(
                          "refresh proxmox failed",
                          err,
                        ),
                      )
                  }
                >
                  Refresh from Proxmox
                </Button>
              </CardContent>
            </Card>
          </TabsContent>

          {/* MITRE */}
          <TabsContent value="mitre">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <FileSearch className="w-4 h-4" />
                  MITRE ATT&CK Mappings
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                {mitre.length === 0 ? (
                  <p className="text-fr-text-muted">
                    No MITRE ATT&CK techniques mapped to this target
                    yet.
                  </p>
                ) : (
                  <div className="rounded-xl border border-fr-border overflow-hidden">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Tactic</TableHead>
                          <TableHead>Technique</TableHead>
                          <TableHead>Subtechnique</TableHead>
                          <TableHead>Notes</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {mitre.map((m) => (
                          <TableRow key={m.id}>
                            <TableCell>{m.tactic_id}</TableCell>
                            <TableCell>{m.technique_id}</TableCell>
                            <TableCell>
                              {m.subtechnique_id || "—"}
                            </TableCell>
                            <TableCell>
                              <span className="text-xs text-fr-text-muted line-clamp-2">
                                {m.notes || "—"}
                              </span>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                )}
                <p className="text-[11px] text-fr-text-muted">
                  Future enhancement: tree + search-based MITRE
                  selector with ATT&CK Navigator-style UX.
                </p>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      )}
    </div>
  );
}
