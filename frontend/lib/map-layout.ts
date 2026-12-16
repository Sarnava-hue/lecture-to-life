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

// Build SVG nodes with DOM APIs so lecture titles and labels remain plain text.
export function mapSvg(lecture: Lecture, positions: Positions) {
  const namespace = "http://www.w3.org/2000/svg";
  function element(tag: string, attributes: Record<string, string | number>) {
    const node = document.createElementNS(namespace, tag);
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, String(value));
    return node;
  }
  function label(parent: Element, x: number, y: number, text: string, color: string) {
    const node = element("text", {x, y, "font-size":14, "font-family":"sans-serif", fill:color, "text-anchor":"middle"});
    node.textContent = text;
    parent.append(node);
  }
  const points = lecture.conceptNodes.map(node => ({
    ...node, ...positions[node.id],
    lines: node.label.match(/.{1,20}(?:\s+|$)|.{1,20}/gu) ?? [node.label],
  }));
  const byId = new Map(points.map(p=>[p.id,p]));
  const x = Math.min(...points.map(p=>p.x))-32;
  const y = Math.min(...points.map(p=>p.y))-32;
  const w = Math.max(...points.map(p=>p.x))+252-x;
  const h = Math.max(...points.map(p=>p.y+p.lines.length*20))+64-y;
  const svg = element("svg", {viewBox:[x,y,w,h].join(" "), width:w, height:h, role:"img", "aria-label":lecture.title});
  svg.append(element("rect", {x,y,width:w,height:h,fill:"#f6f8ff"}));
  for (const edge of lecture.conceptEdges) {
    const from = byId.get(edge.source), to = byId.get(edge.target);
    if (!from || !to) continue;
    const x1=from.x+110, y1=from.y+20, x2=to.x+110, y2=to.y+20;
    svg.append(element("line", {x1,y1,x2,y2,stroke:"#6777aa","stroke-width":2}));
    if (edge.label) label(svg, (x1+x2)/2, (y1+y2)/2-5, edge.label, "#243064");
  }
  for (const point of points) {
    const href = evidence(lecture,point);
    const group = href ? element("a",{href:new URL(href,location.origin).href}) : element("g",{});
    const root = point.kind === "root";
    group.append(element("rect",{x:point.x,y:point.y,width:220,height:point.lines.length*20+20,
      rx:12,stroke:"#3349a2",fill:root?"#3349a2":"#ffffff"}));
    point.lines.forEach((line,i)=>label(group,point.x+110,point.y+25+20*i,line,root?"#fff":"#142052"));
    svg.append(group);
  }
  return new XMLSerializer().serializeToString(svg);
}

export function downloadMap(lecture: Lecture, positions: Positions) {
  const url = URL.createObjectURL(new Blob([mapSvg(lecture, positions)],{type:"image/svg+xml;charset=utf-8"}));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "lecture-" + lecture.id + "-map.svg";
  anchor.click();
  window.setTimeout(()=>URL.revokeObjectURL(url),1000);
}
