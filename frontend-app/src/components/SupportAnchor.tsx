"use client";

import { useEffect, useState, type ComponentProps } from "react";

// Cloudflare rewrites server-rendered mailto links to a 404 URL before hydration.
export function SupportAnchor({ href, ...props }: ComponentProps<"a">) {
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  return <a {...props} href={!ready && href?.startsWith("mailto:") ? "/legal" : href} />;
}
