/** @type {import('next').NextConfig} */
const nextConfig = {
  // Static files in out/, served by FastAPI. No Node server at runtime.
  output: "export",
  images: { unoptimized: true },
  trailingSlash: true,
};

export default nextConfig;
