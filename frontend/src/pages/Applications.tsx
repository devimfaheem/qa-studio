import { useEffect, useState } from "react";
import { api } from "../api";
import { Button, Card, Empty, ErrorBox, Field, Modal, fmtDate } from "../components/ui";
import { useAction, useLoad } from "../hooks";
import type { Application, Credential } from "../types";

const blankApp = { name: "", base_url: "", environment: "staging" };

export default function Applications() {
  const apps = useLoad(() => api.apps.list(), []);
  const [selected, setSelected] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    if (selected == null && apps.data?.length) setSelected(apps.data[0].id);
  }, [apps.data, selected]);

  const current = apps.data?.find((a) => a.id === selected) ?? null;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Applications</h1>
          <div className="page-sub">Apps under test and the logins runs use. Passwords are encrypted and never shown again.</div>
        </div>
        <Button variant="primary" onClick={() => setCreating(true)}>New application</Button>
      </div>
      <ErrorBox error={apps.error} />
      <div className="split split-2">
        <Card className="flush">
          {apps.data && apps.data.length === 0 && <Empty title="No applications yet">Add the app you want to test.</Empty>}
          <div className="list" style={{ padding: 6 }}>
            {apps.data?.map((a) => (
              <div key={a.id} className={`list-item ${a.id === selected ? "selected" : ""}`} onClick={() => setSelected(a.id)}>
                <div className="grow">
                  <div className="list-item-title">{a.name}</div>
                  <div className="muted small ellipsis">{a.base_url}</div>
                </div>
                <span className="badge">{a.environment}</span>
              </div>
            ))}
          </div>
        </Card>
        {current ? (
          <AppDetail
            key={current.id}
            app={current}
            onSaved={(a) => apps.setData(apps.data?.map((x) => (x.id === a.id ? a : x)))}
            onDeleted={() => {
              setSelected(null);
              apps.reload();
            }}
          />
        ) : (
          apps.data?.length ? null : <div />
        )}
      </div>
      {creating && (
        <AppForm
          title="New application"
          initial={blankApp}
          onClose={() => setCreating(false)}
          onSubmit={async (b) => {
            const a = await api.apps.create(b);
            setCreating(false);
            await apps.reload();
            setSelected(a.id);
          }}
        />
      )}
    </>
  );
}

function AppForm({ title, initial, onClose, onSubmit }: {
  title: string;
  initial: typeof blankApp;
  onClose: () => void;
  onSubmit: (b: typeof blankApp) => Promise<void>;
}) {
  const [form, setForm] = useState(initial);
  const act = useAction();
  return (
    <Modal title={title} onClose={onClose}>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          act.run(() => onSubmit(form));
        }}
      >
        <ErrorBox error={act.error} />
        <Field label="Name">
          <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required autoFocus />
        </Field>
        <Field label="Base URL" hint="Where every test starts, e.g. https://staging.example.com/login">
          <input value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} required type="url" />
        </Field>
        <Field label="Environment">
          <input value={form.environment} onChange={(e) => setForm({ ...form, environment: e.target.value })} />
        </Field>
        <div className="row gap-sm">
          <Button type="submit" variant="primary" busy={act.busy}>Save</Button>
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
        </div>
      </form>
    </Modal>
  );
}

function AppDetail({ app, onSaved, onDeleted }: { app: Application; onSaved: (a: Application) => void; onDeleted: () => void }) {
  const [editing, setEditing] = useState(false);
  const del = useAction();
  return (
    <div>
      <Card
        title={app.name}
        actions={
          <>
            <Button size="sm" onClick={() => setEditing(true)}>Edit</Button>
            <Button
              size="sm"
              variant="danger"
              busy={del.busy}
              onClick={() =>
                confirm(`Delete "${app.name}" and its credentials?`) &&
                del.run(async () => {
                  await api.apps.remove(app.id);
                  onDeleted();
                })
              }
            >
              Delete
            </Button>
          </>
        }
      >
        <ErrorBox error={del.error && (del.error.startsWith("Conflict") ? "This app has past runs. Delete its runs first." : del.error)} />
        <div className="grid-3">
          <Field label="Base URL"><a href={app.base_url} target="_blank" rel="noreferrer" className="ellipsis">{app.base_url}</a></Field>
          <Field label="Environment"><span>{app.environment}</span></Field>
          <Field label="Created"><span>{fmtDate(app.created_at)}</span></Field>
        </div>
      </Card>
      <Credentials app={app} />
      {editing && (
        <AppForm
          title="Edit application"
          initial={{ name: app.name, base_url: app.base_url, environment: app.environment }}
          onClose={() => setEditing(false)}
          onSubmit={async (b) => {
            onSaved(await api.apps.update(app.id, b));
            setEditing(false);
          }}
        />
      )}
    </div>
  );
}

