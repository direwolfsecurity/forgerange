// frontend/components/targets/ProvisionButton.tsx

"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Loader2 } from "lucide-react";

type Props = {
  instanceId: string;
  state: string;
  onProvisioningStarted?: () => void;
};

export function ProvisionButton({
  instanceId,
  state,
  onProvisioningStarted,
}: Props) {
  const [loading, setLoading] = useState(false);

  if (state === "running") return null;

  const disabled = loading || state === "provisioning";
  const label =
    state === "error" ? "Retry Provision" : "Provision";

  async function handleProvision() {
    setLoading(true);
    try {
      await api.provisionTargetInstance(instanceId);
      onProvisioningStarted?.();
    } catch (err) {
      console.error("Provision failed:", err);
    } finally {
      setLoading(false);
    }
  }

  return (
    <Button onClick={handleProvision} disabled={disabled}>
      {loading && (
        <Loader2 className="mr-2 h-4 w-4 animate-spin" />
      )}
      {state === "provisioning" ? "Provisioning…" : label}
    </Button>
  );
}
