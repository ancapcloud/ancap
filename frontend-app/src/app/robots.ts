import type { MetadataRoute } from "next";

export default function robots(): MetadataRoute.Robots {
  const base = process.env.NEXT_PUBLIC_SITE_URL || "https://ancap.cloud";
  return {
    rules: { userAgent: "*", allow: "/", disallow: ["/api/", "/internal/", "/dashboard/", "/admin/"] },
    sitemap: new URL("/sitemap.xml", base).href,
  };
}
