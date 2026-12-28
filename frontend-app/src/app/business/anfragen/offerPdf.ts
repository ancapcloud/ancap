import { PDFDocument, StandardFonts, rgb } from "pdf-lib";

type Offer = { company: string; client: string; email: string; title: string; number: string; net: number; tax: number };

export async function offerPdf(offer: Offer) {
  const pdf = await PDFDocument.create();
  pdf.setTitle("Angebot " + offer.number);
  const page = pdf.addPage([595, 842]);
  const regular = await pdf.embedFont(StandardFonts.Helvetica);
  const bold = await pdf.embedFont(StandardFonts.HelveticaBold);
  const ink = rgb(.07, .16, .22), teal = rgb(.01, .38, .34), muted = rgb(.31, .4, .45);
  function line(text: string, x: number, y: number, size = 11, strong = false, color = ink, right = false) {
    const font = strong ? bold : regular;
    page.drawText(text, { x: right ? x - font.widthOfTextAtSize(text, size) : x, y, size, font, color });
  }
  function wrap(text: string, y: number, size: number, strong = false) {
    const font = strong ? bold : regular;
    let current = "";
    for (const word of text.replace(/\s+/g, " ").split(" ")) {
      if (current && font.widthOfTextAtSize(current + " " + word, size) > 492) {
        line(current, 48, y, size, strong); current = ""; y -= size + 5;
      }
      if (current) current += " ";
      for (const char of word) {
        if (font.widthOfTextAtSize(current + char, size) > 492) {
          line(current, 48, y, size, strong); current = ""; y -= size + 5;
        }
        current += char;
      }
    }
    line(current, 48, y, size, strong);
    return y - size - 5;
  }
  const rule = (y: number) => page.drawLine({ start: {x: 48, y}, end: {x: 547, y}, thickness: .7, color: rgb(.8,.85,.85) });
  const money = (value: number) => (value / 100).toLocaleString("de-DE", {minimumFractionDigits: 2, maximumFractionDigits: 2}) + " €";
  const tax = Math.floor((offer.net * offer.tax + 5000) / 10000);
  page.drawRectangle({ x: 0, y: 833, width: 595, height: 9, color: teal });
  line("ANGEBOT  /  " + offer.number, 48, 786, 10, true, teal);
  line(new Date().toLocaleDateString("de-DE", {timeZone: "Europe/Berlin"}), 547, 786, 11, false, muted, true);
  line("Kostenvoranschlag", 48, 727, 33, true);
  let y = wrap(offer.company, 697, 14, true);
  rule(y - 8);
  line("FÜR", 48, y - 34, 10, true, teal);
  y = wrap(offer.client, y - 58, 13, true);
  y = wrap(offer.email, y, 10);
  line("LEISTUNG", 48, y - 34, 10, true, teal);
  y = wrap(offer.title, y - 60, 12);
  rule(y - 10);
  line("Nettobetrag", 48, y - 38);
  line(money(offer.net), 547, y - 38, 12, false, ink, true);
  line("Umsatzsteuer (" + (offer.tax / 100).toLocaleString("de-DE") + " %)", 48, y - 64);
  line(money(tax), 547, y - 64, 12, false, ink, true);
  page.drawRectangle({ x: 48, y: y - 139, width: 499, height: 54, color: rgb(.9,.96,.95) });
  line("Gesamtbetrag", 64, y - 118, 15, true, teal);
  line(money(offer.net + tax), 530, y - 118, 18, true, teal, true);
  rule(86);
  line("Unverbindliche Schätzung. Keine Rechnung oder Zahlungsaufforderung.", 48, 64, 10, false, muted);
  line("ANCAP Business", 48, 42, 9, true, teal);
  line("1 / 1", 547, 42, 9, false, muted, true);
  return pdf.save();
}
