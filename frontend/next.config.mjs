/** @type {import('next').NextConfig} */
const backendUrl = process.env.BACKEND_INTERNAL_URL || "http://backend:8000";

const nextConfig = {
  reactStrictMode: true,
  experimental: {
    cpus: 1,
    // Allow up to 5 minutes for local Ollama LLM inference (/summary, /questions, /ai-task, /chat) and large ZIP uploads
    proxyTimeout: 300_000,
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
      {
        source: "/health",
        destination: `${backendUrl}/health`,
      },
    ];
  },
};
export default nextConfig;
