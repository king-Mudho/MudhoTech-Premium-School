import { MoneyDisplay } from "@/components/shared/money";
import { PrintDocumentHeader } from "@/components/shared/print-document-header";
import type { Receipt } from "@/types/billing";

export function PrintReceipt({ receipt }: { receipt: Receipt }) {
  return <article className="print-region hidden bg-white p-8 text-black print:block">
    <PrintDocumentHeader eyebrow="School payments" title="Payment receipt" number={receipt.number} />
    <div className="mt-6 grid grid-cols-2 gap-6 text-sm">
      <div><p className="text-xs font-bold uppercase tracking-wider text-slate-500">Learner</p><p className="mt-1 font-semibold">{receipt.learner}</p><p>Admission: {receipt.admission_no}</p></div>
      <div><p className="text-xs font-bold uppercase tracking-wider text-slate-500">Payment details</p><p className="mt-1">Received: {receipt.received_on}</p><p>Method: {receipt.method}</p>{receipt.reference ? <p>Reference: {receipt.reference}</p> : null}{receipt.received_by ? <p>Received by: {receipt.received_by}</p> : null}</div>
    </div>
    <div className="mt-6 border-l-4 border-[#0466c1] bg-slate-50 p-4" style={{ printColorAdjust: "exact" }}><p className="text-xs font-bold uppercase tracking-wider text-slate-500">Amount received · base currency</p><p className="mt-1 text-2xl font-bold"><MoneyDisplay amount={receipt.amount} currency="" /></p></div>
    {receipt.tender_currency && receipt.tender_amount ? <p className="mt-3 text-sm">Tendered: {receipt.tender_currency} <MoneyDisplay amount={receipt.tender_amount} currency="" /> · Recorded rate: {receipt.rate_applied}</p> : null}
    <h2 className="mt-7 text-sm font-bold uppercase tracking-wider text-slate-600">Payment allocation</h2>
    <table className="mt-2 w-full text-sm"><thead><tr className="border-b-2 border-slate-300 text-left"><th className="py-2">Invoice</th><th>Term</th><th className="text-right">Allocated</th></tr></thead><tbody>
      {receipt.allocations.map((item, index) => <tr key={`${item.invoice}-${index}`} className="border-b border-slate-200"><td className="py-2">{item.invoice}</td><td>{item.term}</td><td className="text-right"><MoneyDisplay amount={item.amount} currency="" /></td></tr>)}
      {receipt.allocations.length === 0 ? <tr><td colSpan={3} className="py-3 text-slate-500">No invoice allocations recorded.</td></tr> : null}
    </tbody></table>
    <dl className="ml-auto mt-4 max-w-xs space-y-2 text-sm"><div className="flex justify-between gap-4"><dt>Total allocated</dt><dd><MoneyDisplay amount={receipt.allocated} currency="" /></dd></div><div className="flex justify-between gap-4 border-t border-slate-300 pt-2 font-bold"><dt>Unallocated credit</dt><dd><MoneyDisplay amount={receipt.unallocated} currency="" /></dd></div></dl>
  </article>;
}
