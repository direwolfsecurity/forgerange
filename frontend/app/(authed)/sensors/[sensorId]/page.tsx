"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canReadSensors, canWriteSensors } from "@/lib/capabilities/sensors";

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
import { SensorFormDialog } from "../_components/SensorFormDialog";

import type { Sensor, SensorDimensionSupport } from "@/lib/api/sensors";
import type { DictionaryItem } from "@/lib/api/dictionaries";
import type { DimensionForExperience } from "@/lib/api/dimensions";
import { ArrowLeft, Plus, Trash2 } from "lucide-react";

export default function SensorDetailPage() {
  const params = useParams();
  const router = useRouter();
  const sensorId = params.sensorId as string;

  const { capabilities } = useAppShell();
  const canRead = canReadSensors(capabilities);
  const writable = canWriteSensors(capabilities);

  const [sensor, setSensor] = useState<Sensor | null>(null);
  const [sensorTypes, setSensorTypes] = useState<DictionaryItem[]>([]);
  const [dimensions, setDimensions] = useState<DimensionForExperience[]>([]);
  const [roles, setRoles] = useState<DictionaryItem[]>([]);
  const [bindings, setBindings] = useState<SensorDimensionSupport[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [editDialogOpen, setEditDialogOpen] = useState(false);

  const [addDialogOpen, setAddDialogOpen] = useState(false);
  const [dimensionKey, setDimensionKey] = useState("");
  const [role, setRole] = useState("");
  const [confidenceCeiling, setConfidenceCeiling] = useState("");
  const [assumptionsJson, setAssumptionsJson] = useState("");
  const [assumptionsError, setAssumptionsError] = useState<string | null>(null);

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
      const [sensorData, typesData, dimensionsData, rolesData, bindingsData] =
        await Promise.all([
          api.getSensor(sensorId),
          api.sensorTypes(),
          api.listAll(),
          api.sensorDimensionRoles(),
          api.listSensorDimensionSupport(sensorId),
        ]);
      setSensor(sensorData);
      setSensorTypes(typesData ?? []);
      setDimensions(dimensionsData ?? []);
      setRoles(rolesData ?? []);
      setBindings(bindingsData ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sensor");
    } finally {
      setLoading(false);
    }
  }, [sensorId, canRead]);

  useEffect(() => {
    void load();
  }, [load]);

  /* --------------------------------------------------
   * Dimension support
   * -------------------------------------------------- */

  function openAddDimensionSupport() {
    setDimensionKey(dimensions[0]?.key ?? "");
    setRole(roles[0]?.id ?? "");
    setConfidenceCeiling("");
    setAssumptionsJson("");
    setAssumptionsError(null);
    setAddDialogOpen(true);
  }

  async function handleAddDimensionSupport() {
    if (!dimensionKey || !role || !confidenceCeiling.trim()) return;

    let assumptions: Record<string, unknown> | undefined;
    if (assumptionsJson.trim()) {
      try {
        assumptions = JSON.parse(assumptionsJson);
      } catch {
        setAssumptionsError("Invalid JSON");
        return;
      }
    }
    setAssumptionsError(null);

    setSaving(true);
    setError(null);

    try {
      await api.addSensorDimensionSupport(sensorId, {
        dimension_key: dimensionKey,
        role,
        confidence_ceiling: Number(confidenceCeiling),
        assumptions_json: assumptions,
      });
      setAddDialogOpen(false);
      const updated = await api.listSensorDimensionSupport(sensorId);
      setBindings(updated ?? []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to add dimension support"
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteDimensionSupport(dimKey: string) {
    if (!confirm("Remove this dimension support binding?")) return;

    setSaving(true);
    setError(null);

    try {
      await api.deleteSensorDimensionSupport(sensorId, dimKey);
      const updated = await api.listSensorDimensionSupport(sensorId);
      setBindings(updated ?? []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to remove dimension support"
      );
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
        You do not have permission to view sensors.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Loading sensor…
      </div>
    );
  }

  if (!sensor) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Sensor not found.
      </div>
    );
  }

  const typeLabel =
    sensorTypes.find((t) => t.id === sensor.type)?.label ?? sensor.type;

  /* --------------------------------------------------
   * Render
   * -------------------------------------------------- */

  return (
    <div className="p-6 space-y-6">
      <div>
        <button
          className="text-sm text-muted-foreground hover:underline flex items-center gap-1"
          onClick={() => router.push("/sensors")}
        >
          <ArrowLeft className="w-4 h-4" />
          Back to sensors
        </button>

        <div className="mt-2 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold">{sensor.display_name}</h1>
            <span className="rounded-full bg-muted px-2 py-0.5 text-xs">
              {sensor.key}
            </span>
          </div>

          <Button
            variant="outline"
            size="sm"
            disabled={!writable}
            onClick={() => setEditDialogOpen(true)}
          >
            Edit
          </Button>
        </div>

        <p className="text-sm text-muted-foreground mt-1">
          {typeLabel}
          {sensor.version ? ` · v${sensor.version}` : ""}
        </p>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      {/* Supported Dimensions */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-medium">Supported Dimensions</h2>
          <Button
            size="sm"
            disabled={!writable}
            onClick={openAddDimensionSupport}
          >
            <Plus className="w-4 h-4 mr-1" />
            Add Dimension Support
          </Button>
        </div>

        <div className="rounded-md border overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Dimension</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Confidence Ceiling</TableHead>
                <TableHead>Assumptions</TableHead>
                {writable && <TableHead className="w-[40px]" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {bindings.map((b) => {
                const dimension = dimensions.find(
                  (d) => d.key === b.dimension_key
                );
                return (
                  <TableRow key={b.dimension_key}>
                    <TableCell className="font-medium">
                      {dimension?.name ?? b.dimension_key}
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {roles.find((r) => r.id === b.role)?.label ?? b.role}
                    </TableCell>
                    <TableCell>{b.confidence_ceiling}</TableCell>
                    <TableCell className="text-muted-foreground max-w-[240px] truncate">
                      {b.assumptions_json &&
                      Object.keys(b.assumptions_json).length
                        ? JSON.stringify(b.assumptions_json)
                        : "—"}
                    </TableCell>
                    {writable && (
                      <TableCell>
                        <Button
                          size="icon"
                          variant="ghost"
                          onClick={() =>
                            handleDeleteDimensionSupport(b.dimension_key)
                          }
                        >
                          <Trash2 className="w-4 h-4" />
                        </Button>
                      </TableCell>
                    )}
                  </TableRow>
                );
              })}

              {bindings.length === 0 && (
                <TableRow>
                  <TableCell
                    colSpan={5}
                    className="py-6 text-center text-sm text-muted-foreground"
                  >
                    No supported dimensions defined.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </div>
      </section>

      {/* Edit sensor dialog (shared with the list page) */}
      <SensorFormDialog
        open={editDialogOpen}
        onOpenChange={setEditDialogOpen}
        editing={sensor}
        sensorTypes={sensorTypes}
        onSaved={(updated) => setSensor(updated)}
      />

      {/* Add Dimension Support Dialog */}
      <Dialog open={addDialogOpen} onOpenChange={setAddDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Add Dimension Support</DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2">
            <div className="space-y-1">
              <Label>Dimension</Label>
              <select
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={dimensionKey}
                onChange={(e) => setDimensionKey(e.target.value)}
              >
                {dimensions.length === 0 && (
                  <option value="">No dimensions defined</option>
                )}
                {dimensions.map((d) => (
                  <option key={d.key} value={d.key}>
                    {d.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <Label>Role</Label>
              <select
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={role}
                onChange={(e) => setRole(e.target.value)}
              >
                {roles.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <Label>Confidence Ceiling</Label>
              <Input
                type="number"
                step="0.01"
                value={confidenceCeiling}
                onChange={(e) => setConfidenceCeiling(e.target.value)}
                placeholder="Typically 0.0–1.0"
              />
            </div>

            <div className="space-y-1">
              <Label>Assumptions (JSON, optional)</Label>
              <Textarea
                value={assumptionsJson}
                onChange={(e) => setAssumptionsJson(e.target.value)}
                rows={3}
                placeholder="{}"
              />
              {assumptionsError && (
                <p className="text-xs text-destructive">{assumptionsError}</p>
              )}
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setAddDialogOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={handleAddDimensionSupport}
              disabled={saving || !dimensionKey || !role || !confidenceCeiling.trim()}
            >
              Add
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
