"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { logout } from "@/lib/auth";
import { authMode } from "@/lib/config";

export function Shell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  return (
    <>
      <header className="topbar">
        <Link href="/tenants" className="brand">
          Forge OS<span>AI CFO</span>
        </Link>
        <button
          type="button"
          className="ghost logout"
          onClick={async () => {
            await logout();
            router.replace("/login");
          }}
        >
          Esci
        </button>
      </header>
      {authMode() === "dev" && (
        <div className="devbanner" role="note">
          Ambiente di sviluppo locale: accesso con token di sviluppo, solo dati sintetici
          (FORGE-TEST-).
        </div>
      )}
      <main>{children}</main>
    </>
  );
}
