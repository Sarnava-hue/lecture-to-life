import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import QuizStudio from "@/components/quizzes/QuizStudio";

describe("QuizStudio", () => {
  it("runs through practice mode and displays the final score", async () => {
    render(<QuizStudio initialLectureId="2" />);

    expect(screen.getByText("Question 1 of 2")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Waiting (Blocked)"));
    fireEvent.click(screen.getByRole("button", { name: /check answer/i }));

    expect(screen.getByText("Correct!")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /next question/i }));
    expect(screen.getByText("Question 2 of 2")).toBeInTheDocument();

    fireEvent.click(
      screen.getByText("It behaves like First-Come, First-Served (FCFS)")
    );
    fireEvent.click(screen.getByRole("button", { name: /check answer/i }));
    fireEvent.click(screen.getByRole("button", { name: /finish quiz/i }));

    await waitFor(() => {
      expect(screen.getByText("You scored 100%")).toBeInTheDocument();
    });
  });

  it("supports exam mode without revealing answers mid-quiz", async () => {
    render(<QuizStudio />);

    const examButtons = await screen.findAllByRole("button", {
      name: /exam mode/i,
    });
    fireEvent.click(examButtons[1]);

    expect(screen.getByText("Exam Mode")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /check answer/i })
    ).toBeNull();

    fireEvent.click(screen.getByText("Waiting (Blocked)"));
    fireEvent.click(screen.getByRole("button", { name: /save & next/i }));

    fireEvent.click(
      screen.getByText("It behaves like First-Come, First-Served (FCFS)")
    );
    fireEvent.click(screen.getByRole("button", { name: /submit exam/i }));

    await waitFor(() => {
      expect(screen.getByText("You scored 100%")).toBeInTheDocument();
    });
    expect(screen.getByText("Answer Breakdown")).toBeInTheDocument();
  });
});
