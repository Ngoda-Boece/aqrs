import type { NextConfig } from "next";

// Les appels /api/* sont relayes vers l'API FastAPI (pas de CORS, une seule origine pour le navigateur).
const API = process.env.AQRS_API_URL ?? "http://127.0.0.1:8100";

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${API}/api/:path*` },
      { source: "/health", destination: `${API}/health` },
    ];
  },
  // L'appel d'un workflow peut durer : on laisse le relais attendre l'API.
  experimental: { proxyTimeout: 600_000 },
};

export default nextConfig;