function Credentials({ app }: { app: Application }) {
  const creds = useLoad(() => api.apps.credentials(app.id), [app.id]);
  const [form, setForm] = useState<{ cred?: Credential } | null>(null);
  const act = useAction();

  return (
    <Card title="Credentials" actions={<Button size="sm" onClick={() => setForm({})}>Add credential</Button>}>
      <ErrorBox error={creds.error || act.error} />
      <p className="muted small" style={{ marginTop: 0 }}>
        Tests refer to these as <code>&lt;username&gt;</code> and <code>&lt;password&gt;</code>. The model only sees the
        placeholders; the real values are typed into the app's own site and kept out of logs.
      </p>
      {creds.data?.length === 0 ? (
        <Empty title="No credentials">Add a login if your tests sign in.</Empty>
      ) : (
        <div className="table-wrap"><table>
          <thead>
            <tr><th>Label</th><th>Username</th><th>Password</th><th /></tr>
          </thead>
          <tbody>
            {creds.data?.map((c) => (
              <tr key={c.id}>
                <td>{c.label}</td>
                <td className="mono">{c.username}</td>
                <td className="muted">{c.has_secret ? "•••••••• (stored)" : "—"}</td>
                <td className="row gap-sm" style={{ justifyContent: "flex-end" }}>
                  <Button size="sm" onClick={() => setForm({ cred: c })}>Edit</Button>
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() =>
                      confirm(`Delete credential "${c.label}"?`) &&
                      act.run(async () => {
                        await api.credentials.remove(c.id);
                        await creds.reload();
                      })
                    }
                  >
                    Delete
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
      {form && (
        <CredentialForm
          cred={form.cred}
          onClose={() => setForm(null)}
          onSubmit={async (b) => {
            if (form.cred) {
              await api.credentials.update(form.cred.id, { label: b.label, username: b.username, ...(b.secret ? { secret: b.secret } : {}) });
            } else {
              await api.apps.addCredential(app.id, b);
            }
            setForm(null);
            await creds.reload();
          }}
        />
      )}
    </Card>
  );
}

function CredentialForm({ cred, onClose, onSubmit }: {
  cred?: Credential;
  onClose: () => void;
  onSubmit: (b: { label: string; username: string; secret: string }) => Promise<void>;
}) {
  const [f, setF] = useState({ label: cred?.label ?? "", username: cred?.username ?? "", secret: "" });
  const act = useAction();
  return (
    <Modal title={cred ? "Edit credential" : "Add credential"} onClose={onClose}>
      <form
        className="stack"
        autoComplete="off"
        onSubmit={(e) => {
          e.preventDefault();
          act.run(() => onSubmit(f));
        }}
      >
        <ErrorBox error={act.error} />
        <Field label="Label"><input value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} required placeholder="admin" autoFocus /></Field>
        <Field label="Username"><input value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} required autoComplete="off" /></Field>
        <Field label="Password" hint={cred ? "Leave empty to keep the stored password." : "Stored encrypted. It can't be viewed again."}>
          <input type="password" value={f.secret} onChange={(e) => setF({ ...f, secret: e.target.value })} required={!cred} autoComplete="new-password" />
        </Field>
        <div className="row gap-sm">
          <Button type="submit" variant="primary" busy={act.busy}>Save</Button>
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
        </div>
      </form>
    </Modal>
  );
}
