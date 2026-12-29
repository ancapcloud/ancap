import { describe, it, expect } from "vitest";
import {
  parseWorkflowCsv,
  parseWorkflowPlanBytes,
  parseWorkflowCsvBytes,
  quoteWorkflowPlan,
  validateWorkflowPlan,
  portableDraftPlan,
  starterTemplatePlan,
} from "../workflowOps";

describe("workflow operations inputs", () => {
  it("rejects malformed plans before changing the active editor", () => {
    const definition = {
      name: "Plan",
      project_id: "project",
      inputs: { custom: "keep" },
      steps: [{ slug: "token-listing-pack", inputs: {} }],
      coin_ids: [],
      test_cases: [],
    };
    expect(() =>
      validateWorkflowPlan({ format: "ancap-workflow-plan/v1", definition }),
    ).not.toThrow();
    for (const bad of [
      null,
      { ...definition, name: {} },
      { ...definition, steps: [] },
      { ...definition, test_cases: [{ name: "test", required_text: [42] }] },
    ])
      expect(() =>
        validateWorkflowPlan({
          format: "ancap-workflow-plan/v1",
          definition: bad,
        }),
      ).toThrow();
  });
  it("imports faithful legacy and current plans, preserving arbitrary representable input values", () => {
    const definition = {name:"Münster",project_id:"",inputs:{language:"fr",task_description:"",custom:{nested:[null,false,1.25,"文字"]}},
      steps:[{slug:"token-listing-pack",inputs:{numbers:[1,2],extra:{value:"x"}}}],
      coin_ids:["bitcoin","ethereum"],test_cases:[{name:"Check",required_text:[" exact, phrase "]}]};
    const plan = {format:"ancap-workflow-plan/v1",definition};
    const decode = (raw:string) => parseWorkflowPlanBytes(new TextEncoder().encode(raw), ["token-listing-pack"]);
    expect(decode(JSON.stringify(plan))).toEqual(plan);
    expect(decode(JSON.stringify({...plan,definition:{...definition,inputs:{custom:"legacy"}}})).definition.inputs).toEqual({custom:"legacy"});
    for (const invalid of [
      {...definition,inputs:{task_description:{text:"lost"}}},
      {...definition,inputs:{task_description:"x".repeat(12001)}},
      {...definition,inputs:{language:42}},
      {...definition,inputs:{language:" "}},
      {...definition,coin_ids:["bitcoin, ethereum"]},
      {...definition,coin_ids:[" bitcoin"]},
      {...definition,coin_ids:[""]},
      {...definition,steps:[{slug:"unavailable",inputs:{}}]},
      {...definition,steps:[{slug:"",inputs:{}}]},
      {...definition,test_cases:[{name:"",required_text:["pass"]}]},
      {...definition,test_cases:[{name:"Check",required_text:[]}]},
      {...definition,test_cases:[{name:"Check",required_text:[" "]}]},
      {...definition,inputs:{deep:JSON.parse("[".repeat(65)+"0"+"]".repeat(65))}},
    ]) expect(() => decode(JSON.stringify({...plan,definition:invalid}))).toThrow();
    const raw = JSON.stringify(plan);
    expect(() => decode(raw.replace('"nested":','"nested":0,"nested":'))).toThrow("duplicate JSON keys");
    expect(() => decode(raw.replace('"nested":','"nested":0,"\\u006eested":'))).toThrow("duplicate JSON keys");
    expect(() => decode(raw.replace("1.25","1e999"))).toThrow("unsupported numeric");
    expect(() => decode(raw.replace("1.25","9007199254740993"))).toThrow("unsupported numeric");
    expect(() => decode(raw.slice(0,-1))).toThrow("valid JSON");
    expect(() => parseWorkflowPlanBytes(new Uint8Array([0xff]),["token-listing-pack"])).toThrow("valid UTF-8");
    expect(() => parseWorkflowPlanBytes(new Uint8Array(200001),["token-listing-pack"])).toThrow("exceeds limit");
  });
  it("exports the unsaved editor in the same import format without bindings or run data", () => {
    const draft = {
      name: "Draft",
      project_id: "private-project",
      steps: [{slug:"token-listing-pack", inputs:{audience:"Founders"}, model_offer_id:"model-binding"}],
      inputs: {task_description:"Unsaved task", language:"de", custom:"Keep this"},
      coin_ids: ["bitcoin"], require_review: false,
      connection_ids: ["delivery-binding"], provider_connection_id:"provider-binding",
      test_cases: [{name:"Test",required_text:["first, exact phrase"]}],
      monthly_budget_acp:"500", context:"not exported", credential:"not exported", run:{id:"not exported"},
    };
    const plan=portableDraftPlan(draft);
    expect(plan.definition).toEqual({
      name:"Draft",project_id:"",steps:[{slug:"token-listing-pack",inputs:{audience:"Founders"}}],
      inputs:draft.inputs,coin_ids:["bitcoin"],require_review:false,
      connection_ids:[],provider_connection_id:null,test_cases:draft.test_cases,
    });
    expect(() => validateWorkflowPlan(JSON.parse(JSON.stringify(plan)))).not.toThrow();
    expect(JSON.stringify(plan)).not.toMatch(/private-project|model-binding|delivery-binding|provider-binding|not exported|monthly_budget_acp/);
    expect(draft.steps[0].model_offer_id).toBe("model-binding");
  });
  it("rejects a draft that cannot be reimported, including UTF-8 byte limit", () => {
    const draft = {name:"Draft",steps:[{slug:"token-listing-pack",inputs:{}}],
      inputs:{},coin_ids:[],require_review:true,test_cases:[]};
    expect(() => portableDraftPlan({...draft,name:" "})).toThrow();
    expect(() => portableDraftPlan({...draft,steps:[]})).toThrow();
    expect(() => portableDraftPlan({...draft,inputs:{text:"界".repeat(70000)}})).toThrow("Plan exceeds limit");
  });
  it("parses quoted commas, newline cells, BOM and escaped quotes", () => {
    expect(
      parseWorkflowCsv(
        '\uFEFFproject_name,description\r\nTeam,"line 1\nline 2, ""quoted"""\r\n',
      ),
    ).toEqual([
      { project_name: "Team", description: 'line 1\nline 2, "quoted"' },
    ]);
  });
  it("rejects invalid headers, row sizes, malformed quoting and excess rows", () => {
    for (const data of [
      "name,name\na,b",
      "__proto__\nbad",
      "name,description\none",
      'name\n"unclosed',
      "name\n" + Array(21).fill("x").join("\n"),
    ])
      expect(() => parseWorkflowCsv(data)).toThrow();
  });
  it("keeps literal cell content and row order including quoted, empty and multiline cells", () => {
    expect(parseWorkflowCsv('name,description,tag\r\n"First, Inc.","line 1\r\nline 2",""\r\nSecond,,"  note  "\r\n'))
      .toEqual([{name:"First, Inc.",description:"line 1\r\nline 2",tag:""},{name:"Second",description:"",tag:"  note  "}]);
    expect(parseWorkflowCsv('name\n""""')).toEqual([{name:'"'}]);
  });
  it.each([
    'name\n"a"b', 'name\n"a" "b"', 'name\n"a""', 'name\n"abc" ', 'name\nabc"def',
    'name\nA\n\nB', 'name\n""', 'name,tag\n,', 'name,tag\nA,B\n,', 'name\n   ',
    'name\nA\n\n', 'name\nA\0B',
  ])("rejects ambiguous quotes and empty records instead of changing the batch", csv => {
    expect(() => parseWorkflowCsv(csv)).toThrow();
  });
  it("rejects malformed or oversized UTF-8 before parsing", () => {
    expect(() => parseWorkflowCsvBytes(new Uint8Array([0x6e,0x61,0x6d,0x65,0x0a,0xff]))).toThrow("valid UTF-8");
    expect(() => parseWorkflowCsvBytes(new Uint8Array(64001))).toThrow("64 KB");
    expect(parseWorkflowCsvBytes(new TextEncoder().encode("\uFEFFname\nMünster"))).toEqual([{name:"Münster"}]);
  });
  it("calculates exact multi-step batch prices without assumed exchange rates", () => {
    expect(quoteWorkflowPlan(["588307.86", "1117784.92"], 3)).toBe(
      "5118278.34",
    );
    expect(quoteWorkflowPlan(["0.1", "0.2"], 2)).toBe("0.6");
    expect(quoteWorkflowPlan(["-1"])).toBeNull();
    expect(quoteWorkflowPlan(["1"], 21)).toBeNull();
  });
});


