// frontend/components/targets/TargetInstanceStatus.tsx

"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ProvisionButton } from "./ProvisionButton";

type TargetInstanceMetadata = {
  ip_address?: string | null;
  infra_ref?: string | null;
  provision_error?: string | null;
};

type TargetInstance = {
  id: string;
  state: "pending" | "provisioning" | "running" | "error" | string;
  metadata_json?: TargetInstanceMetadata | null;
};

type Props = {
  initialInstance: TargetInstance;
};

export function TargetInstanceStatus({ initialInstance }: Props) {
  const [instance, setInstance] = useState<TargetInstance>(initialInstance);
  const [polling, setPolling] = useState(
    initialInstance.state === "provisioning"
  );

  useEffect(() => {
    if (!polling) return;

    const timer = setInterval(async () => {
      try {
        const updated: TargetInstance =
          await api.getTargetInstance(instance.id);

        setInstance(updated);

        if (
          updated.state === "running" ||
          updated.state === "error"
        ) {
          setPolling(false);
        }
      } catch (err) {
        console.error("Polling failed:", err);
        setPolling(false);
      }
    }, 3000);

    return () => clearInterval(timer);
  }, [polling, instance.id]);

  return (
    <div className="space-y-2 text-sm">
      <div>
        <strong>Status:</strong>{" "}
        <span className="capitalize">{instance.state}</span>
      </div>

      {instance.state === "running" && (
        <>
          <div>
            <strong>IP:</strong>{" "}
            {instance.metadata_json?.ip_address ?? "—"}
          </div>
          <div>
            <strong>Infra Ref:</strong>{" "}
            {instance.metadata_json?.infra_ref ?? "—"}
          </div>
        </>
      )}

      {instance.state === "error" && (
        <div className="text-red-500">
          {instance.metadata_json?.provision_error ??
            "Provisioning failed"}
        </div>
      )}

      <ProvisionButton
        instanceId={instance.id}
        state={instance.state}
        onProvisioningStarted={() => setPolling(true)}
      />
    </div>
  );
}
