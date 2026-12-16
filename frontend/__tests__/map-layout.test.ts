import { expect, it } from "vitest";
import { loadPositions, mapSvg, positionedNodes, savePositions } from "@/lib/map-layout";
import { clearAccessToken, setAuthTokens } from "@/lib/api-client";
import type { Lecture } from "@/types/study";

it("isolates map layouts by revision and keeps imported labels inert in exported SVG", () => {
  const lecture = {id:"171",title:"Water & clouds",sourceRevision:2,
    conceptNodes:[{id:"a",label:"<script>π</script>",x:3,y:4},{id:"b",label:"Runoff",x:13,y:200}],
    conceptEdges:[{source:"a",target:"b",label:"<img>"}],
    segments:[{id:"2",text:"Runoff flows downhill."}],
  } as Lecture;
  setAuthTokens("ephemeral", "map-test");
  const pos = {a:{x:120,y:70}};
  savePositions(lecture,pos);
  expect(loadPositions(lecture)).toEqual(pos);
  expect(loadPositions({...lecture,sourceRevision:3})).toEqual({});
  expect(positionedNodes(lecture)[0].x).toBe(120);
  const svg = new DOMParser().parseFromString(mapSvg(lecture,pos),"image/svg+xml");
  expect(svg.querySelector("script, img, parsererror")).toBeNull();
  expect(svg.querySelector("a")?.getAttribute("href")).toContain("/lectures/171#source-2");
  clearAccessToken();
  expect(loadPositions(lecture)).toEqual({});
});
