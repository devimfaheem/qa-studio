import type { FolderNode } from "../../types";

export type Scope = { kind: "all" } | { kind: "unfiled" } | { kind: "folder"; id: number };

export interface FlatFolder {
  id: number;
  name: string;
  depth: number;
  path: string;
}

export function flatten(nodes: FolderNode[], depth = 0, prefix = ""): FlatFolder[] {
  return nodes.flatMap((n) => {
    const path = prefix ? `${prefix} / ${n.name}` : n.name;
    return [{ id: n.id, name: n.name, depth, path }, ...flatten(n.children, depth + 1, path)];
  });
}

export function FolderOptions({ folders }: { folders: FlatFolder[] }) {
  return (
    <>
      {folders.map((f) => (
        <option key={f.id} value={f.id}>
          {"  ".repeat(f.depth)}
          {f.name}
        </option>
      ))}
    </>
  );
}
