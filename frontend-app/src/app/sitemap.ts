import type { MetadataRoute } from "next";

export default function sitemap(): MetadataRoute.Sitemap {
  const base = process.env.NEXT_PUBLIC_SITE_URL || "https://ancap.cloud";
  return ["/", "/ai/workflows", "/pricing", "/developers", "/economy", "/investors", "/markets", "/projects"]
    .map(path => ({ url: new URL(path, base).href }));
}
