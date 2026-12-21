import { useCallback, useEffect, useRef, useState } from "react";
import { BotStateSnapshot, TelemetryState } from "../types";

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
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    let closed = false;
    let retryTimer: number | undefined;

    const connect = () => {
      if (closed) return;
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const ws = new WebSocket(`${proto}//${window.location.host}/ws/telemetry`);
      wsRef.current = ws;

      ws.onopen = () => setConnected(true);
      ws.onclose = () => {
        setConnected(false);
        if (!closed) {
          retryTimer = window.setTimeout(connect, 1500);
        }
      };
      ws.onerror = () => ws.close();
      ws.onmessage = (evt) => {
        try {
          const data: BotStateSnapshot = JSON.parse(evt.data);
          setState(data);
          const t: TelemetryState = data.telemetry;
          const nowLabel = new Date().toLocaleTimeString([], {
            hour12: false,
            minute: "2-digit",
            second: "2-digit",
          });
          setHistory((prev) => [
            ...prev.slice(-49),
            { time: nowLabel, cpu: t.cpu_percent, ram: t.ram_percent, temp: t.temperature_c },
          ]);
        } catch {
          // ignore malformed frame
        }
      };
    };

    connect();
    return () => {
      closed = true;
      if (retryTimer) clearTimeout(retryTimer);
      wsRef.current?.close();
    };
  }, []);

  const sendMove = useCallback((left: number, right: number) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ action: "move", left, right }));
    }
  }, []);

  const sendStop = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ action: "stop" }));
    }
  }, []);

  const sendEstop = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ action: "estop" }));
    }
  }, []);

  return { state, connected, history, sendMove, sendStop, sendEstop };
}
