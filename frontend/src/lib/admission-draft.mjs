/** Prepare optional draft details without inventing an acknowledgement. */
export function admissionDraftParts({ contact, relationship, phone, guardian, version, consent }) {
  const fields = [contact.trim(), relationship.trim(), phone.trim()];
  const contactStarted = fields.some(Boolean);
  const contactComplete = !contactStarted || fields.every(Boolean);
  const consentStarted = Boolean(guardian || version.trim() || consent);
  const guardianId = /^\d+$/.test(guardian) ? Number(guardian) : 0;
  const consentComplete = !consentStarted || (guardianId > 0 && Boolean(version.trim()) && consent);
  return {
    valid: contactComplete && consentComplete,
    contacts: contactStarted && contactComplete
      ? [{ full_name: fields[0], relationship: fields[1], phone: fields[2], priority: 1 }]
      : [],
    consents: consentStarted && consentComplete
      ? ["enrolment", "rules", "privacy"].map((kind) => ({ guardian: guardianId, kind, granted: true, version: version.trim() }))
      : [],
  };
}
