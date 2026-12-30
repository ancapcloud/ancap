import { createHash, webcrypto } from "node:crypto";
import { afterEach, describe, expect, it, vi } from "vitest";
import { answerFilename, evidenceManifest, exactAnswerBytes, verifyAnswerBytes } from "./answerEvidence";
import type { OrderDetail } from "./orderDetail";

afterEach(() => vi.unstubAllGlobals());
describe("exact answer downloads", () => {
  const answer=" \r\nПривет 👋 中文\n ";
  const hash=createHash("sha256").update(answer,"utf8").digest("hex");
  it("verifies exactly the UTF-8 bytes, not trimmed text or a JSON representation", async () => {
    vi.stubGlobal("crypto",webcrypto);
    expect(Buffer.from((await verifyAnswerBytes(answer,hash))!)).toEqual(Buffer.from(answer,"utf8"));
    for(const edited of [answer.trim(),answer+"\n",answer.replace("👋","🙂")]) {
      expect(await verifyAnswerBytes(edited,hash)).toBeNull();
    }
  });
  it("never substitutes malformed Unicode or invents a missing digest", async () => {
    vi.stubGlobal("crypto",webcrypto);
    expect(exactAnswerBytes("\ud800")).toBeNull();
    expect(exactAnswerBytes("\udc00")).toBeNull();
    expect(await verifyAnswerBytes("\ud800",createHash("sha256").update("\ufffd").digest("hex"))).toBeNull();
    expect(await verifyAnswerBytes(answer,"")).toBeNull();
    vi.stubGlobal("crypto",undefined);
    expect(await verifyAnswerBytes(answer,hash)).toBeNull();
  });
  it("exports a separate bounded record, not order amount, quote, answer or planned offers", () => {
    const row={answer,answer_sha256:hash,receipt:"receipt",quote_id:"private-quote",
      charge_acp:"1.00",model:"planned",steps:[{position:1,recorded_model:null,planned_model:"planned",planned_offer_id:"private-offer",recorded_offer_id:null}]} as OrderDetail;
    expect(evidenceManifest(row)).toEqual({format:"ancap.ai-order-answer.v1",
      answer:{filename:answerFilename(hash),encoding:"UTF-8",sha256:hash},
      receipt_reference:"receipt",recorded_steps:[{position:1,recorded_model:null}],
      hash_scope:"stored answer at read time",independent_attestation:false});
  });
});
