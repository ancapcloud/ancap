import {describe,it,expect} from "vitest";
import {publicSitePaths,sitePages,pageMetadata,publicPageMetadata,validWorkflowSlug,conciseDescription} from "./siteSeo";
import sitemap from "../app/sitemap";
describe("public SEO metadata",()=>{
  it("uses distinct descriptive titles and descriptions with self-canonical",()=>{
    const titles=new Set<string>(),descriptions=new Set<string>();
    for(const path of Object.keys(sitePages) as (keyof typeof sitePages)[]){
      const meta=publicPageMetadata(path);
      expect(meta.alternates?.canonical).toBe(path);
      expect(meta.openGraph?.url).toBe(path);
      expect(meta.description?.length).toBeGreaterThan(50);
      expect(meta.description?.length).toBeLessThanOrEqual(160);
      const title=JSON.stringify(meta.title);
      expect(titles.has(title)).toBe(false);titles.add(title);
      expect(descriptions.has(meta.description!)).toBe(false);descriptions.add(meta.description!);
    }
    expect(new Set(publicSitePaths).size).toBe(publicSitePaths.length);
    const urls=sitemap().map(row=>new URL(row.url).pathname);
    expect(urls).toContain("/ai/run/starlink-standard");
    expect(urls).toContain("/sample-reports/token-risk-report");
    expect(urls).not.toContain("/sample-reports/starlink-standard");
    expect(new Set(urls).size).toBe(urls.length);
  });
  it("keeps authenticated routes excluded and avoids contradictory canonical",()=>{
    const meta=pageMetadata("/dashboard","Private dashboard","Account overview",false);
    expect(meta.robots).toEqual({index:false,follow:true});
    expect(meta.alternates).toBeUndefined();
    for(const path of ["/login","/register","/ai/runs","/business/anfragen","/dashboard","/dashboard/seller","/wallet/acp","/developers/connect"])
      expect(publicSitePaths).not.toContain(path);
  });
  it("rejects malformed, traversal, query and non-slug strings",()=>{
    for(const value of ["","../admin","a/b","a?b","a#b","a%2fb","x\n","x".repeat(129),"x--y"])expect(validWorkflowSlug(value)).toBe(false);
    expect(validWorkflowSlug("starlink-install-intake")).toBe(true);
    expect(conciseDescription("Sample ".repeat(50)).length).toBeLessThanOrEqual(155);
  });
});
