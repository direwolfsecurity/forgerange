/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";

import { HexTile } from "./HexTile";

export function HexTileSmall(props: any) {
  return (
    <HexTile
      {...props}
      className={`
        w-40 h-40 p-3 text-xs
      `}
    />
  );
}
export function HexTileWide(props: any) {
  return (
    <HexTile
      {...props}
      className={`
        w-72 h-40 
      `}
    />
  );
}
