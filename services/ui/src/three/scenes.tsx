/** 3D scenes (three.js via React Three Fiber). Loaded lazily by Scene3D, so the bundle for
 * the rest of the app stays small and tests (jsdom, no WebGL) never import three. */
import { Canvas, useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";

const VIOLET = new THREE.Color("#8b7cff");
const CYAN = new THREE.Color("#22d3ee");
const DIM = new THREE.Color("#4a5275");
const GO = new THREE.Color("#34d399");

/* ------------------------------------------------------------------ hero orb */

function Starfield({ count = 900 }: { count?: number }) {
  const ref = useRef<THREE.Points>(null);
  const positions = useMemo(() => {
    const p = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const r = 6 + Math.random() * 14;
      const t = Math.random() * Math.PI * 2;
      const u = Math.acos(2 * Math.random() - 1);
      p[i * 3] = r * Math.sin(u) * Math.cos(t);
      p[i * 3 + 1] = r * Math.sin(u) * Math.sin(t);
      p[i * 3 + 2] = r * Math.cos(u);
    }
    return p;
  }, [count]);
  useFrame((_, dt) => {
    if (ref.current) ref.current.rotation.y += dt * 0.01;
  });
  return (
    <points ref={ref}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
      </bufferGeometry>
      <pointsMaterial size={0.035} color="#a5b4fc" transparent opacity={0.7} sizeAttenuation />
    </points>
  );
}

function Orb() {
  const shell = useRef<THREE.Mesh>(null);
  const core = useRef<THREE.Mesh>(null);
  const group = useRef<THREE.Group>(null);
  const moons = useRef<THREE.Group>(null);
  useFrame(({ clock, pointer }, dt) => {
    const t = clock.getElapsedTime();
    if (shell.current) {
      shell.current.rotation.x += dt * 0.08;
      shell.current.rotation.y += dt * 0.12;
    }
    if (core.current) {
      const s = 1 + Math.sin(t * 1.6) * 0.04;
      core.current.scale.setScalar(s);
    }
    if (moons.current) moons.current.rotation.y = t * 0.35;
    if (group.current) {
      group.current.rotation.y += (pointer.x * 0.4 - group.current.rotation.y) * 0.04;
      group.current.rotation.x += (-pointer.y * 0.25 - group.current.rotation.x) * 0.04;
    }
  });
  const moonAngles = useMemo(() => Array.from({ length: 6 }, (_, i) => (i / 6) * Math.PI * 2), []);
  return (
    <group ref={group}>
      <mesh ref={core}>
        <sphereGeometry args={[0.9, 64, 64]} />
        <meshStandardMaterial
          color="#2a2366"
          emissive={VIOLET}
          emissiveIntensity={0.28}
          roughness={0.35}
          metalness={0.55}
        />
      </mesh>
      <mesh ref={shell}>
        <icosahedronGeometry args={[1.7, 1]} />
        <meshBasicMaterial color={CYAN} wireframe transparent opacity={0.28} />
      </mesh>
      <mesh rotation={[Math.PI / 2.4, 0, 0]}>
        <torusGeometry args={[2.5, 0.006, 8, 160]} />
        <meshBasicMaterial color="#8b7cff" transparent opacity={0.45} />
      </mesh>
      <group ref={moons} rotation={[Math.PI / 2.4, 0, 0]}>
        {moonAngles.map((a) => (
          <mesh key={a} position={[Math.cos(a) * 2.5, Math.sin(a) * 2.5, 0]}>
            <sphereGeometry args={[0.05, 16, 16]} />
            <meshBasicMaterial color={a < Math.PI ? CYAN : VIOLET} />
          </mesh>
        ))}
      </group>
    </group>
  );
}

export function HeroScene() {
  return (
    <Canvas camera={{ position: [0, 0, 7.5], fov: 45 }} dpr={[1, 2]} gl={{ antialias: true, alpha: true }}>
      <ambientLight intensity={0.25} />
      <pointLight position={[5, 3, 5]} intensity={45} color="#a78bfa" />
      <pointLight position={[-2, -3, 4]} intensity={22} color="#22d3ee" />
      <Starfield />
      <group position={[1.45, 0.3, 0]} scale={0.8}>
        <Orb />
      </group>
    </Canvas>
  );
}

/* ------------------------------------------------------------- agent network */

export interface NetworkNode {
  id: string;
  state: "pending" | "active" | "done";
}

function layout(n: number): THREE.Vector3[] {
  // a tilted ring with a little height variation, so it reads as 3D
  return Array.from({ length: n }, (_, i) => {
    const a = (i / n) * Math.PI * 2 - Math.PI / 2;
    return new THREE.Vector3(Math.cos(a) * 2.6, Math.sin(i * 1.7) * 0.45, Math.sin(a) * 2.6);
  });
}

