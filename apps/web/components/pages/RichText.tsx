"use client";

import { TableKit } from "@tiptap/extension-table";
import { type Editor, EditorContent, Node, useEditor, useEditorState } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { type FormEvent, type MouseEvent, type ReactNode, useState } from "react";

import { DocumentModal } from "@/components/DocumentModal";

type Body = Record<string, unknown>;

// The same rule as Navigator's page_content.py, which has the last word on what a page may hold.
const SAFE_LINK = /^(?:https?:\/\/|mailto:)\S+$/i;

// A numbered button that leads to one passage of a source document. The number itself comes from the
// stylesheet, so it is always in order.
const Source = Node.create({
  name: "source",
  group: "inline",
  inline: true,
  atom: true,
  addAttributes: () => ({
    doc_id: { default: null, parseHTML: (el: HTMLElement) => el.dataset.doc, renderHTML: (a) => ({ "data-doc": a.doc_id }) },
    passage: { default: null, parseHTML: (el: HTMLElement) => Number(el.dataset.passage), renderHTML: (a) => ({ "data-passage": a.passage }) },
  }),
  parseHTML: () => [{ tag: "button[data-doc][data-passage]" }],
  renderHTML: ({ node, HTMLAttributes }) => [
    "button",
    { ...HTMLAttributes, type: "button", class: "ns-source", title: node.attrs.doc_id, "aria-label": `Source: ${node.attrs.doc_id}, passage ${node.attrs.passage + 1}` },
  ],
});

