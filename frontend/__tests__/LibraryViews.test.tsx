import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import LibraryViews, { folderPath, useLibraryQuery } from "@/components/lectures/LibraryViews";
import { clearAccessToken, setAuthTokens, workspaceKey } from "@/lib/api-client";

function Search() {
  const [query, change] = useLibraryQuery();
  return <>
    <input value={query} onChange={event => change(event.target.value)} />
    <LibraryViews organize={false} query={query} />
  </>;
}

it("keeps the active search out of tab storage until saved and clears it on sign-out", () => {
  setAuthTokens("fictional");
  const key = workspaceKey("library-search");
  const app = render(<Search />);
  fireEvent.change(screen.getByRole("textbox"), {target:{value:"Infiltration"}});
  expect(sessionStorage.getItem(key)).toBeNull();
  fireEvent.click(screen.getByRole("button", {name:"Save search in tab"}));
  expect(sessionStorage.getItem(key)).toBe("Infiltration");
  app.unmount();
  clearAccessToken();
  expect(sessionStorage.getItem(key)).toBeNull();
  setAuthTokens("another");
  render(<Search />);
  expect(screen.getByRole("textbox")).toHaveValue("");
  clearAccessToken();
});

it("shows folder ancestry and stops at a cycle in old data", () => {
  const rows = [{id:"1", name:"Science", lectureCount:0}, {id:"2", name:"Lab", parentId:"1", lectureCount:0}];
  expect(folderPath(rows, "2")).toBe("Science / Lab");
  rows[0].parentId = "2";
  expect(folderPath(rows, "2")).toBe("Science / Lab");
});
