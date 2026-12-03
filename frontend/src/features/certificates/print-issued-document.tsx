import type { IssuedDocument } from "@/types/certificates";

export function PrintIssuedDocument({ document }: { document: IssuedDocument }) {
  const card = document.kind === "id_card";
  if (card) {
    const [title, ...fields] = document.rendered_body.split("\n");
    return <article className="print-region id-card-print hidden bg-white text-black print:block">
      <div className="px-3 py-2 text-center text-xs font-bold uppercase tracking-wide text-white" style={{ backgroundColor: document.rendered_design?.header_colour || "#0466c1", printColorAdjust: "exact" }}>{title || document.rendered_design?.template_name || document.template_name}</div>
      <div className="px-3 py-2"><p className="whitespace-pre-wrap break-words text-[10px] leading-snug">{fields.join("\n")}</p>
        <div className="mt-2 flex flex-wrap justify-between gap-x-2 border-t border-slate-300 pt-1 text-[8px]"><span>Issued: {document.issued_on}</span>{document.valid_until ? <span>Valid until: {document.valid_until}</span> : null}<span>Serial: {document.serial}</span></div>
      </div>
    </article>;
  }
  return <article className="print-region hidden bg-white p-10 text-black print:block">
    <div className="border-2 border-[#0466c1] p-2"><div className="border border-slate-300 px-8 py-12 text-center">
      {document.rendered_design?.center_header ? <p className="mb-4 whitespace-pre-wrap break-words text-sm font-semibold">{document.rendered_design.center_header}</p> : null}
      <p className="text-xs font-bold uppercase tracking-[0.25em] text-[#0466c1]">Certificate</p>
      <h1 className="mt-4 text-3xl font-semibold tracking-tight">{document.rendered_design?.template_name || document.template_name}</h1>
      <div className="mx-auto mt-4 w-20 border-t-2 border-[#0466c1]" />
      <p className="my-12 whitespace-pre-wrap break-words text-lg leading-relaxed">{document.rendered_body}</p>
      {document.rendered_design?.center_footer ? <p className="mb-8 whitespace-pre-wrap break-words text-sm">{document.rendered_design.center_footer}</p> : null}
      <div className="flex justify-between gap-4 border-t border-slate-300 pt-4 text-left text-xs"><span>Issued: {document.issued_on}</span><span>Serial: {document.serial}</span></div>
    </div></div>
  </article>;
}
