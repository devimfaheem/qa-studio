import { useState } from "react";
import { Button, ErrorBox, Field, Modal } from "../../components/ui";
import { useAction } from "../../hooks";
import type { FolderNode } from "../../types";

export type FolderAction =
  | { kind: "create"; parent: FolderNode | null }
  | { kind: "rename"; folder: FolderNode }
  | { kind: "delete"; folder: FolderNode };

interface Props {
  action: FolderAction;
  /** Should throw on failure, so the error shows inside the dialog. */
  onSubmit: (name: string) => Promise<void>;
  onClose: () => void;
}

export default function FolderDialog({ action, onSubmit, onClose }: Props) {
  const [name, setName] = useState(action.kind === "rename" ? action.folder.name : "");
  const act = useAction();
  const removing = action.kind === "delete";
  const unchanged = action.kind === "rename" && name.trim() === action.folder.name;

  const title =
    action.kind === "create" ? (action.parent ? "New subfolder" : "New folder")
    : action.kind === "rename" ? "Rename folder"
    : "Delete folder";

  return (
    <Modal title={title} onClose={onClose}>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          act.run(async () => {
            await onSubmit(name.trim());
            onClose();
          });
        }}
      >
        <ErrorBox error={act.error} />
        {action.kind === "delete" ? (
          <p>
            Delete <strong>{action.folder.name}</strong> and its subfolders? Tests inside become unfiled, not deleted.
          </p>
        ) : (
          <Field
            label="Folder name"
            hint={action.kind === "create" && action.parent ? `Inside "${action.parent.name}"` : undefined}
          >
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} placeholder="Login" autoFocus />
          </Field>
        )}
        <div className="row gap-sm" style={{ justifyContent: "flex-end" }}>
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button
            type="submit"
            variant={removing ? "danger" : "primary"}
            busy={act.busy}
            disabled={!removing && (!name.trim() || unchanged)}
          >
            {action.kind === "create" ? "Create folder" : action.kind === "rename" ? "Rename" : "Delete"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
