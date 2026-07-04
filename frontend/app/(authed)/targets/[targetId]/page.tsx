"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canReadTargets, canWriteTargets } from "@/lib/capabilities/targets";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import type {
  Target,
  TargetService,
  TargetCve,
  Industry,
} from "@/lib/api/targets";
import type { DictionaryItem } from "@/lib/api/dictionaries";
import { ArrowLeft, Plus, Trash2 } from "lucide-react";

/* ======================================================
 * Page
 * ====================================================== */

export default function TargetDetailPage() {
  const params = useParams();
  const router = useRouter();
  const targetId = params.targetId as string;

  const { capabilities } = useAppShell();
  const canRead = canReadTargets(capabilities);
  const canWrite = canWriteTargets(capabilities);
  const isWildcard = capabilities.includes("*");

  const [target, setTarget] = useState<Target | null>(null);
  const [, setIndustries] = useState<Industry[]>([]);
  const [allIndustries, setAllIndustries] = useState<DictionaryItem[]>([]);
  const [services, setServices] = useState<TargetService[]>([]);
  const [allServices, setAllServices] = useState<DictionaryItem[]>([]);
  const [cves, setCves] = useState<TargetCve[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selectedIndustryIds, setSelectedIndustryIds] = useState<Set<string>>(
    new Set(),
  );

  const [serviceDialogOpen, setServiceDialogOpen] = useState(false);
  const [serviceId, setServiceId] = useState("");
  const [servicePort, setServicePort] = useState("");
  const [serviceMetadata, setServiceMetadata] = useState("");
  const [serviceMetadataError, setServiceMetadataError] = useState<
    string | null
  >(null);

  const [cveDialogOpen, setCveDialogOpen] = useState(false);
  const [cveId, setCveId] = useState("");
  const [cveNotes, setCveNotes] = useState("");
  const [cveAdvancedOpen, setCveAdvancedOpen] = useState(false);
  const [cveScore, setCveScore] = useState("");
  const [cveVector, setCveVector] = useState("");
  const [cveSummary, setCveSummary] = useState("");

  const readOnly = !canWrite || (target?.org_id === null && !isWildcard);

  /* --------------------------------------------------
   * Load
   * -------------------------------------------------- */

  const load = useCallback(async () => {
    if (!canRead) {
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const [
        targetData,
        industriesData,
        servicesData,
        cvesData,
        allIndustriesData,
        allServicesData,
      ] = await Promise.all([
        api.getTarget(targetId),
        api.getIndustries(targetId),
        api.getServices(targetId),
        api.getCves(targetId),
        api.industries(),
        api.services(),
      ]);

      setTarget(targetData);
      setIndustries(industriesData ?? []);
      setServices(servicesData ?? []);
      setCves(cvesData ?? []);
      setAllIndustries(allIndustriesData ?? []);
      setAllServices(allServicesData ?? []);
      setSelectedIndustryIds(
        new Set((industriesData ?? []).map((i) => i.id)),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load target");
    } finally {
      setLoading(false);
    }
  }, [targetId, canRead]);

  useEffect(() => {
    void load();
  }, [load]);

  /* --------------------------------------------------
   * Industries
   * -------------------------------------------------- */

  function toggleIndustry(id: string) {
    setSelectedIndustryIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  async function handleSaveIndustries() {
    setSaving(true);
    setError(null);

    try {
      await api.setIndustries(targetId, Array.from(selectedIndustryIds));
      const updated = await api.getIndustries(targetId);
      setIndustries(updated ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save industries");
    } finally {
      setSaving(false);
    }
  }

  /* --------------------------------------------------
   * Services
   * -------------------------------------------------- */

  function openAddService() {
    setServiceId(allServices[0]?.id ?? "");
    setServicePort("");
    setServiceMetadata("");
    setServiceMetadataError(null);
    setServiceDialogOpen(true);
  }

  async function handleAddService() {
    if (!serviceId) return;

    let metadata_json: object | undefined;
    if (serviceMetadata.trim()) {
      try {
        metadata_json = JSON.parse(serviceMetadata);
      } catch {
        setServiceMetadataError("Invalid JSON");
        return;
      }
    }
    setServiceMetadataError(null);

    setSaving(true);
    setError(null);

    try {
      await api.addService(targetId, {
        service_id: serviceId,
        port: servicePort.trim() ? Number(servicePort) : undefined,
        metadata_json,
      });
      setServiceDialogOpen(false);
      const updated = await api.getServices(targetId);
      setServices(updated ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add service");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteService(ts: TargetService) {
    if (!confirm("Remove this service from the target?")) return;

    setSaving(true);
    setError(null);

    try {
      await api.deleteService(targetId, ts.id);
      const updated = await api.getServices(targetId);
      setServices(updated ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove service");
    } finally {
      setSaving(false);
    }
  }

  /* --------------------------------------------------
   * CVEs
   * -------------------------------------------------- */

  function openAddCve() {
    setCveId("");
    setCveNotes("");
    setCveAdvancedOpen(false);
    setCveScore("");
    setCveVector("");
    setCveSummary("");
    setCveDialogOpen(true);
  }

  async function handleAddCve() {
    if (!cveId.trim()) return;

    setSaving(true);
    setError(null);

    try {
      await api.addCve(targetId, {
        cve_id: cveId.trim(),
        notes: cveNotes.trim() || undefined,
        cvss_score: cveScore.trim() ? Number(cveScore) : undefined,
        cvss_vector: cveVector.trim() || undefined,
        summary: cveSummary.trim() || undefined,
      });
      setCveDialogOpen(false);
      const updated = await api.getCves(targetId);
      setCves(updated ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add CVE");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteCve(tc: TargetCve) {
    if (!confirm("Remove this CVE from the target?")) return;

    setSaving(true);
    setError(null);

    try {
      await api.deleteCve(targetId, tc.id);
      const updated = await api.getCves(targetId);
      setCves(updated ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove CVE");
    } finally {
      setSaving(false);
    }
  }

  /* --------------------------------------------------
   * Guards
   * -------------------------------------------------- */

  if (!canRead) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        You do not have permission to view targets.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Loading target…
      </div>
    );
  }

  if (!target) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Target not found.
      </div>
    );
  }

  /* --------------------------------------------------
   * Render
   * -------------------------------------------------- */

  return (
    <div className="p-6 space-y-6">
      <div>
        <button
          className="text-sm text-muted-foreground hover:underline flex items-center gap-1"
          onClick={() => router.push("/targets")}
        >
          <ArrowLeft className="w-4 h-4" />
          Back to targets
        </button>

        <div className="mt-2 flex items-center gap-3">
          <h1 className="text-2xl font-semibold">{target.name}</h1>
          <span
            className={
              target.org_id === null
                ? "rounded-full bg-muted px-2 py-0.5 text-xs"
                : "rounded-full bg-primary/10 text-primary px-2 py-0.5 text-xs"
            }
          >
            {target.org_id === null ? "Global" : "Org"}
          </span>
        </div>
        {target.org_id === null && !isWildcard && (
          <p className="text-xs text-muted-foreground mt-1">
            Global targets are managed by platform administrators.
          </p>
        )}
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      {/* Industries */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-medium">Industries</h2>
          <Button
            size="sm"
            disabled={readOnly || saving}
            onClick={handleSaveIndustries}
          >
            Save Industries
          </Button>
        </div>

        {allIndustries.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No industries defined yet.
          </p>
        ) : (
          <div className="flex flex-wrap gap-3 rounded-md border p-3">
            {allIndustries.map((ind) => (
              <label
                key={ind.id}
                className="flex items-center gap-2 text-sm"
              >
                <input
                  type="checkbox"
                  checked={selectedIndustryIds.has(ind.id)}
                  disabled={readOnly}
                  onChange={() => toggleIndustry(ind.id)}
                />
                {ind.label}
              </label>
            ))}
          </div>
        )}
      </section>

      {/* Services */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-medium">Services</h2>
          <Button size="sm" disabled={readOnly} onClick={openAddService}>
            <Plus className="w-4 h-4 mr-1" />
            Add Service
          </Button>
        </div>

        <div className="rounded-md border overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Service</TableHead>
                <TableHead>Protocol</TableHead>
                <TableHead>Port</TableHead>
                <TableHead>Metadata</TableHead>
                {!readOnly && <TableHead className="w-[40px]" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {services.map((ts) => (
                <TableRow key={ts.id}>
                  <TableCell className="font-medium">
                    {ts.service?.name ?? "—"}
                  </TableCell>
                  <TableCell className="text-muted-foreground">
                    {ts.service?.protocol ?? "—"}
                  </TableCell>
                  <TableCell>{ts.port ?? "—"}</TableCell>
                  <TableCell className="text-muted-foreground max-w-[240px] truncate">
                    {ts.metadata_json
                      ? JSON.stringify(ts.metadata_json)
                      : "—"}
                  </TableCell>
                  {!readOnly && (
                    <TableCell>
                      <Button
                        size="icon"
                        variant="ghost"
                        onClick={() => handleDeleteService(ts)}
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}

              {services.length === 0 && (
                <TableRow>
                  <TableCell
                    colSpan={5}
                    className="py-6 text-center text-sm text-muted-foreground"
                  >
                    No services attached.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </div>
      </section>

      {/* CVEs */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-medium">CVEs</h2>
          <Button size="sm" disabled={readOnly} onClick={openAddCve}>
            <Plus className="w-4 h-4 mr-1" />
            Add CVE
          </Button>
        </div>

        <div className="rounded-md border overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>CVE</TableHead>
                <TableHead>CVSS</TableHead>
                <TableHead>Notes</TableHead>
                {!readOnly && <TableHead className="w-[40px]" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {cves.map((tc) => (
                <TableRow key={tc.id}>
                  <TableCell className="font-medium">
                    {tc.cve?.cve_id ?? "—"}
                  </TableCell>
                  <TableCell className="text-muted-foreground">
                    {tc.cve?.cvss_score ?? "—"}
                  </TableCell>
                  <TableCell className="text-muted-foreground">
                    {tc.notes ?? "—"}
                  </TableCell>
                  {!readOnly && (
                    <TableCell>
                      <Button
                        size="icon"
                        variant="ghost"
                        onClick={() => handleDeleteCve(tc)}
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}

              {cves.length === 0 && (
                <TableRow>
                  <TableCell
                    colSpan={4}
                    className="py-6 text-center text-sm text-muted-foreground"
                  >
                    No CVEs attached.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </div>
      </section>

      {/* Add Service Dialog */}
      <Dialog open={serviceDialogOpen} onOpenChange={setServiceDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Add Service</DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2">
            <div className="space-y-1">
              <Label>Service</Label>
              <select
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={serviceId}
                onChange={(e) => setServiceId(e.target.value)}
              >
                {allServices.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <Label>Port (optional)</Label>
              <Input
                type="number"
                value={servicePort}
                onChange={(e) => setServicePort(e.target.value)}
              />
            </div>

            <div className="space-y-1">
              <Label>Metadata JSON (optional)</Label>
              <Textarea
                value={serviceMetadata}
                onChange={(e) => setServiceMetadata(e.target.value)}
                rows={3}
                placeholder="{}"
              />
              {serviceMetadataError && (
                <p className="text-xs text-destructive">
                  {serviceMetadataError}
                </p>
              )}
            </div>
          </div>

          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setServiceDialogOpen(false)}
            >
              Cancel
            </Button>
            <Button onClick={handleAddService} disabled={saving || !serviceId}>
              Add
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Add CVE Dialog */}
      <Dialog open={cveDialogOpen} onOpenChange={setCveDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Add CVE</DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2">
            <div className="space-y-1">
              <Label>CVE ID</Label>
              <Input
                value={cveId}
                onChange={(e) => setCveId(e.target.value)}
                placeholder="e.g. CVE-2021-44228"
              />
            </div>

            <div className="space-y-1">
              <Label>Notes (optional)</Label>
              <Textarea
                value={cveNotes}
                onChange={(e) => setCveNotes(e.target.value)}
                rows={2}
              />
            </div>

            <div className="pt-1">
              <button
                type="button"
                className="text-xs text-muted-foreground underline underline-offset-2"
                onClick={() => setCveAdvancedOpen((v) => !v)}
              >
                {cveAdvancedOpen ? "Hide advanced" : "Show advanced"}
              </button>

              {cveAdvancedOpen && (
                <div className="mt-2 space-y-3">
                  <p className="text-xs text-muted-foreground">
                    Only applies if this CVE ID does not already exist in the
                    catalog. Attaching an existing CVE never changes its
                    stored score, vector, or summary.
                  </p>
                  <div className="space-y-1">
                    <Label>CVSS Score</Label>
                    <Input
                      type="number"
                      step="0.1"
                      value={cveScore}
                      onChange={(e) => setCveScore(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>CVSS Vector</Label>
                    <Input
                      value={cveVector}
                      onChange={(e) => setCveVector(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>Summary</Label>
                    <Textarea
                      value={cveSummary}
                      onChange={(e) => setCveSummary(e.target.value)}
                      rows={2}
                    />
                  </div>
                </div>
              )}
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setCveDialogOpen(false)}>
              Cancel
            </Button>
            <Button onClick={handleAddCve} disabled={saving || !cveId.trim()}>
              Add
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
