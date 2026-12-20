import path from "node:path";
import type { NextConfig } from "next";

const paymentUrl =
  process.env.PAYMENT_SERVICE_URL || "https://paypulse-payment-service.onrender.com";
const telemetryUrl =
  process.env.TELEMETRY_SERVICE_URL || "https://paypulse-telemetry-service.onrender.com";
const aiUrl =
  process.env.AI_ENGINE_URL || "https://paypulse-ai-engine.onrender.com";
const incidentUrl =
  process.env.INCIDENT_SERVICE_URL || "https://paypulse-incident-service.onrender.com";

const enableCloudProxy = Boolean(process.env.VERCEL || process.env.ENABLE_VERCEL_PROXY === "true");

const nextConfig: NextConfig = {
  output: "standalone",
  outputFileTracingRoot: path.join(__dirname),
  poweredByHeader: false,
  async rewrites() {
    if (!enableCloudProxy) {
      return [];
    }
    return [
      {
        source: "/api/payments/simulator/:path*",
        destination: `${paymentUrl}/api/v1/simulator/:path*`,
      },
      {
        source: "/api/payments/simulator",
        destination: `${paymentUrl}/api/v1/simulator`,
      },
      {
        source: "/api/payments/:path*",
        destination: `${paymentUrl}/api/v1/payments/:path*`,
      },
      {
        source: "/api/payments",
        destination: `${paymentUrl}/api/v1/payments/`,
      },
      {
        source: "/api/telemetry/:path*",
        destination: `${telemetryUrl}/api/v1/telemetry/:path*`,
      },
      {
        source: "/api/telemetry",
        destination: `${telemetryUrl}/api/v1/telemetry`,
      },
      {
        source: "/api/ai/:path*",
        destination: `${aiUrl}/api/v1/ai/:path*`,
      },
      {
        source: "/api/ai",
        destination: `${aiUrl}/api/v1/ai`,
      },
      {
        source: "/api/incidents/:path*",
        destination: `${incidentUrl}/api/v1/incidents/:path*`,
      },
      {
        source: "/api/incidents",
        destination: `${incidentUrl}/api/v1/incidents/`,
      },
    ];
  },
};

export default nextConfig;
