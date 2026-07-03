// frontend/app/(authed)/events/layout.tsx
//
// Competition-surface theme boundary. Loads the tactical-HUD fonts and scopes
// their CSS variables to this subtree only via the wrapper className — the
// rest of the app (admin pages) is unaffected. See globals.css's
// "COMPETITION SURFACE TOKENS" block for the color tokens this pairs with.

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

export default function EventsLayout({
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
