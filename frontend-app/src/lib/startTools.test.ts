import {it,expect} from "vitest";
import {chatBody,tools} from "./startTools";

it("keeps all starters within chat limits",()=>{
  for(const [, ,example] of Object.values(tools)){
    expect(chatBody(example,"en")?.messages[0].content).toBe(example);
  }
});
it("rejects empty or oversized prompts",()=>{
  expect(chatBody("  ","ru")).toBeNull();
  expect(chatBody("a".repeat(2001),"en")).toBeNull();
  expect(chatBody(" x ","de")?.messages[0].content).toBe("x");
});
