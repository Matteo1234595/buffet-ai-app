"use client";

import { useRouter } from "next/navigation";
import { logout } from "@/lib/auth";
import { authMode } from "@/lib/config";

export function Shell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  return (
    <>
      <header className="topbar">
        <div className="brand">
          Forge OS<span>AI CFO</span>
        </div>
        <button
          type="button"
          onClick={async () => {
            await logout();
            router.replace("/login");
          }}
        >
          Esci
        </button>
      </header>
      {authMode() === "dev" && (
        <div className="devbanner">
          Ambiente di sviluppo locale: accesso con token di sviluppo, solo dati sintetici
          (FORGE-TEST-).
        </div>
      )}
      <main>{children}</main>
    </>
  );
}
