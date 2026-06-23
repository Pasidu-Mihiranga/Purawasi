import { useEffect, useState } from "react";

/**
 * Low-bandwidth auto-detection (plan-improvements W10).
 *
 * Observes the Network Information API (effectiveType / downlink / saveData) and
 * auto-enables low-data mode on weak connections (2g/slow-3g, <1Mbps, or the OS
 * data-saver). The user can still override manually; a manual choice sticks.
 */
interface NetworkInformation extends EventTarget {
  effectiveType?: string;
  downlink?: number;
  saveData?: boolean;
}

function readConnection(): NetworkInformation | undefined {
  const nav = navigator as Navigator & { connection?: NetworkInformation };
  return nav.connection;
}

function shouldThrottle(c?: NetworkInformation): boolean {
  if (!c) return false;
  if (c.saveData) return true;
  if (c.effectiveType && /(^|[^0-9])(2g|slow-2g|slow-3g)/.test(c.effectiveType)) return true;
  if (typeof c.downlink === "number" && c.downlink > 0 && c.downlink < 1) return true;
  return false;
}

export function useAutoBandwidth() {
  const stored = localStorage.getItem("purawasi_lowbw");
  const [manual, setManualState] = useState<boolean | null>(
    stored === null ? null : stored === "1",
  );
  const [autoValue, setAutoValue] = useState<boolean>(() => shouldThrottle(readConnection()));

  useEffect(() => {
    const c = readConnection();
    if (!c) return;
    const update = () => setAutoValue(shouldThrottle(c));
    update();
    c.addEventListener("change", update);
    return () => c.removeEventListener("change", update);
  }, []);

  const lowBandwidth = manual ?? autoValue;
  const auto = manual === null;

  function setManual(value: boolean) {
    setManualState(value);
    localStorage.setItem("purawasi_lowbw", value ? "1" : "0");
  }

  return { lowBandwidth, auto, setManual };
}
