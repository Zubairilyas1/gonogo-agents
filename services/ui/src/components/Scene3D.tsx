/** Shows a 3D scene when the browser can render WebGL, otherwise a calm gradient fallback.
 * three.js is loaded lazily, and a render error never takes the page down. */
import { Component, lazy, type ReactNode, Suspense } from "react";
import type { NetworkNode } from "../three/scenes";

const HeroScene = lazy(() => import("../three/scenes").then((m) => ({ default: m.HeroScene })));
const AgentNetworkScene = lazy(() =>
  import("../three/scenes").then((m) => ({ default: m.AgentNetworkScene })),
);

export function webglAvailable(): boolean {
  try {
    if (typeof window === "undefined" || typeof window.WebGLRenderingContext === "undefined")
      return false;
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

class Boundary extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

function Glow() {
  return (
    <div
      aria-hidden
      className="h-full w-full rounded-[inherit] bg-[radial-gradient(circle_at_50%_45%,rgb(139_124_255/0.35),transparent_55%),radial-gradient(circle_at_60%_60%,rgb(34_211_238/0.2),transparent_50%)]"
    />
  );
}

export function Hero3D() {
  if (!webglAvailable()) return <Glow />;
  return (
    <Boundary fallback={<Glow />}>
      <Suspense fallback={<Glow />}>
        <HeroScene />
      </Suspense>
    </Boundary>
  );
}

export function AgentNetwork3D({ nodes, finished }: { nodes: NetworkNode[]; finished: boolean }) {
  if (!webglAvailable()) return <Glow />;
  return (
    <Boundary fallback={<Glow />}>
      <Suspense fallback={<Glow />}>
        <AgentNetworkScene nodes={nodes} finished={finished} />
      </Suspense>
    </Boundary>
  );
}
