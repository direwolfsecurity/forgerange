"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canReadSensors, canWriteSensors } from "@/lib/capabilities/sensors";

import { Button } from "@/components/ui/button";
import { SensorFormDialog } from "./_components/SensorFormDialog";

import type { Sensor } from "@/lib/api/sensors";
import type { DictionaryItem } from "@/lib/api/dictionaries";
import { Plus, Edit2, Trash2 } from "lucide-react";

/* ======================================================
 * Page
 * ====================================================== */

export default function SensorsPage() {
  const router = useRouter();
  const { capabilities } = useAppShell();

  const canRead = canReadSensors(capabilities);
  const writable = canWriteSensors(capabilities);

  const [sensors, setSensors] = useState<Sensor[]>([]);
  const [sensorTypes, setSensorTypes] = useState<DictionaryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Sensor | null>(null);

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
      const [sensorsData, typesData] = await Promise.all([
        api.listSensors(),
        api.sensorTypes(),
      ]);
      setSensors(sensorsData ?? []);
      setSensorTypes(typesData ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sensors");
    } finally {
      setLoading(false);
    }
  }, [canRead]);

  useEffect(() => {
    void load();
  }, [load]);

  /* --------------------------------------------------
   * Dialog / save / delete
   * -------------------------------------------------- */

  function openCreate() {
    setEditing(null);
    setDialogOpen(true);
  }

  function openEdit(sensor: Sensor) {
    setEditing(sensor);
    setDialogOpen(true);
  }

  function handleSaved(sensor: Sensor) {
    if (!editing) {
      router.push(`/sensors/${sensor.id}`);
    } else {
      void load();
    }
  }

  async function handleDelete(sensor: Sensor) {
    if (!writable) return;

    if (
      !confirm(
        `Delete sensor "${sensor.display_name}"? This removes its dimension support bindings too.`
      )
    ) {
      return;
    }

    setError(null);

    try {
      await api.deleteSensor(sensor.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  /* --------------------------------------------------
   * Render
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
        Loading sensors…
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Sensors</h1>

        <Button disabled={!writable} onClick={openCreate}>
          <Plus className="w-4 h-4 mr-1" />
          Create Sensor
        </Button>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      <div className="rounded-md border overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="px-3 py-2 text-left">Key</th>
              <th className="px-3 py-2 text-left">Type</th>
              <th className="px-3 py-2 text-left">Display Name</th>
              <th className="px-3 py-2 text-left">Version</th>
              <th className="px-3 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {sensors.map((s) => {
              const typeLabel =
                sensorTypes.find((t) => t.id === s.type)?.label ?? s.type;

              return (
                <tr
                  key={s.id}
                  className="border-t hover:bg-muted/30 cursor-pointer"
                  onClick={() => router.push(`/sensors/${s.id}`)}
                >
                  <td className="px-3 py-2">{s.key}</td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {typeLabel}
                  </td>
                  <td className="px-3 py-2">{s.display_name}</td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {s.version ?? "—"}
                  </td>
                  <td className="px-3 py-2 text-right">
                    <div
                      className="flex justify-end gap-2"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Button
                        size="icon"
                        variant="ghost"
                        disabled={!writable}
                        onClick={() => openEdit(s)}
                      >
                        <Edit2 className="w-4 h-4" />
                      </Button>

                      <Button
                        size="icon"
                        variant="ghost"
                        disabled={!writable}
                        onClick={() => handleDelete(s)}
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  </td>
                </tr>
              );
            })}

            {sensors.length === 0 && (
              <tr>
                <td
                  colSpan={5}
                  className="px-3 py-4 text-center text-muted-foreground"
                >
                  No sensors found. Create one to get started.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <SensorFormDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        editing={editing}
        sensorTypes={sensorTypes}
        onSaved={handleSaved}
      />
    </div>
  );
}
