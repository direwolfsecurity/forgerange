"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import {
  ASSET_KINDS,
  ASSET_STATUSES,
  ASSET_ZONES,
  type AssetAddress,
  type AssetKind,
  type AssetStatus,
  type AssetZone,
  type RangeAsset,
  type RangeAssetInput,
} from "@/lib/api/rangeAssets";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

import { KIND_LABEL, STATUS_LABEL, ZONE_LABEL } from "./labels";

const SELECT_CLASS =
  "h-9 w-full rounded-md border border-input bg-background px-2 text-sm";

// Text fields, in the order they appear in the form.
type TextKey =
  | "name" | "role" | "platform" | "mgmt_address" | "seat_network" | "host"
  | "login_user" | "ssh_alias" | "build_guide" | "oxidized_name"
  | "oxidized_model" | "oxidized_group" | "ssh_port"
  | "check_name" | "greyctl_name" | "notes";

type FormState = Record<TextKey, string> & {
  kind: AssetKind;
  zone: AssetZone;
  status: AssetStatus;
  addresses: string;
};

const EMPTY: FormState = {
  name: "", role: "", platform: "", mgmt_address: "", seat_network: "",
  host: "", login_user: "", ssh_alias: "", build_guide: "", oxidized_name: "",
  oxidized_model: "", oxidized_group: "", ssh_port: "",
  check_name: "", greyctl_name: "", notes: "",
  kind: "vm", zone: "grey", status: "planned", addresses: "",
};

// One address per line: "172.16.11.254 vlan 110 GREY" (same as the CSV).
function addressesToText(list: AssetAddress[]): string {
  return list
    .map((a) =>
      [a.prefix != null ? `${a.address}/${a.prefix}` : a.address, a.vlan != null ? `vlan ${a.vlan}` : "", a.label ?? ""]
        .filter(Boolean)
        .join(" ")
    )
    .join("\n");
}

function textToAddresses(text: string): AssetAddress[] {
  const out: AssetAddress[] = [];
  for (const raw of text.split(/[\n;]/)) {
    const words = raw.trim().split(/\s+/).filter(Boolean);
    if (!words.length) continue;
    const entry: AssetAddress = { address: words[0] };
    let rest = words.slice(1);
    if (rest.length >= 2 && rest[0].toLowerCase() === "vlan") {
      entry.vlan = Number(rest[1]);
      rest = rest.slice(2);
    }
    if (rest.length) entry.label = rest.join(" ");
    out.push(entry);
  }
  return out;
}

function fromAsset(a: RangeAsset): FormState {
  return {
    name: a.name, role: a.role, platform: a.platform ?? "",
    mgmt_address: a.mgmt_address ?? "", seat_network: a.seat_network ?? "",
    host: a.host ?? "", login_user: a.login_user ?? "",
    ssh_alias: a.ssh_alias ?? "", build_guide: a.build_guide ?? "",
    oxidized_name: a.oxidized_name ?? "", check_name: a.check_name ?? "",
    oxidized_model: a.oxidized_model ?? "", oxidized_group: a.oxidized_group ?? "",
    ssh_port: a.ssh_port != null ? String(a.ssh_port) : "",
    greyctl_name: a.greyctl_name ?? "", notes: a.notes,
    kind: a.kind, zone: a.zone, status: a.status,
    addresses: addressesToText(a.addresses),
  };
}

function toInput(f: FormState): RangeAssetInput {
  const opt = (v: string) => (v.trim() === "" ? null : v.trim());
  return {
    name: f.name.trim(),
    kind: f.kind,
    zone: f.zone,
    status: f.status,
    role: f.role.trim(),
    notes: f.notes.trim(),
    platform: opt(f.platform),
    mgmt_address: opt(f.mgmt_address),
    seat_network: opt(f.seat_network),
    host: opt(f.host),
    login_user: opt(f.login_user),
    ssh_alias: opt(f.ssh_alias),
    build_guide: opt(f.build_guide),
    oxidized_name: opt(f.oxidized_name),
    oxidized_model: opt(f.oxidized_model),
    oxidized_group: opt(f.oxidized_group),
    ssh_port: f.ssh_port.trim() === "" ? null : Number(f.ssh_port.trim()),
    check_name: opt(f.check_name),
    greyctl_name: opt(f.greyctl_name),
    addresses: textToAddresses(f.addresses),
  };
}

