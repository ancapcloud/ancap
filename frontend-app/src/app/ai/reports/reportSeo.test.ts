import { expect, it } from "vitest";
import sitemap from "../../sitemap";
import { isReportRecovery, reportPageMetadata } from "./reportSeo";

it("publishes only the query-free business report landing page", () => {
  const meta = reportPageMetadata({});
  expect(meta.title).toEqual({absolute:"AI checkout reviews and sales lead assessments | ANCAP"});
  expect(meta.alternates).toEqual({canonical:"/ai/reports"});
  expect(meta.robots).toBeUndefined();
  expect(reportPageMetadata({utm_source:"example"}).alternates).toEqual(meta.alternates);
  const paths = sitemap().map(entry=>new URL(entry.url).pathname+new URL(entry.url).search);
  expect(paths.filter(path=>path.startsWith("/ai/reports"))).toEqual(["/ai/reports"]);
});

it("marks every recovery parameter as private without reflecting it in metadata", () => {
  for (const run of ["", "b21354ec-667f-418c-92b8-d2b627cbc446", ["bad","other"]]) {
    const query = {run};
    expect(isReportRecovery(query)).toBe(true);
    const meta = reportPageMetadata(query);
    expect(meta.robots).toEqual({index:false,follow:true});
    expect(meta.alternates).toBeUndefined();
    expect(JSON.stringify(meta)).not.toContain("b21354ec");
  }
});
