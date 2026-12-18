// Keep requests and the HttpOnly session cookie on the frontend's origin.
const api = process.env.LEGALLENS_API_ORIGIN?.trim().replace(/\/+$/, "");
if (!api?.startsWith("https://") || new URL(api).origin !== api) {
  throw new Error("Set LEGALLENS_API_ORIGIN to the Render HTTPS origin without a path, e.g. https://your-service.onrender.com");
}

export const config = {
  framework: "vite",
  installCommand: "npm ci",
  buildCommand: "npm run build",
  outputDirectory: "dist",
  rewrites: [
    { source: "/api/:path*", destination: `${api}/api/:path*` },
    { source: "/sample", destination: "/index.html" },
    { source: "/scans/:id", destination: "/index.html" },
  ],
  headers: [
    {
      source: "/(.*)",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "no-referrer" },
        { key: "Content-Security-Policy", value: "default-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'" },
      ],
    },
  ],
};
