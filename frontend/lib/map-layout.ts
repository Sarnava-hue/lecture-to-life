import { workspaceKey } from "./api-client";
import type { ConceptNodeData, Lecture } from "@/types/study";

export type Positions = Record<string, {x:number; y:number}>;

function key(lecture: Lecture) {
  return workspaceKey("map-" + lecture.id + "-" + (lecture.sourceRevision ?? 0));
}

export function loadPositions(lecture?: Lecture): Positions {
  if (!lecture || typeof window === "undefined") return {};
  try {
    const positions = JSON.parse(localStorage.getItem(key(lecture)) || "{}");
    return Object.fromEntries(lecture.conceptNodes.flatMap(({id}) => {
      const point = positions[id];
      return Number.isFinite(point?.x) && Number.isFinite(point?.y) ? [[id,point]] : [];
    }));
  } catch { return {}; }
}

export function savePositions(lecture: Lecture, positions: Positions) {
  localStorage.setItem(key(lecture), JSON.stringify(positions));
}

export function evidence(lecture: Lecture, node: ConceptNodeData) {
  const phrase = node.label.trim().toLowerCase();
  const segment = phrase && lecture.segments.find(s => s.text.toLowerCase().includes(phrase));
  return segment ? `/lectures/${lecture.id}#source-${encodeURIComponent(segment.id)}` : undefined;
}

export function positionedNodes(lecture: Lecture) {
  const positions = loadPositions(lecture);
  return lecture.conceptNodes.map(node => ({
    ...node, ...positions[node.id], source: evidence(lecture, node),
  }));
}
