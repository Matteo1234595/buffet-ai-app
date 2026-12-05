"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { completeOidcLogin } from "@/lib/auth";

export default function OidcCallback() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    completeOidcLogin()
      .then(() => router.replace("/tenants"))
      .catch(() => setError("Accesso non completato. Riprova."));
  }, [router]);
  return <main>{error ? <p className="error">{error}</p> : <p>Accesso in corso…</p>}</main>;
}
