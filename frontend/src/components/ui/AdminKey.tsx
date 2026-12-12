import { KeyRound } from "lucide-react";
import { useState, type FormEvent } from "react";
import { adminKey } from "../../lib/api";

/** Header popover to store the admin key used for simulate / rollback (kept in localStorage). */
export function AdminKeyButton() {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState(adminKey.get());
  const [saved, setSaved] = useState(Boolean(adminKey.get()));

  function save(e: FormEvent) {
    e.preventDefault();
    adminKey.set(value.trim());
    setSaved(Boolean(value.trim()));
    setOpen(false);
  }

  return (
    <div className="relative">
      <button
        type="button"
        data-testid="admin-key-button"
        onClick={() => setOpen((o) => !o)}
        aria-label="Admin key"
        aria-expanded={open}
        className={`grid h-9 w-9 place-items-center rounded-lg border bg-surface/60 transition hover:text-ink ${saved ? "border-healthy/50 text-healthy" : "border-line text-muted"}`}
      >
        <KeyRound size={16} />
      </button>
      {open && (
        <form onSubmit={save} className="panel absolute right-0 top-11 z-50 w-72 p-4">
          <label htmlFor="admin-key" className="label">
            Admin key (needed to simulate &amp; roll back)
          </label>
          <input
            id="admin-key"
            data-testid="admin-key-input"
            type="password"
            autoComplete="off"
            className="field font-mono"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder="leave empty for local stack"
          />
          <p className="mt-2 text-[11px] text-muted">Stored only in this browser.</p>
          <button data-testid="admin-key-save" type="submit" className="btn-primary mt-3 w-full py-2">
            Save
          </button>
        </form>
      )}
    </div>
  );
}
