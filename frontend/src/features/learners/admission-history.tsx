import type { AdmissionApplication } from "@/types/learners";

type Event = AdmissionApplication["events"][number];

function label(value: string) {
  return value.replaceAll("_", " ").replace(/^./, (character) => character.toUpperCase());
}

function text(value: unknown): string {
  if (value === null || value === undefined || value === "") return "Not recorded";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "string" || typeof value === "number") return String(value);
  if (Array.isArray(value)) return value.map(text).join(", ");
  if (typeof value === "object") return Object.entries(value).map(([key, item]) => `${label(key)}: ${text(item)}`).join(" · ");
  return "Not recorded";
}

function records(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.filter((item): item is Record<string, unknown> => item !== null && typeof item === "object" && !Array.isArray(item)) : [];
}

export function AdmissionHistory({ events }: { events: Event[] }) {
  return <details className="rounded-md border p-3">
    <summary className="cursor-pointer font-medium">Application history ({events.length})</summary>
    {!events.length ? <p className="mt-2 text-muted-foreground">No history has been recorded.</p> : <ol className="mt-3 space-y-3">
      {events.map((event, index) => {
        const changes = event.details.changes;
        const changedFields = changes && typeof changes === "object" && !Array.isArray(changes) ? Object.entries(changes) : [];
        const contacts = records(event.details.previous_contacts);
        const consents = records(event.details.previous_consents);
        const date = new Date(event.occurred_at);
        return <li key={`${event.occurred_at}-${index}`} className="border-l-2 border-primary/40 pl-3">
          <p className="font-medium">{label(event.action)} <span className="font-normal text-muted-foreground">· {Number.isNaN(date.getTime()) ? event.occurred_at : date.toLocaleString()} · {event.actor === null ? "Staff member unavailable" : `Staff #${event.actor}`}</span></p>
          {event.note && <p className="mt-1 whitespace-pre-wrap">{event.note}</p>}
          {changedFields.length > 0 && <dl className="mt-2 space-y-1">{changedFields.map(([field, change]) => {
            const values = change && typeof change === "object" && !Array.isArray(change) ? change as Record<string, unknown> : {};
            return <div key={field}><dt className="font-medium">{label(field)}</dt><dd className="break-words text-muted-foreground">{text(values.before)} → {text(values.after)}</dd></div>;
          })}</dl>}
          {Array.isArray(event.details.previous_contacts) && <div className="mt-2"><p className="font-medium">Previous emergency contacts</p>{contacts.length ? <ul className="list-disc pl-5">{contacts.map((contact, i) => <li key={i} className="break-words text-muted-foreground">{text(contact)}</li>)}</ul> : <p className="text-muted-foreground">None recorded.</p>}</div>}
          {Array.isArray(event.details.previous_consents) && <div className="mt-2"><p className="font-medium">Previous consent records</p>{consents.length ? <ul className="list-disc pl-5">{consents.map((consent, i) => <li key={i} className="break-words text-muted-foreground">{text(consent)}</li>)}</ul> : <p className="text-muted-foreground">None recorded.</p>}</div>}
        </li>;
      })}
    </ol>}
  </details>;
}
