"use client";

// The footer on every page: which ForgeRange code is running. "Server" is the
// backend's commit (from /api/version), "pages" is the commit the web pages
// were built from (read when `npm run build` ran, in next.config.ts). After an
// update both should be the newest commit on GitHub. If they differ, one half
// was not restarted or rebuilt, and the footer says so.

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { ServerVersion } from "@/lib/api/version";
import { cn } from "@/lib/utils";

const PAGES_COMMIT = process.env.NEXT_PUBLIC_FORGERANGE_COMMIT || "";
const PAGES_BUILT = process.env.NEXT_PUBLIC_FORGERANGE_BUILT || "";
const REPO = "https://github.com/direwolfsecurity/forgerange/commit/";

function Commit({ id }: { id: string }) {
  return (
    <a
      href={REPO + id}
      target="_blank"
      rel="noopener noreferrer"
      className="font-mono underline-offset-2 hover:underline"
      title={id}
    >
      {id.slice(0, 7)}
    </a>
  );
}

export function VersionFooter({ className }: { className?: string }) {
  const [server, setServer] = useState<ServerVersion | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    api
      .getServerVersion()
      .then(setServer)
      .catch(() => setFailed(true));
  }, []);

  const mismatch =
    !!server?.commit && !!PAGES_COMMIT && server.commit !== PAGES_COMMIT;
  const built = PAGES_BUILT
    ? new Date(PAGES_BUILT).toLocaleString([], {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "";

  return (
    <footer
      className={cn(
        "flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-1.5 text-[11px] text-muted-foreground",
        className,
      )}
    >
      <span>ForgeRange {server ? `v${server.version}` : ""}</span>
      <span>
        server{" "}
        {server?.commit ? (
          <Commit id={server.commit} />
        ) : failed ? (
          "not answering"
        ) : (
          "…"
        )}
      </span>
      <span>
        pages {PAGES_COMMIT ? <Commit id={PAGES_COMMIT} /> : "unknown"}
        {built && ` (built ${built})`}
      </span>
      {mismatch && (
        <span className="text-comp-signal">
          Server and pages are different code: restart the backend or rebuild
          the pages.
        </span>
      )}
    </footer>
  );
}
