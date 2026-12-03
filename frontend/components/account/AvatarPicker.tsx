"use client";

// My picture: an avatar, logo or any image. The server re-draws every upload
// as a 256x256 PNG, so only what you see here is ever stored.

import { useRef, useState } from "react";

import { api } from "@/lib/api";
import { announceMeChanged, uploadUrl } from "@/lib/api/teamEquipment";
import { Button } from "@/components/ui/button";

export function PersonPicture({
  username,
  avatarUrl,
  size = 32,
}: {
  username: string;
  avatarUrl: string | null | undefined;
  size?: number;
}) {
  const src = uploadUrl(avatarUrl);
  const style = { width: size, height: size };
  if (src) {
    return (
      // eslint-disable-next-line @next/next/no-img-element -- a small uploaded file, not a build asset
      <img
        src={src}
        alt=""
        style={style}
        className="rounded-md border border-comp-line object-cover shrink-0"
      />
    );
  }
  return (
    <span
      style={{ ...style, fontSize: Math.max(10, Math.round(size / 2.6)) }}
      className="inline-flex items-center justify-center rounded-md border border-comp-line bg-comp-panel font-comp-mono uppercase text-comp-text-dim shrink-0"
      aria-hidden
    >
      {username.slice(0, 2)}
    </span>
  );
}

export function AvatarPicker({
  username,
  avatarUrl,
}: {
  username: string;
  avatarUrl: string | null | undefined;
}) {
  const [current, setCurrent] = useState<string | null>(avatarUrl ?? null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  async function pick(file: File | undefined) {
    if (!file) return;
    setError(null);
    if (file.size > 5 * 1024 * 1024) {
      setError("That picture is too big (5 MB at most).");
      return;
    }
    setBusy(true);
    try {
      const out = await api.uploadMyAvatar(file);
      setCurrent(out.avatar_url);
      announceMeChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message.replace(/^API error \d+: /, "") : "Upload failed");
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await api.removeMyAvatar();
      setCurrent(null);
      announceMeChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove it");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex items-center gap-5">
      <PersonPicture username={username} avatarUrl={current} size={96} />
      <div className="space-y-2">
        <div className="flex flex-wrap gap-2">
          <Button type="button" onClick={() => input.current?.click()} disabled={busy}>
            {busy ? "Working…" : current ? "Change picture" : "Upload a picture"}
          </Button>
          {current && (
            <Button type="button" variant="outline" onClick={() => void remove()} disabled={busy}>
              Remove
            </Button>
          )}
        </div>
        <p className="text-xs text-comp-text-dim">
          An avatar, logo or any image: PNG, JPEG, GIF or WebP, up to 5 MB. It is cropped
          square. Your teammates and your teacher see it. Keep it school-appropriate.
        </p>
        {error && <p className="text-sm text-destructive">{error}</p>}
        <input
          ref={input}
          type="file"
          accept="image/png,image/jpeg,image/gif,image/webp"
          className="hidden"
          onChange={(e) => void pick(e.target.files?.[0])}
        />
      </div>
    </div>
  );
}
