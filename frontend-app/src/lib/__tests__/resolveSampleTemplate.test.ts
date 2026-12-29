import { expect, it, vi } from "vitest";
import { serverApiFetch } from "../serverApi";
import { resolveSampleTemplate } from "../resolveSampleTemplate";
vi.mock("../serverApi", () => ({ getServerApiBase: () => "/api/v1", serverApiFetch: vi.fn() }));

it("resolves field services missing from the static sample catalog", async () => {
  const template = { slug: "starlink-standard", output_items: ["Site survey"] };
  vi.mocked(serverApiFetch).mockResolvedValueOnce(Response.json(template));
  expect(await resolveSampleTemplate(template.slug)).toEqual(template);
  expect(serverApiFetch).toHaveBeenCalledWith("/api/v1/workflow-store/templates/starlink-standard", expect.anything());
});

it("keeps missing samples distinct from a catalog outage", async () => {
  vi.mocked(serverApiFetch).mockResolvedValueOnce(new Response(null, {status:404}))
    .mockResolvedValueOnce(new Response(null, {status:503}));
  expect(await resolveSampleTemplate("../internal")).toBeNull();
  expect(await resolveSampleTemplate("missing-report")).toBeNull();
  await expect(resolveSampleTemplate("another-report")).rejects.toThrow("unavailable");
});
