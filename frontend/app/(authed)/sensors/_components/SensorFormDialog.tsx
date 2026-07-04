"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectTrigger,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";

import { api } from "@/lib/api";
import type { Sensor } from "@/lib/api/sensors";
import type { DictionaryItem } from "@/lib/api/dictionaries";

type JsonFieldKey = "emitsJson" | "limitationsJson" | "metadataJson";

export function SensorFormDialog({
  open,
  onOpenChange,
  editing,
  sensorTypes,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  editing: Sensor | null;
  sensorTypes: DictionaryItem[];
  onSaved: (sensor: Sensor) => void;
}) {
  const [key, setKey] = useState("");
  const [type, setType] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [version, setVersion] = useState("");
  const [advancedOpen, setAdvancedOpen] = useState(false);

  const [emitsJson, setEmitsJson] = useState("");
  const [limitationsJson, setLimitationsJson] = useState("");
  const [metadataJson, setMetadataJson] = useState("");
  const [jsonErrors, setJsonErrors] = useState<Record<JsonFieldKey, string | null>>({
    emitsJson: null,
    limitationsJson: null,
    metadataJson: null,
  });

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;

    if (editing) {
      setKey(editing.key);
      setType(editing.type);
      setDisplayName(editing.display_name);
      setVersion(editing.version ?? "");
      setEmitsJson(JSON.stringify(editing.emits_json ?? {}, null, 2));
      setLimitationsJson(JSON.stringify(editing.limitations_json ?? {}, null, 2));
      setMetadataJson(JSON.stringify(editing.metadata_json ?? {}, null, 2));
    } else {
      setKey("");
      setType(sensorTypes[0]?.id ?? "");
      setDisplayName("");
      setVersion("");
      setEmitsJson("");
      setLimitationsJson("");
      setMetadataJson("");
    }
    setAdvancedOpen(false);
    setJsonErrors({ emitsJson: null, limitationsJson: null, metadataJson: null });
    setError(null);
  }, [open, editing, sensorTypes]);

  function parseJsonField(
    text: string,
    field: JsonFieldKey
  ): Record<string, unknown> | undefined {
    if (!text.trim()) return undefined;
    try {
      return JSON.parse(text);
    } catch {
      setJsonErrors((prev) => ({ ...prev, [field]: "Invalid JSON" }));
      return undefined;
    }
  }

  async function handleSave() {
    if (!key.trim() || !type || !displayName.trim()) return;

    setJsonErrors({ emitsJson: null, limitationsJson: null, metadataJson: null });

    let hasJsonError = false;
    const emits = parseJsonField(emitsJson, "emitsJson");
    if (emitsJson.trim() && emits === undefined) hasJsonError = true;
    const limitations = parseJsonField(limitationsJson, "limitationsJson");
    if (limitationsJson.trim() && limitations === undefined) hasJsonError = true;
    const metadata = parseJsonField(metadataJson, "metadataJson");
    if (metadataJson.trim() && metadata === undefined) hasJsonError = true;

    if (hasJsonError) return;

    setSaving(true);
    setError(null);

    try {
      let saved: Sensor;
      if (!editing) {
        saved = await api.createSensor({
          key: key.trim(),
          type,
          display_name: displayName.trim(),
          version: version.trim() || null,
          emits_json: emits,
          limitations_json: limitations,
          metadata_json: metadata,
        });
      } else {
        saved = await api.updateSensor(editing.id, {
          type,
          display_name: displayName.trim(),
          version: version.trim() || null,
          emits_json: emits,
          limitations_json: limitations,
          metadata_json: metadata,
        });
      }
      onOpenChange(false);
      onSaved(saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{editing ? "Edit Sensor" : "Create Sensor"}</DialogTitle>
        </DialogHeader>

        <div className="space-y-3 py-2">
          {error && (
            <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
              {error}
            </div>
          )}

          <div className="space-y-1">
            <Label>Key</Label>
            <Input
              value={key}
              onChange={(e) => setKey(e.target.value)}
              disabled={!!editing}
            />
            {editing && (
              <p className="text-xs text-muted-foreground">
                Key is immutable once created.
              </p>
            )}
          </div>

          <div className="space-y-1">
            <Label>Type</Label>
            <Select value={type} onValueChange={setType}>
              <SelectTrigger>
                {sensorTypes.find((t) => t.id === type)?.label ?? "Select type"}
              </SelectTrigger>
              <SelectContent>
                {sensorTypes.map((t) => (
                  <SelectItem key={t.id} value={t.id}>
                    {t.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1">
            <Label>Display Name</Label>
            <Input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
            />
          </div>

          <div className="space-y-1">
            <Label>Version (optional)</Label>
            <Input value={version} onChange={(e) => setVersion(e.target.value)} />
          </div>

          <div className="pt-1">
            <button
              type="button"
              className="text-xs text-muted-foreground underline underline-offset-2"
              onClick={() => setAdvancedOpen((v) => !v)}
            >
              {advancedOpen ? "Hide advanced" : "Show advanced"}
            </button>

            {advancedOpen && (
              <div className="mt-2 space-y-3">
                <p className="text-xs text-muted-foreground">
                  Optional raw JSON — the shape a sensor emits, its known
                  limitations, and any other metadata. Sensor-type-specific,
                  intentionally not a fixed schema.
                </p>

                <div className="space-y-1">
                  <Label>Emits (JSON)</Label>
                  <Textarea
                    value={emitsJson}
                    onChange={(e) => setEmitsJson(e.target.value)}
                    rows={3}
                    placeholder="{}"
                  />
                  {jsonErrors.emitsJson && (
                    <p className="text-xs text-destructive">
                      {jsonErrors.emitsJson}
                    </p>
                  )}
                </div>

                <div className="space-y-1">
                  <Label>Limitations (JSON)</Label>
                  <Textarea
                    value={limitationsJson}
                    onChange={(e) => setLimitationsJson(e.target.value)}
                    rows={3}
                    placeholder="{}"
                  />
                  {jsonErrors.limitationsJson && (
                    <p className="text-xs text-destructive">
                      {jsonErrors.limitationsJson}
                    </p>
                  )}
                </div>

                <div className="space-y-1">
                  <Label>Metadata (JSON)</Label>
                  <Textarea
                    value={metadataJson}
                    onChange={(e) => setMetadataJson(e.target.value)}
                    rows={3}
                    placeholder="{}"
                  />
                  {jsonErrors.metadataJson && (
                    <p className="text-xs text-destructive">
                      {jsonErrors.metadataJson}
                    </p>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button
            onClick={handleSave}
            disabled={saving || !key.trim() || !type || !displayName.trim()}
          >
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
