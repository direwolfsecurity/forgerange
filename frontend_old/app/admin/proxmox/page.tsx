"use client";

import { useEffect, useState, type CSSProperties } from "react";
import { useForm, type SubmitHandler, type Resolver } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";

import { z } from "@/lib/validation";
import { api } from "@/lib/api";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import { Server, Plus, Edit2, Trash2, Wifi, RefreshCw } from "lucide-react";

// ------------------------------------------------------
// Types aligned with backend
// ------------------------------------------------------
type ProxmoxNode = {
  id: string;
  name?: string | null;
  ip_address: string;
  api_url: string;
  username: string;
  status?: string | null;
  last_checked?: string | null;
  created_at: string;
};

export type ProxmoxNodeCreatePayload = {
  name?: string | null;
  ip_address: string;
  api_url: string;
  username: string;
  password: string;
};

export type ProxmoxNodeUpdatePayload = {
  name?: string | null;
  ip_address?: string;
  api_url?: string;
  username?: string;
  password?: string;
  status?: string;
};

// ------------------------------------------------------
// Zod schema for the dialog form
// ------------------------------------------------------
const proxmoxNodeSchema = z.object({
  name: z.string().trim().optional().default(""),
  ip_address: z
    .string()
    .trim()
    .min(1, "IP address is required")
    .regex(
      /^([0-9]{1,3}\.){3}[0-9]{1,3}$/,
      "IP should be in dotted decimal format (e.g., 192.168.100.17)"
    ),
  api_url: z
    .string()
    .trim()
    .min(1, "API URL is required")
    .url("API URL must be a valid URL (include http/https)"),
  username: z.string().trim().min(1, "Username is required"),
  password: z.string().trim().optional(),
});

type ProxmoxNodeFormValues = z.infer<typeof proxmoxNodeSchema>;

// ------------------------------------------------------
// Status helpers
// ------------------------------------------------------
function statusLabel(status?: string | null): string {
  if (!status) return "unknown";
  return status;
}

function statusClasses(status?: string | null): string {
  const s = (status || "unknown").toLowerCase();
  switch (s) {
    case "online":
      return "bg-emerald-900/40 border-emerald-500/60 text-emerald-200";
    case "unreachable":
      return "bg-red-900/40 border-red-500/60 text-red-200";
    case "auth_failed":
      return "bg-amber-900/40 border-amber-500/60 text-amber-200";
    default:
      return "bg-slate-900/40 border-slate-500/60 text-slate-200";
  }
}

function statusGlowColor(status?: string | null): string {
  const s = (status || "unknown").toLowerCase();
  switch (s) {
    case "online":
      return "#22c55e"; // green
    case "unreachable":
      return "#ef4444"; // red
    case "auth_failed":
      return "#f97316"; // orange
    default:
      return "#64748b"; // slate
  }
}

