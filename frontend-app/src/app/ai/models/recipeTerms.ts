export type RecipeOfferTerm={id:string;model:string;price_eur:string};

function amount(value:unknown){
  return typeof value==="string" && value.trim()!=="" && Number.isFinite(Number(value)) && Number(value)>=0;
}

// A preview without complete ordered terms is not consent for a paid order.
export function validRecipeTerms(steps:{offer_id:string}[],terms:unknown):terms is RecipeOfferTerm[]{
  return steps.length>0&&Array.isArray(terms)&&terms.length===steps.length&&terms.every((term,i)=>
    term&&term.id===steps[i].offer_id&&typeof term.model==="string"&&term.model.trim()!==""&&amount(term.price_eur));
}

export function matchesRecipeQuote(terms:RecipeOfferTerm[],quote:unknown){
  return Array.isArray(quote)&&quote.length===terms.length&&terms.every((term,i)=>{
    const actual=quote[i];
    return actual&&actual.id===term.id&&actual.model===term.model&&amount(actual.price_eur)&&Number(actual.price_eur)===Number(term.price_eur);
  });
}

export function validRecipeTotal(total:unknown):total is string{
  return amount(total)&&Number(total)>0;
}
