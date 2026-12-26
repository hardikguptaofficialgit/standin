import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  devIndicators: false,
  // The brand marks (share row, Google sign-in, model list) are local SVG files. The image
  // optimizer refuses SVG unless it is allowed here, which left every one of them as an empty
  // circle in production while working in dev. They are files this repo ships, not remote input.
  images: { dangerouslyAllowSVG: true, contentDispositionType: "inline" },
};

export default nextConfig;
