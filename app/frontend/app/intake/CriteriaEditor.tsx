"use client";

import { useEffect, useRef, useState } from "react";
import {
  ApiError,
  deleteRubricTemplate,
  draftCriteria,
  listRubricTemplates,
  saveRubricTemplate,
  type RubricTemplateList,
} from "../../lib/api";
import styles from "./intake.module.css";

export interface CriteriaEditorProps {
  goal: string;
  metricsOnly: boolean;
  /** Called with the trimmed approved list, or null whenever there is no approval. */
  onApprovedChange: (approved: string[] | null) => void;
}

interface Row {
  id: number;
  text: string;
}

type Focus = { kind: "row"; id: number } | { kind: "add" } | null;

const METRICS_ONLY_TEXT =
  "A checklist needs the optional AI service, which Metrics-Only mode keeps switched off. Your goal is still saved and is not sent to the AI service.";
const DRAFT_CANCELLED_TEXT =
  "Drafting was cancelled. Your goal is still saved, and you can upload without a checklist.";
const DRAFT_FAILED_TEXT =
  "The checklist could not be drafted just now. Your goal is still saved, and you can upload without a checklist.";

/**
 * Optional yes/no checklist: draft from the goal, edit, then explicitly approve.
 * Only an approved list is reported upward; any later edit clears the approval.
 * Blank rows are not dropped silently: approving is blocked until they are filled or deleted.
 */
