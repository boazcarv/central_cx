import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Os JSONs em data/ são lidos em tempo de execução (fs) apenas no servidor.
  outputFileTracingIncludes: { "/**": ["./data/*.json"] },
};

export default nextConfig;
