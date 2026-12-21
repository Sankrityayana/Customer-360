import type { NextConfig } from "next";

// The API is proxied under /api so cookies stay first-party: the browser only ever talks to
// the frontend's origin, and no third-party cookie rules apply.
const config: NextConfig = {
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.API_ORIGIN ?? "http://localhost:8000"}/api/:path*`,
      },
    ];
  },
};

export default config;