export default function CriteriaEditor({ goal, metricsOnly, onApprovedChange }: CriteriaEditorProps) {
  const [rows, setRows] = useState<Row[]>([]);
  const [aiTag, setAiTag] = useState<string | null>(null);
  const [approved, setApproved] = useState(false);
  const [loading, setLoading] = useState(false);
  const [unavailable, setUnavailable] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const attempt = useRef(0); // which draft request is current; a cancelled one is ignored when it ends
  const nextId = useRef(1);
  const inputs = useRef(new Map<number, HTMLInputElement>());
  const addButton = useRef<HTMLButtonElement | null>(null);
  const pendingFocus = useRef<Focus>(null);
  const hasGoal = goal.trim().length > 0;
  const [own, setOwn] = useState(false);
  const [picker, setPicker] = useState<RubricTemplateList | null>(null);
  const [saving, setSaving] = useState(false);
  const [tplName, setTplName] = useState("");
  const hasList = aiTag !== null || own;

  useEffect(() => {
    // This effect runs after every commit, including a still-pending commit from before the click that
    // set pendingFocus (React flushes earlier passive effects before rendering the next update). Only
    // consume the request once its element exists, otherwise that stale run would drop it.
    const target = pendingFocus.current;
    if (!target) return;
    const el = target.kind === "row" ? inputs.current.get(target.id) : addButton.current;
    if (!el) return;
    pendingFocus.current = null;
    el.focus();
  });

  useEffect(() => {
    if (!loading) return;
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [loading]);

  function newRow(text: string): Row {
    return { id: nextId.current++, text };
  }

  function unapprove() {
    if (approved) {
      setApproved(false);
      onApprovedChange(null);
      setNotice("Checklist changed. It is not approved; approve it again to send it.");
    }
  }

  async function suggest() {
    if (!hasGoal || loading) return;
    const mine = ++attempt.current;
    setElapsed(0);
    setLoading(true);
    setNotice("");
    setUnavailable(null);
    setApproved(false);
    onApprovedChange(null);
    try {
      const res = await draftCriteria(goal.trim(), false);
      if (mine !== attempt.current) return; // cancelled while waiting: ignore the late answer
      setAiTag(res.ai_tag);
      if (res.available) {
        setRows(res.criteria.map((c) => newRow(c)));
        setNotice("Checklist drafted. Edit it, then approve it if you want it sent. It is not approved yet.");
      } else {
        setRows([]);
        setUnavailable(res.message);
      }
    } catch (err) {
      if (mine !== attempt.current) return;
      // A 422 carries the server's own reason, e.g. "The goal or rubric is too long."
      setUnavailable(err instanceof ApiError && err.status === 422 && err.detail ? err.detail : DRAFT_FAILED_TEXT);
    } finally {
      if (mine === attempt.current) setLoading(false);
    }
  }

  /** Stop waiting. The request cannot be aborted here, so its late answer is dropped. */
  function cancel() {
    attempt.current++;
    setLoading(false);
    setRows([]);
    setAiTag(null);
    setOwn(false);
    setNotice("");
    setUnavailable(DRAFT_CANCELLED_TEXT);
  }

  function startOwn() {
    unapprove();
    setUnavailable(null);
    setAiTag(null);
    setOwn(true);
    const row = newRow("");
    pendingFocus.current = { kind: "row", id: row.id };
    setRows([row]);
    setNotice("Write your own items. Nothing is approved yet.");
  }

  async function openPicker() {
    if (picker) {
      setPicker(null);
      return;
    }
    try {
      setPicker(await listRubricTemplates());
    } catch {
      setNotice("Saved templates could not be read just now.");
    }
  }

  function loadTemplate(name: string, items: string[]) {
    unapprove();
    setUnavailable(null);
    setAiTag(null);
    setOwn(true);
    setRows(items.map((c) => newRow(c)));
    setPicker(null);
    setNotice(`Template "${name}" loaded. Edit it, then approve it. It is not approved yet.`);
  }

  async function removeTemplate(id: string, name: string) {
    try {
      await deleteRubricTemplate(id);
      setPicker((p) => (p ? { ...p, templates: p.templates.filter((t) => t.id !== id) } : p));
      setNotice(`Template "${name}" deleted.`);
    } catch {
      setNotice("That template could not be deleted just now.");
    }
  }

  async function saveTemplate() {
    const items = rows.map((r) => r.text.trim()).filter(Boolean);
    try {
      await saveRubricTemplate(tplName, items);
      setSaving(false);
      setTplName("");
      setPicker(null);
      setNotice("Template saved on this computer.");
    } catch (err) {
      setNotice(err instanceof ApiError && err.detail ? err.detail : "The template could not be saved just now.");
    }
  }

  function editRow(id: number, text: string) {
    unapprove();
    setRows((rs) => rs.map((r) => (r.id === id ? { ...r, text } : r)));
  }

  function addRow() {
    unapprove();
    const row = newRow("");
    pendingFocus.current = { kind: "row", id: row.id };
    setRows((rs) => [...rs, row]);
  }

  function deleteRow(id: number) {
    unapprove();
    const i = rows.findIndex((r) => r.id === id);
    const rest = rows.filter((r) => r.id !== id);
    const neighbour = rest[i] ?? rest[i - 1];
    pendingFocus.current = neighbour ? { kind: "row", id: neighbour.id } : { kind: "add" };
    setRows(rest);
    setNotice("Item deleted.");
  }

  function approve() {
    const blank = rows.find((r) => r.text.trim() === "");
    if (rows.length === 0) {
      setNotice("Add at least one item before approving, or skip the checklist.");
      pendingFocus.current = { kind: "add" };
      return;
    }
    if (blank) {
      setNotice("Fill in or delete the empty items before approving. Nothing is approved yet.");
      pendingFocus.current = { kind: "row", id: blank.id };
      return;
    }
    const list = rows.map((r) => r.text.trim());
    setApproved(true);
    onApprovedChange(list);
    setNotice(`Checklist approved: ${list.length} item${list.length === 1 ? "" : "s"} will be sent with your upload.`);
  }

  return (
    <section className={styles.group} aria-labelledby="criteria-heading">
      <h2 id="criteria-heading" className={styles.criteriaHeading}>
        Checklist (optional)
      </h2>
      <p className="muted">
        Turn your goal into yes/no items you can edit. Only a checklist you approve is sent. You can skip this.
      </p>
      {metricsOnly && (
        <p className="note" data-testid="criteria-metrics-only">
          {METRICS_ONLY_TEXT}
        </p>
      )}
      <div className={styles.criteriaActions}>
        {!metricsOnly && (
          <>
            <button
              type="button"
              onClick={suggest}
              disabled={!hasGoal || loading}
              // Visibly different when off, not just a changed hint (#321).
              style={!hasGoal || loading ? { opacity: 0.5, cursor: "not-allowed" } : undefined}
            >
              {loading ? "Drafting..." : "Suggest checklist"}
            </button>
            {loading && (
              <>
                <span className="muted" data-testid="criteria-elapsed">
                  {elapsed} s
                </span>
                <button type="button" onClick={cancel}>
                  Cancel
                </button>
              </>
            )}
          </>
        )}
        <button type="button" onClick={startOwn}>
          Write my own list
        </button>
        <button type="button" onClick={openPicker} aria-expanded={picker !== null}>
          Use a template
        </button>
      </div>
      {!metricsOnly && !hasGoal && <p className="muted">Type or attach a goal or rubric above to draft a checklist.</p>}

      {picker && (
        <div data-testid="template-picker">
          {picker.templates.length === 0 ? (
            <p className="muted">{picker.copy.empty}</p>
          ) : (
            <ul className={styles.criteriaList} aria-label="Saved templates">
              {picker.templates.map((t) => (
                <li key={t.id} className={styles.criteriaRow}>
                  <span>
                    {t.name} ({t.criteria.length})
                  </span>
                  <button type="button" onClick={() => loadTemplate(t.name, t.criteria)} aria-label={`Use template ${t.name}`}>
                    Use
                  </button>
                  <button type="button" onClick={() => removeTemplate(t.id, t.name)} aria-label={`Delete template ${t.name}`}>
                    Delete
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p className="muted">{picker.local_only_note}</p>
        </div>
      )}

      {unavailable && (
        <p className="note" data-testid="criteria-unavailable">
          {unavailable}
        </p>
      )}

      {hasList && !unavailable && (
        <div>
          {aiTag && (
            <p className={styles.criteriaTag}>
              <strong>{aiTag}</strong>
            </p>
          )}
          <ul className={styles.criteriaList} aria-label="Checklist items">
            {rows.map((r, i) => (
              <li key={r.id} className={styles.criteriaRow}>
                <input
                  type="text"
                  value={r.text}
                  aria-label={`Checklist item ${i + 1}`}
                  ref={(el) => {
                    if (el) inputs.current.set(r.id, el);
                    else inputs.current.delete(r.id);
                  }}
                  onChange={(e) => editRow(r.id, e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") e.preventDefault(); // Enter must not submit the upload form
                  }}
                />
                <button type="button" onClick={() => deleteRow(r.id)} aria-label={`Delete checklist item ${i + 1}`}>
                  Delete
                </button>
              </li>
            ))}
          </ul>
          <div className={styles.criteriaActions}>
            <button type="button" ref={addButton} onClick={addRow}>
              Add item
            </button>
            <button type="button" className="primary" onClick={approve}>
              Approve checklist
            </button>
            {saving ? (
              <span>
                <input
                  type="text"
                  value={tplName}
                  aria-label="Template name"
                  onChange={(e) => setTplName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") e.preventDefault();
                  }}
                />
                <button type="button" onClick={saveTemplate}>
                  Save
                </button>
              </span>
            ) : (
              <button type="button" onClick={() => setSaving(true)} disabled={rows.every((r) => !r.text.trim())}>
                Save as template
              </button>
            )}
          </div>
          <p data-testid="criteria-state">
            <strong>{approved ? "Approved." : "Not approved."}</strong>{" "}
            {approved
              ? metricsOnly
                ? "This list will be kept with your report as you wrote it. It is not evaluated."
                : "This checklist will be sent with your upload."
              : "This checklist will not be sent unless you approve it."}
          </p>
        </div>
      )}

      <p role="status" aria-live="polite" className="muted">
        {notice}
      </p>
    </section>
  );
}
