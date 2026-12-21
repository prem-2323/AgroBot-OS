import { useEffect, useState } from "react";
import { BotStateSnapshot } from "../types";
import { backendUrl } from "../services/api";

export interface TelemetryPoint {
  time: string;
  cpu: number;
  ram: number;
  temp: number | null;
}
export function useAgroBotSocket() {
  const [state, setState] = useState<BotStateSnapshot | null>(null);
  const [connected, setConnected] = useState(false);
  const [history, setHistory] = useState<TelemetryPoint[]>([]);
  useEffect(() => {
    let disposed = false,
      socket: WebSocket | undefined,
      retry: number | undefined,
      lastSnapshot = 0;
    const connect = () => {
      if (disposed) return;
      const url = new URL(backendUrl() || location.origin);
      url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
      url.pathname = "/ws/telemetry";
      socket = new WebSocket(url.toString());
      socket.onopen = () => {
        lastSnapshot = Date.now();
      };
      socket.onmessage = (event) => {
        if (disposed) return;
        try {
          const snapshot: BotStateSnapshot = JSON.parse(event.data);
          lastSnapshot = Date.now();
          setState(snapshot);
          setConnected(true);
          setHistory((prev) => [
            ...prev.slice(-59),
            {
              time: new Date().toLocaleTimeString(),
              cpu: snapshot.telemetry.cpu_percent,
              ram: snapshot.telemetry.ram_percent,
              temp: snapshot.telemetry.temperature_c,
            },
          ]);
        } catch {
          /* malformed snapshot ignored */
        }
      };
      socket.onerror = () => socket?.close();
      socket.onclose = () => {
        if (disposed) return;
        setConnected(false);
        if (!disposed) retry = window.setTimeout(connect, 1200);
      };
    };
    connect();
    const freshness = window.setInterval(() => {
      if (
        socket?.readyState === WebSocket.OPEN &&
        Date.now() - lastSnapshot > 2000
      ) {
        setConnected(false);
        socket.close();
      }
    }, 500);
    return () => {
      disposed = true;
      socket?.close();
      clearTimeout(retry);
      clearInterval(freshness);
    };
  }, []);
  return { state, connected, history };
}
