import type { Flashcard } from "@/types/study";

function cell(value: string) {
  const safe = /^[\s\u0000-\u001f]*[=+@-]/.test(value) ? "'" + value : value;
  return '"' + safe.replaceAll('"', '""') + '"';
}

export function deckCsv(cards: Flashcard[]) {
  return "\uFEFFFront,Back,Lecture,Source\r\n" + cards.map(c =>
    [c.front, c.back, c.lectureTitle, c.sourceRef || ""].map(cell).join(",")
  ).join("\r\n");
}

function escapeText(value: string) {
  return value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

export function offlineDeck(cards: Flashcard[]) {
  return `<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Lecture to Life · Offline cards</title>
<style>body{max-width:44rem;margin:auto;padding:2rem;font:1rem/1.6 system-ui;color:#17213b}
details{border:1px solid #aab7ce;border-radius:1em;padding:1em;margin:1em 0;break-inside:avoid;white-space:pre-wrap;overflow-wrap:anywhere}
summary{cursor:pointer;font-weight:600}small{color:#3c5186} @media print{details::details-content{display:block;content-visibility:visible}}</style>
<h1>Offline review</h1><p>Recall an answer, then open the card to check it. This private copy stays on your device and does not record ratings.</p>
${cards.map((card,index) => `<details><summary>${index+1}. ${escapeText(card.front)}</summary><p>${escapeText(card.back)}</p><small>${escapeText([card.lectureTitle,card.sourceRef].filter(Boolean).join(" · "))}</small></details>`).join("\n")}</html>`;
}

export function downloadDeck(cards: Flashcard[], format: "csv" | "html") {
  const csv = format === "csv";
  const blob = new Blob([csv ? deckCsv(cards) : offlineDeck(cards)], {type: csv ? "text/csv;charset=utf-8" : "text/html;charset=utf-8"});
  const anchor = document.createElement("a");
  anchor.download = "flashcards." + format;
  anchor.href = URL.createObjectURL(blob);
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(anchor.href), 1000);
}
