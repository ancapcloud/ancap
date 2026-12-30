import type { OrderDetail } from "./orderDetail";

// TextEncoder replaces lone surrogates, which would silently change the answer.
export function exactAnswerBytes(answer: string): Uint8Array<ArrayBuffer> | null {
  for (const char of answer) {
    const cp = char.codePointAt(0)!;
    if (cp >= 0xd800 && cp <= 0xdfff) return null;
  }
  return new TextEncoder().encode(answer);
}

export async function verifyAnswerBytes(answer: string, expected: string): Promise<Uint8Array<ArrayBuffer> | null> {
  const bytes = exactAnswerBytes(answer);
  if (!bytes || !/^[0-9a-f]{64}$/.test(expected)) return null;
  try {
    const actual = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
      byte => byte.toString(16).padStart(2, "0")).join("");
    return actual === expected ? bytes : null;
  } catch {
    return null;
  }
}

export function answerFilename(digest: string) {
  return `ancap-answer-${digest}.txt`;
}

export function evidenceManifest(order: OrderDetail) {
  return {
    format: "ancap.ai-order-answer.v1",
    answer: { filename: answerFilename(order.answer_sha256!), encoding: "UTF-8", sha256: order.answer_sha256 },
    receipt_reference: order.receipt,
    recorded_steps: order.steps.map(step => ({
      position: step.position, recorded_model: step.recorded_model,
    })),
    hash_scope: "stored answer at read time",
    independent_attestation: false,
  };
}
