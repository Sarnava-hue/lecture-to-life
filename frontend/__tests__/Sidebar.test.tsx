import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Sidebar from "@/components/layout/Sidebar";

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
}));

describe("Sidebar", () => {
  it("offers a single library entry alongside the study tools", () => {
    render(<Sidebar />);

    const expectedRoutes = [
      ["Dashboard", "/dashboard"],
      ["Library", "/lectures"],
      ["AI Notes", "/notes"],
      ["Flashcards", "/flashcards"],
      ["Quizzes", "/quizzes"],
      ["AI Tutor", "/tutor"],
      ["Mind Maps", "/mind-maps"],
      ["Study Planner", "/planner"],
      ["Progress & Analytics", "/progress"],
      ["Settings", "/settings"],
    ];

    for (const [label, href] of expectedRoutes) {
      const link = screen.getByRole("link", { name: label });
      expect(link).toHaveAttribute("href", href);
    }

    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute(
      "aria-current",
      "page"
    );
  });
});
