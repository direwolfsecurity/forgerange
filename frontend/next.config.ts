import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      {
        source: "/uploads/:path*",
        destination: "http://192.168.100.202:8000/uploads/:path*", 
      },
    ];
  },
};

export default nextConfig;
