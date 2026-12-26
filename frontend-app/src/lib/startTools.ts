export const tools = {
  "free-ai-chat": ["AI chat", "Ask a question or explore a public example.", "Explain the difference between latency and throughput in two sentences."],
  "ai-translator": ["AI translator", "Translate a short text while preserving names and numbers.", "Translate into French, keeping dates and names unchanged: The Atlas demo is on 14 May."],
  "ai-email-generator": ["Business email writer", "Turn brief notes into a professional email.", "Write a short email proposing a 15-minute product demo next Tuesday. Ask the recipient to choose a time."],
  "ai-summary": ["Text summarizer", "Extract key decisions and next steps from public notes.", "Summarize the decision and next step: The team approved the pilot. Alex will share the test plan on Friday."]
} as const;

export function chatBody(text:string,lang:string){
  const content=text.trim();
  if(!content || content.length>2000 || content.includes("\0"))return null;
  return {model:"ancap-auto",lang,stream:false,messages:[{role:"user",content}]};
}
