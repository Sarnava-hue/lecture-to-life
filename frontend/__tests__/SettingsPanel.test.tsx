import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SettingsPanel from "@/components/settings/SettingsPanel";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
  }),
}));

describe("SettingsPanel", () => {
  it("persists profile and study preferences and renders security tab", async () => {
    render(<SettingsPanel />);

    const nameInput = screen.getByLabelText("Full Name");
    fireEvent.change(nameInput, { target: { value: "Anushka Updated" } });

    fireEvent.click(
      screen.getByRole("button", { name: /save profile & goals/i })
    );

    await waitFor(() => {
      expect(screen.getByText("Saved to your account")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("tab", { name: /security & sessions/i }));
    expect(screen.getByText("Change Password")).toBeInTheDocument();
    expect(screen.getByText("Active Sessions")).toBeInTheDocument();
  });
});
