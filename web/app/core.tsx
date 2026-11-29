"use client";

import { Canvas, useFrame } from "@react-three/fiber";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";

function Construct({ active, journey }: { active: boolean; journey?: { current: number } }) {
  const group = useRef<THREE.Group>(null);
  const shell = useRef<THREE.Mesh>(null);
  const uniforms = useMemo(() => ({ uTime: { value: 0 }, uIntensity: { value: 0 } }), []);
  const stars = useMemo(() => {
    const positions: number[] = [];
    for (let n = 0; n < 320; n++) {
      const a = n * 2.39996;
      const y = 1 - (2 * n + 1) / 320;
      const r = Math.sqrt(1 - y * y);
      const distance = 1.62 + (Math.sin(n * 22.7) * 0.5 + 0.5) * 1.96;
      positions.push(Math.sin(a) * r * distance, y * distance * 0.65, Math.cos(a) * r * distance);
    }
    return new Float32Array(positions);
  }, []);
  useFrame(({ camera, clock, pointer }, dt) => {
    uniforms.uTime.value = clock.elapsedTime;
    uniforms.uIntensity.value = THREE.MathUtils.damp(uniforms.uIntensity.value, active ? 1 : 0, 3, dt);
    if (group.current) {
      group.current.rotation.x = THREE.MathUtils.damp(group.current.rotation.x, pointer.y * 0.24 + 0.14, 3, dt);
      group.current.rotation.y += dt * (active ? 0.30 : 0.13);
    }
    if (shell.current) shell.current.rotation.z -= dt * 0.11;
    if (journey) {
      const progress = journey.current;
      camera.position.set(1.2 * Math.sin(progress * Math.PI), 0.38 * Math.sin(progress * 2.9), 6.1 - 2.65 * progress);
      camera.lookAt(0, 0, 0);
    }
  });
  return <group ref={group} position={[0, 0.08, 0]}>
    <mesh ref={shell}>
      <icosahedronGeometry args={[0.89, 5]} />
      <shaderMaterial uniforms={uniforms}
        vertexShader={`
          varying vec3 vNorm; varying vec3 vView; varying vec3 vPos;
          uniform float uTime; uniform float uIntensity;
          void main() {
            vPos=position;
            float ripple=sin(position.y*12.+uTime*.7)*cos(position.x*8.-uTime*.55);
            vec3 p=position+normal*ripple*(.026+uIntensity*.042);
            vec4 view=modelViewMatrix*vec4(p,1.);
            vNorm=normalize(normalMatrix*normal); vView=normalize(-view.xyz);
            gl_Position=projectionMatrix*view;
          }`}
        fragmentShader={`
          varying vec3 vNorm; varying vec3 vView; varying vec3 vPos;
          uniform float uTime; uniform float uIntensity;
          void main() {
            float rim=pow(1.-abs(dot(vNorm,vView)),2.3);
            float flow=sin(vPos.x*9.+sin(vPos.y*7.+uTime)*2.3+vPos.z*6.+uTime*.6);
            float filaments=smoothstep(.78,.98,flow);
            float bands=.5+.5*sin(20.*length(vPos.xy-vec2(-.2,.2))+uTime*.75);
            vec3 col=mix(vec3(.13,.08,.31),vec3(.36,.19,.88),filaments*.52+bands*.20);
            col+=vec3(.60,.42,1.)*rim*(.74+uIntensity*.28)+vec3(.20,.32,.60)*filaments*.44;
            gl_FragColor=vec4(col,1.);
          }`} />
    </mesh>
    <mesh rotation={[0.45, 0.25, 0.30]}><icosahedronGeometry args={[0.99, 1]} /><meshBasicMaterial color="#ad90ff" transparent opacity={0.17} wireframe /></mesh>
    {[{ a: [1.05, 0.13, -0.24], r: 1.28 }, { a: [1.5, 0.78, 0.37], r: 1.46 }, { a: [0.52, -0.75, 0.20], r: 1.68 }, { a: [1.52, -0.24, 0.3], r: 2.05 }].map(({ a, r }, i) =>
      <group key={r} rotation={a as [number, number, number]}>
        <mesh><torusGeometry args={[r, i === 0 ? 0.006 : 0.004, 5, 100]} /><meshBasicMaterial color={i === 0 ? "#c0acff" : "#7c67e8"} transparent opacity={i === 0 ? 0.8 : 0.43} /></mesh>
        <mesh position={[Math.cos(i + 1) * r, Math.sin(i + 1) * r, 0]}><sphereGeometry args={[0.038, 9, 9]} /><meshBasicMaterial color="#ddd2ff" /></mesh>
      </group>
    )}
    <points><bufferGeometry><bufferAttribute attach="attributes-position" args={[stars, 3]} /></bufferGeometry><pointsMaterial color="#b2a0fa" size={0.025} transparent opacity={0.76} sizeAttenuation depthWrite={false} /></points>
  </group>;
}

export default function Core({ active = false, staticMode = false, journey }: { active?: boolean; staticMode?: boolean; journey?: { current: number } }) {
  const [webgl, setWebgl] = useState(false);
  const [visible, setVisible] = useState(true);
  const element = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    function check() {
      if (reduced.matches || staticMode) { setWebgl(false); return; }
      const gl = document.createElement("canvas").getContext("webgl2");
      setWebgl(Boolean(gl));
      gl?.getExtension("WEBGL_lose_context")?.loseContext();
    }
    check();
    reduced.addEventListener("change", check);
    return () => reduced.removeEventListener("change", check);
  }, [staticMode]);
  useEffect(() => {
    if (!element.current) return;
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { rootMargin: "90px" });
    observer.observe(element.current);
    return () => observer.disconnect();
  }, []);
  return <div className="core-art" aria-hidden="true" ref={element}>
    <div className="core-grid" /><div className="core-glow" />
    <div className={webgl ? "core-render" : "core-fallback"}>
      {webgl && <Suspense fallback={null}><Canvas frameloop={visible ? "always" : "never"} dpr={[1, 1.4]} camera={{ fov: 42, position: [0, 0, 6.1] }} gl={{ alpha: true, antialias: true, powerPreference: "low-power" }} fallback={<div className="core-fallback" />}>
        <Construct active={active} journey={journey} />
      </Canvas></Suspense>}
    </div>
  </div>;
}