describe("portable public starter templates", () => {
  const starter = {
    id: "listing-pack", title: "Listing pack draft", summary: "Reusable listing answers.",
    steps: [{slug:"token-listing-pack",inputs:{audience:"listing editors"}}],
    test_cases: [{name:"Listing sections",required_text:["Token bio","Listing answers, exact"]}],
    require_review:true,sellable:false,executes:false,connection_ids:[],provider_connection_id:null,
  };
  it("uses the same portable schema and retains public per-step inputs and grouped tests", () => {
    const plan = starterTemplatePlan({...starter, project_id:"ignored-project", monthly_budget_acp:"99"}, ["token-listing-pack"], "de");
    expect(plan.definition).toEqual({name:starter.title,project_id:"",steps:starter.steps,
      inputs:{task_description:starter.summary,language:"de"},coin_ids:[],require_review:true,
      connection_ids:[],provider_connection_id:null,test_cases:starter.test_cases});
    expect(() => validateWorkflowPlan(JSON.parse(JSON.stringify(plan)))).not.toThrow();
    expect(JSON.stringify(plan)).not.toMatch(/ignored-project|monthly_budget_acp/);
  });
  it("rejects unavailable slugs and non-read-only or bound templates", () => {
    expect(() => starterTemplatePlan(starter, [], "en")).toThrow();
    for (const invalid of [{...starter,sellable:true},{...starter,executes:true},{...starter,require_review:false},
      {...starter,connection_ids:["delivery"]},{...starter,provider_connection_id:"provider"},
      {...starter,steps:[{...starter.steps[0],model_offer_id:"model"}]}])
      expect(() => starterTemplatePlan(invalid, ["token-listing-pack"], "en")).toThrow();
  });
  it("rejects malformed or oversized starters before applying the editor", () => {
    for (const invalid of [{...starter,title:" "},{...starter,steps:[]},{...starter,summary:"x".repeat(12001)},
      {...starter,test_cases:[{name:"test",required_text:[1]}]},
      {...starter,steps:[{slug:"token-listing-pack",inputs:{text:"界".repeat(70000)}}]}])
      expect(() => starterTemplatePlan(invalid, ["token-listing-pack"], "en")).toThrow();
  });
});
