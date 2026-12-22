import { useState } from "react";
import { api } from "../../api";
import { Card } from "../../components/ui";
import type { FolderNode } from "../../types";
import FolderDialog, { type FolderAction } from "./FolderDialog";
import type { Scope } from "./folders";

interface Props {
  tree: FolderNode[];
  scope: Scope;
  onScope: (s: Scope) => void;
  onChanged: () => void;
}

export default function FolderTree({ tree, scope, onScope, onChanged }: Props) {
  const [dialog, setDialog] = useState<FolderAction | null>(null);
  const [collapsed, setCollapsed] = useState<Set<number>>(new Set());

  const submit = async (name: string) => {
    if (!dialog) return;
    if (dialog.kind === "create") await api.folders.create(name, dialog.parent?.id ?? null);
    else if (dialog.kind === "rename") await api.folders.update(dialog.folder.id, { name });
    else {
      await api.folders.remove(dialog.folder.id);
      if (scope.kind === "folder" && scope.id === dialog.folder.id) onScope({ kind: "all" });
    }
    onChanged();
  };

  const toggle = (id: number) =>
    setCollapsed((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  const renderNode = (n: FolderNode, depth: number): JSX.Element => {
    const selected = scope.kind === "folder" && scope.id === n.id;
    const open = !collapsed.has(n.id);
    return (
      <div key={n.id}>
        <div className={`tree-item ${selected ? "selected" : ""}`} style={{ paddingLeft: 4 + depth * 14 }} onClick={() => onScope({ kind: "folder", id: n.id })}>
          <span
            className="tree-toggle"
            onClick={(e) => {
              e.stopPropagation();
              toggle(n.id);
            }}
          >
            {n.children.length ? (open ? "▼" : "▶") : ""}
          </span>
          <span className="tree-name" title={n.name}>{n.name}</span>
          <span className="tree-actions" onClick={(e) => e.stopPropagation()}>
            <button className="icon-btn" title="Add subfolder" onClick={() => setDialog({ kind: "create", parent: n })}>+</button>
            <button className="icon-btn" title="Rename" onClick={() => setDialog({ kind: "rename", folder: n })}>✎</button>
            <button className="icon-btn" title="Delete folder" onClick={() => setDialog({ kind: "delete", folder: n })}>×</button>
          </span>
        </div>
        {open && n.children.map((c) => renderNode(c, depth + 1))}
      </div>
    );
  };

  return (
    <Card title="Folders" actions={<button className="icon-btn" title="New folder" onClick={() => setDialog({ kind: "create", parent: null })}>+</button>}>
      <div className={`tree-item ${scope.kind === "all" ? "selected" : ""}`} onClick={() => onScope({ kind: "all" })}>
        <span className="tree-toggle" />
        <span className="tree-name">All tests</span>
      </div>
      <div className={`tree-item ${scope.kind === "unfiled" ? "selected" : ""}`} onClick={() => onScope({ kind: "unfiled" })}>
        <span className="tree-toggle" />
        <span className="tree-name">Unfiled</span>
      </div>
      <div style={{ borderTop: "1px solid var(--border)", margin: "6px 0" }} />
      {tree.length === 0 && <div className="muted small" style={{ padding: "4px 8px" }}>No folders yet. Use + to add one.</div>}
      {tree.map((n) => renderNode(n, 0))}
      {dialog && <FolderDialog action={dialog} onSubmit={submit} onClose={() => setDialog(null)} />}
    </Card>
  );
}