/** Opens the passage when a source number inside is pressed. */
function WithSources({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState<{ doc: string; passage: number } | null>(null);
  function press(e: MouseEvent) {
    const { doc, passage } = (e.target as HTMLElement).closest<HTMLElement>("button.ns-source")?.dataset ?? {};
    if (doc) setOpen({ doc, passage: Number(passage) });
  }
  return (
    <>
      {/* The buttons inside are what a keyboard reaches, and pressing one arrives here as a click. */}
      {/* eslint-disable-next-line jsx-a11y/no-static-element-interactions, jsx-a11y/click-events-have-key-events */}
      <div onClick={press}>{children}</div>
      {open && <DocumentModal docId={open.doc} passage={open.passage} mark="where this comes from" onClose={() => setOpen(null)} />}
    </>
  );
}

const extensions = (editable: boolean) => [
  Source,
  StarterKit.configure({
    heading: { levels: [1, 2, 3] },
    code: false,
    codeBlock: false,
    underline: false,
    link: {
      openOnClick: !editable,
      defaultProtocol: "https",
      isAllowedUri: (url) => SAFE_LINK.test(url),
      HTMLAttributes: { target: "_blank", rel: "noopener noreferrer nofollow" },
    },
  }),
  TableKit.configure({ table: { resizable: false } }),
];

export function ReadText({ body }: { body: Body }) {
  const editor = useEditor({ extensions: extensions(false), content: body, editable: false, immediatelyRender: false }, [body]);
  return (
    <WithSources>
      <EditorContent editor={editor} className="ns-page" />
    </WithSources>
  );
}

export function WriteText({ body, onChange }: { body: Body; onChange: (body: Body) => void }) {
  const editor = useEditor({
    extensions: extensions(true),
    content: body,
    immediatelyRender: false,
    onUpdate: ({ editor: e }) => onChange(e.getJSON() as Body),
    editorProps: { attributes: { role: "textbox", "aria-multiline": "true", "aria-label": "Page text" } },
  });
  return (
    <>
      {editor && <Toolbar editor={editor} />}
      <WithSources>
        <EditorContent editor={editor} className="ns-page ns-page-edit" />
      </WithSources>
    </>
  );
}

function Tool({ label, on, disabled, onPress, children }: { label: string; on?: boolean; disabled?: boolean; onPress: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      aria-pressed={on}
      disabled={disabled}
      onMouseDown={(e) => e.preventDefault()} // keeps the selection in the text
      onClick={onPress}
      className={`flex h-8 min-w-8 items-center justify-center rounded px-2 text-[13px] focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-35 ${
        on ? "bg-blue-50 font-semibold text-blue-800" : "text-slate-700 hover:bg-slate-100"
      }`}
    >
      {children}
    </button>
  );
}

const icon = (path: string) => (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={path} />
  </svg>
);
const Gap = () => <span aria-hidden="true" className="mx-1 h-5 w-px bg-slate-200" />;

function Toolbar({ editor }: { editor: Editor }) {
  const [link, setLink] = useState<string | null>(null); // the address being typed, while the link row is open
  const now = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      block: ([1, 2, 3] as const).find((level) => e.isActive("heading", { level })) ?? 0,
      bold: e.isActive("bold"),
      italic: e.isActive("italic"),
      strike: e.isActive("strike"),
      bullets: e.isActive("bulletList"),
      numbers: e.isActive("orderedList"),
      quote: e.isActive("blockquote"),
      link: e.isActive("link"),
      table: e.isActive("table"),
      undo: e.can().undo(),
      redo: e.can().redo(),
    }),
  });
  const run = () => editor.chain().focus();

  function saveLink(e: FormEvent) {
    e.preventDefault();
    const typed = (link ?? "").trim();
    const href = !typed || SAFE_LINK.test(typed) ? typed : `https://${typed}`;
    const at = run().extendMarkRange("link");
    if (!href) at.unsetLink().run();
    else if (editor.state.selection.empty && !now.link) run().insertContent({ type: "text", text: typed, marks: [{ type: "link", attrs: { href } }] }).run();
    else at.setLink({ href }).run();
    setLink(null);
  }

  return (
    <div className="sticky top-0 z-10 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div role="toolbar" aria-label="Formatting" className="flex flex-wrap items-center gap-0.5 px-4 py-1.5">
        <select
          aria-label="Text style"
          value={now.block}
          onChange={(e) => {
            const level = Number(e.target.value) as 0 | 1 | 2 | 3;
            if (level === 0) run().setParagraph().run();
            else run().setHeading({ level }).run();
          }}
          className="mr-1 h-8 rounded border border-slate-200 bg-white px-2 text-[13px] text-slate-700 focus-visible:ring-2 focus-visible:ring-blue-500"
        >
          <option value={0}>Text</option>
          <option value={1}>Heading 1</option>
          <option value={2}>Heading 2</option>
          <option value={3}>Heading 3</option>
        </select>
        <Tool label="Bold" on={now.bold} onPress={() => run().toggleBold().run()}><b>B</b></Tool>
        <Tool label="Italic" on={now.italic} onPress={() => run().toggleItalic().run()}><i className="font-serif">I</i></Tool>
        <Tool label="Strikethrough" on={now.strike} onPress={() => run().toggleStrike().run()}><s>S</s></Tool>
        <Gap />
        <Tool label="Bulleted list" on={now.bullets} onPress={() => run().toggleBulletList().run()}>{icon("M6 4h8M6 8h8M6 12h8M2.5 4h.01M2.5 8h.01M2.5 12h.01")}</Tool>
        <Tool label="Numbered list" on={now.numbers} onPress={() => run().toggleOrderedList().run()}>{icon("M7 4h7M7 8h7M7 12h7M2 3l1-.7V6M2 10.2c1.8-1 2.2.6.2 2.8H4")}</Tool>
        <Tool label="Quote" on={now.quote} onPress={() => run().toggleBlockquote().run()}>{icon("M2.5 3v10M6 5h8M6 8h8M6 11h5")}</Tool>
        <Gap />
        <Tool label="Link" on={now.link} onPress={() => setLink(link === null ? String(editor.getAttributes("link").href ?? "") : null)}>{icon("M6.5 9.5l3-3M7 4.5l1.2-1.2a2.8 2.8 0 014 4L11 8.5M9 11.5l-1.2 1.2a2.8 2.8 0 01-4-4L5 7.5")}</Tool>
        <Tool label="Insert table" disabled={now.table} onPress={() => run().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()}>{icon("M2 3h12v10H2zM2 6.5h12M6 3v10M10 3v10")}</Tool>
        <Gap />
        <Tool label="Undo" disabled={!now.undo} onPress={() => run().undo().run()}>{icon("M5.5 3L3 5.5 5.5 8M3 5.5h6.5a3.5 3.5 0 010 7H6")}</Tool>
        <Tool label="Redo" disabled={!now.redo} onPress={() => run().redo().run()}>{icon("M10.5 3L13 5.5 10.5 8M13 5.5H6.5a3.5 3.5 0 000 7H10")}</Tool>
      </div>
      {now.table && (
        <div role="toolbar" aria-label="Table" className="flex flex-wrap items-center gap-0.5 border-t border-slate-100 px-4 py-1">
          <Tool label="Add a row below" onPress={() => run().addRowAfter().run()}>Add row</Tool>
          <Tool label="Add a column to the right" onPress={() => run().addColumnAfter().run()}>Add column</Tool>
          <Tool label="Delete this row" onPress={() => run().deleteRow().run()}>Delete row</Tool>
          <Tool label="Delete this column" onPress={() => run().deleteColumn().run()}>Delete column</Tool>
          <Tool label="Delete the table" onPress={() => run().deleteTable().run()}>Delete table</Tool>
        </div>
      )}
      {link !== null && (
        <form onSubmit={saveLink} className="flex items-center gap-2 border-t border-slate-100 px-4 py-2">
          <label htmlFor="link-address" className="text-[12px] text-slate-600">Link address</label>
          <input
            id="link-address"
            autoFocus
            value={link}
            onChange={(e) => setLink(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && setLink(null)}
            placeholder="https://"
            className="min-w-0 flex-1 rounded border border-slate-300 px-2 py-1 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          />
          <button type="submit" className="rounded bg-slate-900 px-3 py-1.5 text-[12px] font-medium text-white hover:bg-slate-700">
            {link.trim() || !now.link ? "Set link" : "Remove link"}
          </button>
        </form>
      )}
    </div>
  );
}
