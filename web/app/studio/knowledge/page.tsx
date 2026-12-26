"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { BookOpen, Check, CircleNotch, Eye, FileText, UploadSimple, WarningCircle } from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { Card, Pill } from "@/components/ui";
import { useStudio, Page, Empty, Skeleton } from "../ctx";

type Doc = {
  name: string; chunks: number; engine: string; pages?: number | null; needs_review: boolean;
  vision_error?: string; read_at?: string; chars: number; size_bytes?: number | null; preview: string;
};

const ENGINE_LABEL: Record<string, string> = {
  "sarvam-vision": "Sarvam Vision",
  pypdf: "read locally",
  text: "plain text",
  unknown: "read earlier",
};

export default function KnowledgePage() {
  const { persona: p, toast } = useStudio();
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [summary, setSummary] = useState<any>(null);
  const [scanning, setScanning] = useState(false);
  const [open, setOpen] = useState<string>("");

  const load = () => api(`/api/personas/${p.id}/docs/insight`).then((data: any) => { setDocs(data.documents); setSummary(data.summary); }).catch(() => setDocs([]));
  useEffect(() => { load(); }, [p.id]); // eslint-disable-line

  async function scan(file?: File) {
    if (!file) return;
    setScanning(true);
    const form = new FormData();
    form.append("file", file);
    try {
      const result = await api(`/api/personas/${p.id}/docs/scan`, { method: "POST", body: form });
      toast(result.engine === "sarvam-vision"
        ? `Sarvam Vision read ${result.pages || "the"} page(s)${result.needs_review ? ", some of it needs a look" : ""}`
        : `Read locally with ${result.chunks} chunks, marked for a look`);
      load();
    } catch (error: any) {
      toast(error.message || "That document could not be read", "err");
    } finally { setScanning(false); }
  }

  return (
    <Page title="Knowledge" sub="What your StandIn has read, and how well it read it."
      actions={<><Link href="/studio/persona" className="clay-sm inline-flex h-8 items-center bg-white px-3 text-[13px] font-medium">Paste answers</Link><label className={`inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-full bg-ink px-3.5 text-[13px] font-medium text-canvas ${scanning ? "opacity-60" : ""}`}>
        {scanning ? <CircleNotch size={13} className="animate-spin" /> : <UploadSimple size={13} />}
        {scanning ? "Reading" : "Add a document"}
        <input type="file" accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff" className="hidden" onChange={(event) => scan(event.target.files?.[0])} />
      </label></>}>

      <div className="grid gap-3 sm:grid-cols-3">
        {[["Documents", summary?.total ?? "–"], ["Read by Sarvam Vision", summary?.by_vision ?? "–"], ["Need a second look", summary?.needs_review ?? "–"]].map(([label, value]) => (
          <Card key={label} className="p-4"><div className="text-[22px] font-semibold tnum">{value}</div><div className="text-[12.5px] text-ink-soft">{label}</div></Card>))}
      </div>

      <Card className="mt-3 p-4">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[14px] font-medium">Documents</h2>
        </div>
        {docs === null ? <Skeleton rows={3} /> : docs.length === 0 ? (
          <Empty icon={<BookOpen size={18} />} title="Nothing read yet" sub="A resume, a rate card, a brochure, a scanned page. Scans and Indic-script PDFs go through Sarvam Vision; plain text is read locally."
            action={<label className="mt-1 inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-full bg-ink px-3 text-[12.5px] font-medium text-canvas"><UploadSimple size={13} />Add the first one<input type="file" accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff" className="hidden" onChange={(event) => scan(event.target.files?.[0])} /></label>} />
        ) : (
          <div className="space-y-2">
            {docs.map((doc) => (
              <div key={doc.name} className="clay-pressed px-3 py-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  <FileText size={15} className="shrink-0 text-ink-mute" />
                  <span className="min-w-0 flex-1 truncate text-[13px] font-medium">{doc.name}</span>
                  {doc.engine === "sarvam-vision" || doc.engine === "pypdf" || doc.engine === "text"
                    ? <Pill tone={doc.engine === "sarvam-vision" ? "mint" : doc.needs_review ? "butter" : "white"}>{ENGINE_LABEL[doc.engine]}</Pill>
                    : <span className="text-[11.5px] text-ink-mute">reader and pages not recorded</span>}
                  {doc.pages ? <span className="text-[11.5px] text-ink-mute">{doc.pages} page{doc.pages > 1 ? "s" : ""}</span> : null}
                  <span className="text-[11.5px] text-ink-mute">{doc.chunks} chunks</span>
                  <button onClick={() => setOpen(open === doc.name ? "" : doc.name)} className="inline-flex h-7 items-center gap-1 rounded-full border border-rule bg-white px-2.5 text-[12px] font-medium">
                    <Eye size={12} />{open === doc.name ? "Hide" : "What it read"}
                  </button>
                </div>
                {doc.needs_review && (
                  <p className="mt-1.5 flex items-start gap-1.5 text-[12px] text-peach-deep">
                    <WarningCircle size={13} className="mt-0.5 shrink-0" />
                    {doc.engine === "sarvam-vision" ? "Sarvam Vision read part of this document; the rest needs a look." : "This was read locally, not by Sarvam Vision, so a scan or an Indic-script page may have been missed."}
                    {doc.vision_error ? <span className="text-ink-mute"> ({doc.vision_error})</span> : null}
                  </p>)}
                {open === doc.name && (
                  <div className="mt-2 rounded-xl border border-rule bg-white/80 p-3">
                    <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-[0.12em] text-ink-mute"><Check size={11} />Extracted text, first 900 characters</div>
                    <p className="mt-1.5 whitespace-pre-wrap text-[12.5px] leading-relaxed text-ink-soft">{doc.preview || "Nothing was extracted."}</p>
                    <div className="mt-2 flex flex-wrap gap-3 text-[11.5px] text-ink-mute">
                      <span>{doc.chars.toLocaleString("en-IN")} characters</span>
                      {doc.size_bytes ? <span>{Math.round(doc.size_bytes / 1024)} KB file</span> : null}
                      {doc.read_at ? <span>read {doc.read_at.replace("T", " ").replace("Z", " UTC")}</span> : null}
                    </div>
                  </div>)}
              </div>))}
          </div>
        )}
      </Card>

      <p className="mt-3 px-1 text-[11.5px] leading-relaxed text-ink-mute">
        Anything marked for a look is still searchable: your StandIn answers from what was read, and says it does not know when the answer is missing. Re-adding the document with a clearer scan is the fix.
      </p>
    </Page>
  );
}
