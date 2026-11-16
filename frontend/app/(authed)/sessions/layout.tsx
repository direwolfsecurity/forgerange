// frontend/app/(authed)/sessions/layout.tsx
//
// Competition-surface theme boundary, mirrors events/layout.tsx — /sessions
// isn't nested under /events, so it needs its own copy of the same
// font-loading + theme-scoping wrapper. See globals.css's "COMPETITION
// SURFACE TOKENS" block for the color tokens this pairs with.

import { Chakra_Petch, IBM_Plex_Sans, IBM_Plex_Mono } from "next/font/google";
import { cn } from "@/lib/utils";

const chakraPetch = Chakra_Petch({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-chakra-petch",
});

const ibmPlexSans = IBM_Plex_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-ibm-plex-sans",
});

const ibmPlexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-ibm-plex-mono",
});

export default function SessionsLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        chakraPetch.variable,
        ibmPlexSans.variable,
        ibmPlexMono.variable,
        "competition-theme",
        "bg-comp-base text-comp-text font-comp-body min-h-full"
      )}
    >
      {children}
    </div>
  );
}
