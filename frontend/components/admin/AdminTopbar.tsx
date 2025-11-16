"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronRight } from "lucide-react";

export default function AdminTopbar() {
  const pathname = usePathname();
  const segments = pathname.split("/").filter(Boolean);

  const crumbs = segments.slice(1); // skip "admin"

  // Better hex icon
  const Hex = ({ muted = false }) => (
    <span
      className="inline-block"
      style={{
        width: muted ? "12px" : "14px",
        height: muted ? "12px" : "14px",
        background: muted ? "#00ff6644" : "#00ff66",
        clipPath:
          "polygon(25% 0%, 75% 0%, 100% 50%, 75% 100%, 25% 100%, 0% 50%)",
        boxShadow: muted
          ? "0 0 4px #00ff6644"
          : "0 0 6px #00ff66aa, 0 0 12px #00ff6655",
        opacity: muted ? 0.7 : 1,
      }}
    ></span>
  );

  return (
    <div className="w-full border-b border-[#0f0]/20 bg-[#050505]/95 backdrop-blur-sm shadow-[0_0_15px_rgba(0,255,0,0.15)]">
      <div className="flex items-center px-6 py-4 gap-4 font-mono text-sm tracking-wide text-[#7dfd7d]">

        {/* Console label with bright hex */}
        <div className="flex items-center gap-2">
          <Hex />
          <span className="uppercase font-bold text-[#00ff66] tracking-wider">
            ADMIN CONSOLE
          </span>
        </div>

        <ChevronRight size={16} className="text-[#00ff66]/70" />

        {/* No crumbs -> Dashboard */}
        {crumbs.length === 0 && (
          <div className="flex items-center gap-2">
            <Hex muted />
            <span className="text-[#d0ffd0]/80">Dashboard</span>
          </div>
        )}

        {/* Multi-level breadcrumb */}
        {crumbs.map((segment, index) => {
          const href = "/admin/" + crumbs.slice(0, index + 1).join("/");

          const isLast = index === crumbs.length - 1;

          return (
            <div key={index} className="flex items-center gap-3">
              {/* hex becomes bright only on the last breadcrumb */}
              <Hex muted={!isLast} />

              <Link
                href={href}
                className={
                  isLast
                    ? "text-[#00ff88] font-bold"
                    : "text-[#b8ffb8] hover:text-[#00ff8c] transition-colors"
                }
              >
                {segment.charAt(0).toUpperCase() + segment.slice(1)}
              </Link>

              {!isLast && (
                <ChevronRight size={16} className="text-[#00ff66]/70" />
              )}
            </div>
          );
        })}
      </div>

      <div className="h-[1px] w-full bg-gradient-to-r from-transparent via-[#0f0]/30 to-transparent"></div>
    </div>
  );
}

