"use client";

// Play > Economy: every resource of the class economy, each with a button that
// opens it already signed in (a one-time link, so there is no second password).

import { useCallback, useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";

import { api } from "@/lib/api";
import type { EconomyResource, MyEconomy } from "@/lib/api/economy";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { Button } from "@/components/ui/button";

export default function EconomyPage() {
  const [data, setData] = useState<MyEconomy | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [opening, setOpening] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api.myEconomy());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the economy");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function open(resource: EconomyResource) {
    setError(null);
    setOpening(resource.id);
    // Open the tab during the click: browsers block one that opens later.
    const tab = window.open("", "_blank");
    if (tab) tab.opener = null;
    try {
      const { url } = await api.openEconomyResource(resource.id);
      if (tab) tab.location.replace(url);
      else window.location.assign(url);
    } catch (err) {
      tab?.close();
      setError(err instanceof Error ? err.message : `Could not open ${resource.label}`);
    } finally {
      setOpening(null);
    }
  }

  return (
    <div className="p-6 space-y-6 max-w-4xl">
      <div>
        <h1 className="font-comp-display text-2xl text-comp-text">Economy</h1>
        <p className="mt-1 text-sm text-comp-text-dim">
          Each resource has its own server. The button opens it and signs you in.
        </p>
      </div>

      {error && (
        <p className="text-sm text-destructive" role="alert">
          {error}
        </p>
      )}

      {data && data.resources.length === 0 && (
        <p className="text-sm text-comp-text-dim">Your class has no economy yet.</p>
      )}

      {data && data.resources.length > 0 && (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            {data.resources.map((r) => (
              <Panel key={r.id}>
                <PanelBody className="flex items-center justify-between gap-4">
                  <div>
                    <h2 className="text-lg text-comp-text">{r.label}</h2>
                    {r.unit && <p className="text-sm text-comp-text-dim">Counted in {r.unit}</p>}
                  </div>
                  <Button onClick={() => void open(r)} disabled={opening !== null}>
                    <ExternalLink className="w-4 h-4 mr-1" />
                    {opening === r.id ? "Opening…" : `Open ${r.label}`}
                  </Button>
                </PanelBody>
              </Panel>
            ))}
          </div>
          <p className="text-sm text-comp-text-dim">
            {data.wallet_linked
              ? "Your wallet is linked on every resource. To collect on a new one, or on another computer, press Load my wallet file there."
              : "Open one resource and press Make my wallet. After about a minute, open the others and press Load my wallet file."}
          </p>
        </>
      )}
    </div>
  );
}
