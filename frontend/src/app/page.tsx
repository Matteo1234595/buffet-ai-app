"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { getAccessToken } from "@/lib/auth";

export default function Home() {
  const router = useRouter();
  useEffect(() => {
    void getAccessToken().then((token) => router.replace(token ? "/tenants" : "/login"));
  }, [router]);
  return null;
}
