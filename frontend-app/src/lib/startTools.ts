export const tools = {
  "free-ai-chat": ["AI chat", "Ask a question or explore a public example.", "Explain the difference between latency and throughput in two sentences."],
  "ai-translator": ["AI translator", "Translate a short text while preserving names and numbers.", "Translate into French, keeping dates and names unchanged: The Atlas demo is on 14 May."],
  "ai-email-generator": ["Business email writer", "Turn brief notes into a professional email.", "Write a short email proposing a 15-minute product demo next Tuesday. Ask the recipient to choose a time."],
  "ai-summary": ["Text summarizer", "Extract key decisions and next steps from public notes.", "Summarize the decision and next step: The team approved the pilot. Alex will share the test plan on Friday."]
} as const;

// Editorial examples, not model-generated outputs. Keep the guidance specific to
// each public tool and useful before a guest decides to send any text.
export const toolGuides = {
  "free-ai-chat": {
    heading: "How to ask a useful AI question",
    steps: [
      "State the outcome you want and who will use it. For example, ask for a two-sentence explanation for a new colleague, rather than a general description of a technical term.",
      "Include only the public context needed to answer. Specify a format, such as a short table or checklist, and ask the assistant to distinguish assumptions from known facts.",
      "Read the answer before acting. If the topic depends on current information, verify dates and facts against the original source. Ask a narrower follow-up when an answer is unclear.",
    ],
    exampleLabel: "Example of the requested format",
    exampleAnswer: "Latency describes how long one request takes; throughput describes how many requests a system can handle in a given time.",
    review: "This guest chat is for trying prompts, not for automatic actions or guaranteed research. Avoid personal records, confidential business information, passwords and API keys. For repeatable work with an execution receipt, browse the workflow catalog.",
  },
  "ai-translator": {
    heading: "How to translate a short text accurately",
    steps: [
      "Name the target language and intended reader. For example, specify formal French for a business announcement or informal German for a public community post.",
      "Tell the assistant which details must remain unchanged: names, dates, prices, URLs, product identifiers and quantities. If a specialist term has no equivalent, ask it to retain the original term.",
      "Compare the translation with the source sentence by sentence. Check negations, units, deadlines and any commitments before publishing or sharing it.",
    ],
    exampleLabel: "Illustrative French translation",
    exampleAnswer: "La démonstration Atlas aura lieu le 14 mai.",
    review: "Use only public or synthetic text. The tool produces a draft, not a certified translation. For contracts, medical documents or official applications, have a qualified person check the translation. A fluent sentence can still distort its source.",
  },
  "ai-email-generator": {
    heading: "How to draft a business email",
    steps: [
      "Describe the recipient by role, the purpose of the email and the action you want them to take. Include only public facts that can safely be placed in the message.",
      "Set the tone and length. Ask for a subject, a short opening, the specific proposal and one clear next step. Tell the assistant not to invent customer names, commitments, dates or prices.",
      "Check the recipient, links, claims and proposed timing yourself. Edit placeholders and confirm that the draft reflects what you can actually offer before sending.",
    ],
    exampleLabel: "Illustrative email draft",
    exampleAnswer: "Subject: Short product demo next Tuesday. Hi, would you be available for a 15-minute product demo next Tuesday? Please let me know a time that works for you. Best regards, [Your name]",
    review: "The writer prepares text; it does not automatically send email or make appointments. Leave confidential correspondence out of guest prompts. For a recurring drafting process, explore the workflow builder.",
  },
  "ai-summary": {
    heading: "How to turn notes into decisions and next steps",
    steps: [
      "Paste a short piece of public text and describe what you need from it: a brief overview, a decision list or a checklist of follow-up actions.",
      "Ask for decisions, owners and deadlines separately. Tell the assistant to mark an owner or date as unspecified when the notes do not contain that information.",
      "Check the summary line by line against the original. Make sure a proposal has not become an approval, an estimate has not become a commitment and an unresolved question is still listed.",
    ],
    exampleLabel: "Illustrative decision and action",
    exampleAnswer: "Decision: The team approved the pilot. Next step: Alex will share the test plan on Friday.",
    review: "A summary is a draft and may omit qualifications or introduce mistakes. Preserve the source and verify the result before relying on it. Do not paste private meeting notes or customer records into a public guest chat.",
  },
} satisfies Record<keyof typeof tools, {
  heading: string; steps: readonly string[]; exampleLabel: string; exampleAnswer: string; review: string;
}>;

export function chatBody(text:string,lang:string){
  const content=text.trim();
  if(!content || content.length>2000 || content.includes("\0"))return null;
  return {model:"ancap-auto",lang,stream:false,messages:[{role:"user",content}]};
}
