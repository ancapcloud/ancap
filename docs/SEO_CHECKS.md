# Public SEO regression checks

The primary crawl uses the initial HTML document head. A title streamed into the
body is not sufficient for HTML-only consumers. Use the existing Next metadata
API and canonical public URLs; do not make private account or run history pages
indexable to raise an audit score.

- Check `/`, `/ai/workflows`, `/ai/models`, `/ai/studio`, `/projects`,
  `/investors` and `/legal/terms` with a generic non-JavaScript HTTP client.
- Verify the XML sitemap and its robots declaration. The sitemap includes
  curated public content and available public catalog workflows; full
  editorial sample reports are indexable. Outline-only samples are navigable
  but noindex because they are not independent executed reports.
- Check every linked sample URL, in particular field-service and research
  catalog templates that are not in the local reference store. Never replace
  an unknown slug with an invented output or a soft 404.
- Private pages retain noindex, auth and authorization controls. A sign-in
  page need not have marketing-length copy. Mail account connection,
  payment-link creation, individual shared payment links, invoice creation
  and the merchant dashboard use generic route-level noindex metadata;
  none belongs in the sitemap. Noindex is an indexing instruction, not
  access control or an immediate removal guarantee. Keep the public
  `/pay` landing page separate. Never put payment codes, merchant-entered
  titles, customer details or credentials in document metadata.
  Public Swagger retains the
  interactive API reference, OpenAPI file and OAuth redirect.
- Cloudflare-managed content policy and email obfuscation are separate from
  application code. Do not remove training restrictions or email protection
  merely to satisfy a crawler's heuristic. Search indexing and model training
  are different permissions.
- Compare mobile Lighthouse/PageSpeed measurements after deployment. Bundle
  splitting, throttled animation on narrow screens and deduplicated font styles
  are code improvements, not a measured Core Web Vitals result.
- Search Console submission and third-party citation/index status are
  separately verified; neither is guaranteed by metadata or sitemap changes.
