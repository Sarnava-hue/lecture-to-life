import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import * as study from "@/lib/services/study-service";
import { describe, expect, it, vi } from "vitest";
import LectureUploader from "@/components/lectures/LectureUploader";

describe("LectureUploader", () => {
  it("rejects unsupported file extensions", () => {
    const { container } = render(<LectureUploader />);
    const input = container.querySelector('input[type="file"]');
    expect(input).not.toBeNull();

    const invalidFile = new File(["binary"], "malware.exe", {
      type: "application/x-msdownload",
    });

    fireEvent.change(input!, { target: { files: [invalidFile] } });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Please upload a PDF, DOCX, TXT, PPTX, PPT, PNG, JPG, JPEG, MP3, WAV, M4A, MP4, MOV, or WEBM file."
    );
  });

  it("accepts valid .docx files even when browser MIME type is empty", () => {
    const { container } = render(<LectureUploader />);
    const input = container.querySelector('input[type="file"]');
    expect(input).not.toBeNull();

    const docxWithEmptyMime = new File(["notes"], "lecture_week_1.docx", {
      type: "",
    });

    fireEvent.change(input!, { target: { files: [docxWithEmptyMime] } });

    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByText("lecture_week_1.docx")).toBeInTheDocument();
    expect(screen.getByLabelText("Lecture Title")).toHaveValue(
      "lecture week 1"
    );
    expect(
      screen.getByRole("button", { name: /start processing/i })
    ).toBeInTheDocument();
  });

  it("starts a fourth upload while all three accepted lectures are still processing", async () => {
    const upload = vi.spyOn(study, "uploadLecture").mockImplementation(async file =>
      ({lecture_id:file.name, status:"pending", message:"Queued"}));
    const watch = vi.spyOn(study, "pollLectureStatus").mockImplementation(() => new Promise(()=>{}));
    try {
      const {container} = render(<LectureUploader />);
      const files = Array.from({length:4}, (_,i)=>new File(["water" + i], "course-" + i + ".txt", {type:"text/plain"}));
      fireEvent.change(container.querySelector('input[type="file"]')!, {target:{files}});
      fireEvent.click(screen.getByRole("button", {name:/start processing/i}));
      await waitFor(() => expect(watch).toHaveBeenCalledTimes(4));
      expect(upload).toHaveBeenCalledTimes(4);
      expect(screen.queryByText(/Processed & ready/)).not.toBeInTheDocument();
    } finally { upload.mockRestore(); watch.mockRestore(); }
  });

  it("attaches captions to the intended recording in a batch", async () => {
    const upload = vi.spyOn(study, "uploadLecture").mockImplementation(async file =>
      ({lecture_id:file.name, status:"pending", message:"Queued"}));
    const watch = vi.spyOn(study, "pollLectureStatus").mockImplementation(() => new Promise(()=>{}));
    try {
      const {container} = render(<LectureUploader />);
      const files = ["lake.wav", "river.mp4"].map(name => new File(["media"], name));
      const captions = new File(["Water flows downhill."], "river.txt");
      fireEvent.change(container.querySelector('input[type="file"]')!, {target:{files}});
      fireEvent.change(screen.getByLabelText("Attach transcript to river.mp4"), {target:{files:[captions]}});
      fireEvent.click(screen.getByRole("button", {name:/start processing/i}));
      await waitFor(() => expect(upload).toHaveBeenCalledTimes(2));
      expect(upload.mock.calls[0][1].captions).toBeUndefined();
      expect(upload.mock.calls[1][1].captions).toBe(captions);
    } finally { upload.mockRestore(); watch.mockRestore(); }
  });

  it("queues multiple multimodal files together", () => {
    const { container } = render(<LectureUploader />);
    const input = container.querySelector('input[type="file"]');
    expect(input).not.toBeNull();

    const slides = new File(["slides"], "week_1_slides.pptx", { type: "" });
    const board = new File(["img"], "board_notes.png", { type: "image/png" });

    fireEvent.change(input!, { target: { files: [slides, board] } });

    expect(screen.getByText("week_1_slides.pptx")).toBeInTheDocument();
    expect(screen.getByText("board_notes.png")).toBeInTheDocument();
    const titleInputs = screen.getAllByLabelText("Lecture Title");
    expect(titleInputs).toHaveLength(2);
    expect(titleInputs[0]).toHaveValue("week 1 slides");
    expect(titleInputs[1]).toHaveValue("board notes");
  });
});