// ===================================================================
// MAIN PAGE
// ===================================================================
export default function ProxmoxNodesPage() {
  const [nodes, setNodes] = useState<ProxmoxNode[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [editNode, setEditNode] = useState<ProxmoxNode | null>(null);
  const [testingNodeId, setTestingNodeId] = useState<string | null>(null);

  // Load nodes
  async function loadNodes() {
    setLoading(true);
    setError(null);
    try {
      const data = await api.listProxmoxNodes();
      setNodes(Array.isArray(data) ? data : []);
    } catch (err) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to load Proxmox nodes");
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadNodes();
  }, []);

  // CREATE
  async function handleCreateNode(payload: ProxmoxNodeCreatePayload) {
    setSaving(true);
    setError(null);
    try {
      await api.createProxmoxNode(payload);
      setCreateOpen(false);
      await loadNodes();
    } catch (err) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to create Proxmox node");
      }
    } finally {
      setSaving(false);
    }
  }

  // UPDATE
  async function handleUpdateNode(
    id: string,
    payload: Omit<ProxmoxNodeUpdatePayload, "status">
  ) {
    setSaving(true);
    setError(null);
    try {
      const data: Omit<ProxmoxNodeUpdatePayload, "status"> = { ...payload };
      if (!data.password) {
        delete data.password;
      }
      await api.updateProxmoxNode(id, data);
      setEditNode(null);
      await loadNodes();
    } catch (err) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to update Proxmox node");
      }
    } finally {
      setSaving(false);
    }
  }

  // DELETE
  async function handleDeleteNode(node: ProxmoxNode) {
    if (!confirm(`Delete Proxmox node "${node.name || node.ip_address}"?`)) {
      return;
    }

    setError(null);
    try {
      await api.deleteProxmoxNode(node.id);
      await loadNodes();
    } catch (err) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to delete Proxmox node");
      }
    }
  }

  // TEST CONNECTION
  async function handleTestConnection(node: ProxmoxNode) {
    setTestingNodeId(node.id);
    setError(null);
    try {
      await api.testProxmoxNode(node.id);
      await loadNodes();
    } catch (err) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Test connection failed");
      }
    } finally {
      setTestingNodeId(null);
    }
  }

  if (loading) {
    return (
      <div className="p-8 text-sm text-slate-300">
        Loading Proxmox nodes…
      </div>
    );
  }

  return (
    <div className="p-8 space-y-4">
      {/* HEADER */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-purple-200">Proxmox Nodes</h1>
          <p className="text-sm text-slate-400">
            Register Proxmox hypervisors used by the ForgeRange platform and
            test their connectivity.
          </p>
        </div>

        <Button
          className="gap-2 bg-purple-600 hover:bg-purple-500 text-white"
          onClick={() => setCreateOpen(true)}
        >
          <Plus className="w-4 h-4" />
          Add Node
        </Button>
      </div>

      {/* ERROR */}
      {error && (
        <div className="rounded-md border border-red-500/40 bg-red-900/40 px-3 py-2 text-sm text-red-100">
          {error}
        </div>
      )}

      {/* TABLE */}
      <div className="rounded-xl border border-purple-500/40 bg-slate-950/80 shadow-fr-soft overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow className="border-b border-purple-500/40">
              <TableHead className="w-[90px]">Node</TableHead>
              <TableHead>Name / IP</TableHead>
              <TableHead>API URL</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Last Checked</TableHead>
              <TableHead className="text-right pr-6">Actions</TableHead>
            </TableRow>
          </TableHeader>

          <TableBody>
            {nodes.map((node) => {
              const glow = statusGlowColor(node.status);
              const hexStyle: CSSProperties & Record<string, string> = {
                "--team-color": glow,
              };


              return (
                <TableRow
                  key={node.id}
                  className="border-b border-purple-500/20 hover:bg-slate-900/60"
                >
                  {/* HEX ICON */}
                  <TableCell>
                    <div
                      className="fr-hex-wrap fr-team-glow w-12 h-12"
                      style={hexStyle}
                    >
                      <div className="fr-hex w-full h-full bg-gradient-to-br from-fr-orange to-fr-blue flex items-center justify-center border border-fr-border shadow-fr-soft">
                        <Server className="w-6 h-6 text-slate-100" />
                      </div>
                    </div>
                  </TableCell>

                  {/* NAME / IP */}
                  <TableCell>
                    <div className="flex flex-col">
                      <span className="text-sm font-semibold text-slate-100">
                        {node.name || node.ip_address}
                      </span>
                      <span className="text-xs text-slate-400">
                        {node.ip_address}
                      </span>
                    </div>
                  </TableCell>

                  {/* API URL */}
                  <TableCell>
                    <span className="text-xs text-slate-300 break-all">
                      {node.api_url}
                    </span>
                  </TableCell>

                  {/* STATUS */}
                  <TableCell>
                    <span
                      className={
                        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium " +
                        statusClasses(node.status)
                      }
                    >
                      <span
                        className="inline-block h-1.5 w-1.5 rounded-full"
                        style={{ backgroundColor: statusGlowColor(node.status) }}
                      />
                      {statusLabel(node.status)}
                    </span>
                  </TableCell>

                  {/* LAST CHECKED */}
                  <TableCell>
                    <span className="text-xs text-slate-300">
                      {node.last_checked
                        ? new Date(node.last_checked).toLocaleString()
                        : "Never"}
                    </span>
                  </TableCell>

                  {/* ACTIONS */}
                  <TableCell className="text-right">
                    <div className="flex justify-end gap-2">
                      {/* Edit */}
                      <Button
                        size="icon"
                        variant="ghost"
                        className="text-slate-100 hover:bg-purple-500/20"
                        onClick={() => setEditNode(node)}
                        title="Edit node"
                      >
                        <Edit2 className="w-4 h-4" />
                      </Button>

                      {/* Test */}
                      <Button
                        size="icon"
                        variant="ghost"
                        title="Test connection"
                        className="text-emerald-300 hover:bg-emerald-500/20"
                        onClick={() => handleTestConnection(node)}
                        disabled={testingNodeId === node.id}
                      >
                        {testingNodeId === node.id ? (
                          <RefreshCw className="w-4 h-4 animate-spin" />
                        ) : (
                          <Wifi className="w-4 h-4" />
                        )}
                      </Button>

                      {/* Delete */}
                      <Button
                        size="icon"
                        variant="ghost"
                        title="Delete node"
                        className="text-red-400 hover:bg-red-500/20"
                        onClick={() => handleDeleteNode(node)}
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              );
            })}

            {nodes.length === 0 && (
              <TableRow>
                <TableCell
                  colSpan={6}
                  className="py-8 text-center text-sm text-slate-400"
                >
                  No nodes registered yet. Click{" "}
                  <span className="text-purple-200 font-semibold">Add Node</span>{" "}
                  to register your first Proxmox hypervisor.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>

      {/* CREATE DIALOG */}
      <ProxmoxNodeDialog
        mode="create"
        open={createOpen}
        onOpenChange={setCreateOpen}
        title="Add Proxmox Node"
        onSubmit={handleCreateNode}
        saving={saving}
      />

      {/* EDIT DIALOG */}
      {editNode && (
        <ProxmoxNodeDialog
          mode="edit"
          open={Boolean(editNode)}
          onOpenChange={(isOpen) => setEditNode(isOpen ? editNode : null)}
          title={`Edit: ${editNode.name || editNode.ip_address}`}
          initial={editNode}
          onSubmit={(data) => handleUpdateNode(editNode.id, data)}
          saving={saving}
        />
      )}
    </div>
  );
}

// ===================================================================
// DIALOG COMPONENT — RHF + Zod, no setState in effects
// ===================================================================
type ProxmoxNodeDialogBaseProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  saving?: boolean;
};

type ProxmoxNodeDialogCreateProps = ProxmoxNodeDialogBaseProps & {
  mode: "create";
  onSubmit: (data: ProxmoxNodeCreatePayload) => void | Promise<void>;
  initial?: undefined;
};

type ProxmoxNodeDialogEditProps = ProxmoxNodeDialogBaseProps & {
  mode: "edit";
  onSubmit: (
    data: Omit<ProxmoxNodeUpdatePayload, "status">
  ) => void | Promise<void>;
  initial: ProxmoxNode;
};

type ProxmoxNodeDialogProps =
  | ProxmoxNodeDialogCreateProps
  | ProxmoxNodeDialogEditProps;

function ProxmoxNodeDialog(props: ProxmoxNodeDialogProps) {
  const { mode, open, onOpenChange, title, onSubmit, saving } = props;
  const initial = mode === "edit" ? props.initial : undefined;

  const resolver: Resolver<ProxmoxNodeFormValues> = zodResolver(
    proxmoxNodeSchema
  ) as Resolver<ProxmoxNodeFormValues>;

  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<ProxmoxNodeFormValues>({
    resolver,
    defaultValues: {
      name: initial?.name ?? "",
      ip_address: initial?.ip_address ?? "",
      api_url: initial?.api_url ?? "",
      username: initial?.username ?? "",
      password: "",
    },
  });

  // Reset whenever dialog opens or initial changes
  useEffect(() => {
    if (mode === "edit" && initial) {
      reset({
        name: initial.name ?? "",
        ip_address: initial.ip_address,
        api_url: initial.api_url,
        username: initial.username,
        password: "",
      });
    } else if (mode === "create") {
      reset({
        name: "",
        ip_address: "",
        api_url: "",
        username: "",
        password: "",
      });
    }
  }, [mode, initial, open, reset]);

  const ipAddress = watch("ip_address");
  const apiUrl = watch("api_url");

  // Auto-generate API URL based on IP address
  useEffect(() => {
    const trimmedIp = ipAddress.trim();
    if (!trimmedIp) {
      return;
    }

    const generated = `https://${trimmedIp}:8006/api2/json`;

    if (mode === "create") {
      if (apiUrl.trim() === "" || apiUrl.includes("api2")) {
        setValue("api_url", generated, { shouldValidate: true });
      }
      return;
    }

    if (mode === "edit") {
      if (apiUrl.trim() === "") {
        setValue("api_url", generated, { shouldValidate: true });
      }
    }
  }, [ipAddress, apiUrl, mode, setValue]);

  const onSubmitForm: SubmitHandler<ProxmoxNodeFormValues> = async (values) => {
    const basePayload = {
      name: values.name.trim() || undefined,
      ip_address: values.ip_address.trim(),
      api_url: values.api_url.trim(),
      username: values.username.trim(),
    };

    if (mode === "create") {
      // For create, password must be provided and non-empty (Zod ensures trimmed, we enforce presence)
      const password = (values.password ?? "").trim();
      if (!password) {
        return;
      }
      await onSubmit({
        ...basePayload,
        password,
      });
    } else {
      // edit
      const password = (values.password ?? "").trim();
      await onSubmit({
        ...basePayload,
        password: password || undefined,
      });
    }
  };

  const busy = Boolean(saving) || isSubmitting;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="bg-slate-950 border border-purple-500/40">
        <DialogHeader>
          <DialogTitle className="text-purple-200">{title}</DialogTitle>
        </DialogHeader>

        <form
          onSubmit={handleSubmit(onSubmitForm)}
          className="space-y-3 py-2"
          noValidate
        >
          {/* NAME */}
          <div>
            <label className="text-xs text-slate-300">
              Node Name <span className="opacity-60">(optional)</span>
            </label>
            <Input
              {...register("name")}
              className="bg-black/40 border-purple-500/40 text-slate-100"
              placeholder="e.g., R320-01"
            />
            {errors.name && (
              <p className="mt-1 text-[11px] text-red-300">
                {errors.name.message}
              </p>
            )}
          </div>

          {/* IP ADDRESS */}
          <div>
            <label className="text-xs text-slate-300">IP Address</label>
            <Input
              {...register("ip_address")}
              className="bg-black/40 border-purple-500/40 text-slate-100"
              placeholder="e.g., 192.168.100.17"
            />
            {errors.ip_address && (
              <p className="mt-1 text-[11px] text-red-300">
                {errors.ip_address.message}
              </p>
            )}
          </div>

          {/* API URL */}
          <div>
            <label className="text-xs text-slate-300">Proxmox API URL</label>
            <Input
              {...register("api_url")}
              className="bg-black/40 border-purple-500/40 text-slate-100"
              placeholder="e.g., https://192.168.100.17:8006/api2/json"
            />
            <p className="mt-1 text-[11px] text-slate-500">
              Must include scheme (http/https), host, port, and typically{" "}
              <code className="font-mono text-[10px]">/api2/json</code>
            </p>
            {errors.api_url && (
              <p className="mt-1 text-[11px] text-red-300">
                {errors.api_url.message}
              </p>
            )}
          </div>

          {/* USERNAME */}
          <div>
            <label className="text-xs text-slate-300">Username</label>
            <Input
              {...register("username")}
              className="bg-black/40 border-purple-500/40 text-slate-100"
              placeholder="e.g., root@pam"
            />
            {errors.username && (
              <p className="mt-1 text-[11px] text-red-300">
                {errors.username.message}
              </p>
            )}
          </div>

          {/* PASSWORD */}
          <div>
            <label className="text-xs text-slate-300">
              Password{" "}
              {mode === "edit" && (
                <span className="opacity-60">(leave blank to keep existing)</span>
              )}
            </label>
            <Input
              type="password"
              {...register("password")}
              className="bg-black/40 border-purple-500/40 text-slate-100"
              placeholder={
                mode === "edit"
                  ? "Leave blank to keep existing password"
                  : ""
              }
            />
            {errors.password && (
              <p className="mt-1 text-[11px] text-red-300">
                {errors.password.message}
              </p>
            )}
          </div>

          <DialogFooter className="mt-4">
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={busy}
              className="border-slate-500/40 text-slate-200"
            >
              Cancel
            </Button>

            <Button
              type="submit"
              disabled={busy}
              className="bg-purple-600 hover:bg-purple-500 text-white"
            >
              {busy ? "Saving…" : "Save"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
