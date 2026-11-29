import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import DashboardPage from "@/app/(workspace)/dashboard/page";

describe("DashboardPage", () => {
  it("renders personalized welcome and live dashboard sections", async () => {
    render(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText(/Welcome back, Anushka\./i)).toBeInTheDocument();
    });

    expect(screen.getByText("Uploaded Lectures")).toBeInTheDocument();
    expect(screen.getByText("Flashcards Due")).toBeInTheDocument();
    expect(screen.getByText("Daily Study Goals")).toBeInTheDocument();
    expect(screen.getByText("Continue Learning")).toBeInTheDocument();
    expect(screen.getByText("Recommended Activities")).toBeInTheDocument();
    expect(screen.getByText("Upcoming Revision Tasks")).toBeInTheDocument();
    expect(screen.getByText("Recently Studied Topics")).toBeInTheDocument();
  });
});