export function AssetFormDialog({
  open,
  onOpenChange,
  editing,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  editing: RangeAsset | null;
  onSaved: () => void;
}) {
  const [form, setForm] = useState<FormState>(EMPTY);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setForm(editing ? fromAsset(editing) : EMPTY);
    setError(null);
  }, [open, editing]);

  function set<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  function field(key: TextKey, label: string, hint?: string, mono = false) {
    return (
      <div className="space-y-1">
        <Label htmlFor={`asset-${key}`}>{label}</Label>
        <Input
          id={`asset-${key}`}
          className={mono ? "font-mono" : undefined}
          value={form[key]}
          onChange={(e) => set(key, e.target.value)}
        />
        {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
      </div>
    );
  }

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const body = toInput(form);
      if (editing) {
        await api.updateRangeAsset(editing.id, body);
      } else {
        await api.createRangeAsset(body);
      }
      onSaved();
      onOpenChange(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{editing ? `Edit ${editing.name}` : "Add a device"}</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {error && (
            <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm whitespace-pre-wrap">
              {error}
            </div>
          )}

          <p className="text-xs text-muted-foreground">
            No passwords here. Anything that looks like a password or a
            password hash is refused.
          </p>

          <div className="grid gap-3 sm:grid-cols-2">
            {field("name", "Name", "Short and unique, like edge-1 or fp-101.")}
            <div className="space-y-1">
              <Label htmlFor="asset-status">Status</Label>
              <select
                id="asset-status"
                className={SELECT_CLASS}
                value={form.status}
                onChange={(e) => set("status", e.target.value as AssetStatus)}
              >
                {ASSET_STATUSES.map((s) => (
                  <option key={s} value={s}>{STATUS_LABEL[s]}</option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="asset-kind">Kind</Label>
              <select
                id="asset-kind"
                className={SELECT_CLASS}
                value={form.kind}
                onChange={(e) => set("kind", e.target.value as AssetKind)}
              >
                {ASSET_KINDS.map((k) => (
                  <option key={k} value={k}>{KIND_LABEL[k]}</option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="asset-zone">Area</Label>
              <select
                id="asset-zone"
                className={SELECT_CLASS}
                value={form.zone}
                onChange={(e) => set("zone", e.target.value as AssetZone)}
              >
                {ASSET_ZONES.map((z) => (
                  <option key={z} value={z}>{ZONE_LABEL[z]}</option>
                ))}
              </select>
            </div>
          </div>

          {field("role", "Role", "What it does, in a few words.")}

          <div className="grid gap-3 sm:grid-cols-2">
            {field("platform", "Model / OS", "Example: Catalyst 3750v2-48PS, Ubuntu 24.04 LXC.")}
            {field("host", "Runs on", "pve5, physical, a Pi…")}
            {field("mgmt_address", "Management IP", "Where you SSH or browse to manage it.", true)}
            {field("seat_network", "Seat network", "Blue firewalls only. Example: 192.168.101.0/24.", true)}
            {field("login_user", "Login username", "The username only.", true)}
            {field("ssh_alias", "SSH alias", "The Host name in ~/.ssh/config.", true)}
          </div>

          <div className="space-y-1">
            <Label htmlFor="asset-addresses">Other addresses</Label>
            <Textarea
              id="asset-addresses"
              className="font-mono text-sm"
              rows={4}
              value={form.addresses}
              onChange={(e) => set("addresses", e.target.value)}
              placeholder={"172.16.11.254 vlan 110 GREY\n172.16.12.254 vlan 120 WHITECELL"}
            />
            <p className="text-xs text-muted-foreground">
              One per line: the address (add <code>/30</code> for a small link; /24 is assumed), then optionally <code>vlan N</code>, then a label.
            </p>
          </div>

          {field("build_guide", "Build guide", "Path in the range repo, like network/devices/core/.")}

          <div className="space-y-1">
            <p className="text-sm font-medium">Config backups and Ansible</p>
            <p className="text-xs text-muted-foreground">
              Give a network device an Oxidized name and model, and once its status is Building, Built or
              Verified, ForgeRange sends it to the backup server: Oxidized backs it up and rangeplay (Ansible)
              can change it. The device login stays on the backup server, never here.
            </p>
          </div>
          <div className="grid gap-3 sm:grid-cols-4">
            {field("oxidized_name", "Oxidized name", "Its node name, like fp-101.", true)}
            {field("oxidized_model", "Model", "ios (3750, 2811) or asa (Firepower).", true)}
            {field("oxidized_group", "Group", "Picks the login: core, edge, firepower, teamrouter.", true)}
            {field("ssh_port", "SSH port", "Blank = 22.", true)}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            {field("check_name", "core-check name", "Its line on the status board.", true)}
            {field("greyctl_name", "greyctl name", "Its name in greyctl.", true)}
          </div>

          <div className="space-y-1">
            <Label htmlFor="asset-notes">Notes</Label>
            <Textarea
              id="asset-notes"
              rows={3}
              value={form.notes}
              onChange={(e) => set("notes", e.target.value)}
            />
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)} disabled={saving}>
            Cancel
          </Button>
          <Button onClick={() => void save()} disabled={saving || !form.name.trim()}>
            {saving ? "Saving…" : editing ? "Save changes" : "Add device"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