function AgentNode({ position, state }: { position: THREE.Vector3; state: NetworkNode["state"] }) {
  const mesh = useRef<THREE.Mesh>(null);
  const halo = useRef<THREE.Mesh>(null);
  const color = state === "active" ? CYAN : state === "done" ? VIOLET : DIM;
  useFrame(({ clock }) => {
    const t = clock.getElapsedTime();
    if (mesh.current) {
      const s = state === "active" ? 1.25 + Math.sin(t * 5) * 0.12 : state === "done" ? 1 : 0.8;
      mesh.current.scale.lerp(new THREE.Vector3(s, s, s), 0.15);
    }
    if (halo.current) {
      const m = halo.current.material as THREE.MeshBasicMaterial;
      m.opacity = state === "active" ? 0.25 + Math.sin(t * 5) * 0.12 : state === "done" ? 0.12 : 0;
      halo.current.lookAt(0, 0, 10);
    }
  });
  return (
    <group position={position}>
      <mesh ref={mesh}>
        <sphereGeometry args={[0.2, 32, 32]} />
        <meshStandardMaterial
          color={color}
          emissive={color}
          emissiveIntensity={state === "pending" ? 0.45 : 1.4}
          roughness={0.3}
          metalness={0.4}
        />
      </mesh>
      <mesh ref={halo}>
        <circleGeometry args={[0.55, 48]} />
        <meshBasicMaterial color={color} transparent opacity={0} depthWrite={false} />
      </mesh>
    </group>
  );
}

function Link({ to, state }: { to: THREE.Vector3; state: NetworkNode["state"] }) {
  const pulse = useRef<THREE.Mesh>(null);
  const geometry = useMemo(
    () => new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, 0, 0), to]),
    [to],
  );
  const material = useMemo(
    () =>
      new THREE.LineBasicMaterial({
        color: state === "pending" ? DIM : state === "active" ? CYAN : VIOLET,
        transparent: true,
        opacity: state === "pending" ? 0.5 : 0.9,
      }),
    [state],
  );
  const line = useMemo(() => new THREE.Line(geometry, material), [geometry, material]);
  useFrame(({ clock }) => {
    if (!pulse.current) return;
    const k = (clock.getElapsedTime() * 0.9) % 1;
    pulse.current.position.copy(to).multiplyScalar(k);
    pulse.current.visible = state === "active";
  });
  return (
    <>
      <primitive object={line} />
      <mesh ref={pulse}>
        <sphereGeometry args={[0.06, 12, 12]} />
        <meshBasicMaterial color={CYAN} />
      </mesh>
    </>
  );
}

function Network({ nodes, finished }: { nodes: NetworkNode[]; finished: boolean }) {
  const group = useRef<THREE.Group>(null);
  const hub = useRef<THREE.Mesh>(null);
  const positions = useMemo(() => layout(nodes.length), [nodes.length]);
  useFrame(({ clock, pointer }, dt) => {
    if (group.current) {
      group.current.rotation.y += dt * 0.12;
      group.current.rotation.x += (-pointer.y * 0.2 + 0.35 - group.current.rotation.x) * 0.05;
    }
    if (hub.current) hub.current.scale.setScalar(1 + Math.sin(clock.getElapsedTime() * 2) * 0.05);
  });
  return (
    <group ref={group} rotation={[0.35, 0, 0]}>
      <mesh ref={hub}>
        <icosahedronGeometry args={[0.45, 2]} />
        <meshStandardMaterial
          color="#14112e"
          emissive={finished ? GO : VIOLET}
          emissiveIntensity={0.45}
          roughness={0.2}
          metalness={0.7}
          flatShading
        />
      </mesh>
      {nodes.map((n, i) => (
        <group key={n.id}>
          <Link to={positions[i]} state={n.state} />
          <AgentNode position={positions[i]} state={n.state} />
        </group>
      ))}
    </group>
  );
}

export function AgentNetworkScene({ nodes, finished }: { nodes: NetworkNode[]; finished: boolean }) {
  return (
    <Canvas camera={{ position: [0, 2, 6.2], fov: 42 }} dpr={[1, 2]} gl={{ antialias: true, alpha: true }}>
      <ambientLight intensity={0.55} />
      <pointLight position={[0, 4, 4]} intensity={30} color="#a78bfa" />
      <pointLight position={[0, -3, -4]} intensity={18} color="#22d3ee" />
      <Starfield count={400} />
      <Network nodes={nodes} finished={finished} />
    </Canvas>
  );
}
