/** Public-site contact. The founder sets NEXT_PUBLIC_CONTACT_EMAIL; `.example` stands in until then. */
export const CONTACT_EMAIL = process.env.NEXT_PUBLIC_CONTACT_EMAIL || "contatti@forge.example";

/** The main action of the public site: one wording everywhere ("Richiedi un check-up"). */
export const CHECKUP_HREF = `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(
  "Richiesta di check-up finanziario",
)}`;

export const ACCESS_HREF = `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(
  "Accesso anticipato a Forge AI CFO",
)}`;
