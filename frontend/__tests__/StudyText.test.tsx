import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import StudyText from "@/components/lectures/StudyText";
import { deckCsv, offlineDeck } from "@/lib/deck-export";
import type { Flashcard } from "@/types/study";

describe("Coursework notation and portable decks", () => {
  it("renders accessible math and tables without loading embedded files", () => {
    const {container} = render(<StudyText text={"Area $4\\pi r^2$\n\n|x|y|\n|---|---|\n|1|2|\n\n![example](https://example.com/image)\n\n<script>test()</script>"} />);
    expect(container.querySelector("math")).toBeTruthy();
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(container.querySelector("img,script")).toBeNull();
  });

  it("preserves the answer and escapes markup and spreadsheet formulas", () => {
    const cards = [{ front: "=1+1", back: '<script>"π"</script>', lectureTitle: "বিজ্ঞান", sourceRef: "Page 1" }] as Flashcard[];
    expect(deckCsv(cards)).toContain("'=1+1");
    expect(deckCsv(cards)).toContain('""π""');
    expect(offlineDeck(cards)).toContain("বিজ্ঞান");
    expect(offlineDeck(cards)).not.toContain("<script>");
  });
});
