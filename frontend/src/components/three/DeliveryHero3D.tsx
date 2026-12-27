import React, { useMemo, useRef, useState, useEffect } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { Float, MeshDistortMaterial, OrbitControls, RoundedBox } from '@react-three/drei';
import * as THREE from 'three';

function DeliveryCoreScene() {
  const boxRef = useRef<THREE.Group>(null);
  const ringRef = useRef<THREE.Mesh>(null);
  const courierRef = useRef<THREE.Mesh>(null);

  const routeCurve = useMemo(() => {
    return new THREE.CatmullRomCurve3([
      new THREE.Vector3(-2.3, -0.6, 0.8),
      new THREE.Vector3(-0.9, 0.9, 0.2),
      new THREE.Vector3(0.9, 0.7, -0.3),
      new THREE.Vector3(2.3, -0.5, -0.7),
    ]);
  }, []);

  const routeGeo = useMemo(() => new THREE.TubeGeometry(routeCurve, 48, 0.045, 12, false), [routeCurve]);

  useFrame((state, delta) => {
    const t = state.clock.getElapsedTime();
    if (boxRef.current) {
      boxRef.current.rotation.y += delta * 0.45;
      boxRef.current.rotation.x = Math.sin(t * 0.7) * 0.1;
    }
    if (ringRef.current) {
      ringRef.current.rotation.z = t * 0.35;
    }
    if (courierRef.current) {
      const pos = routeCurve.getPointAt((t * 0.18) % 1);
      courierRef.current.position.copy(pos);
    }
  });

  return (
    <>
      <ambientLight intensity={0.7} />
      <directionalLight position={[5, 6, 5]} intensity={1.8} color="#fff7ed" />
      <pointLight position={[-4, 2, 3]} intensity={1.2} color="#F04438" />
      <pointLight position={[4, -2, -2]} intensity={0.8} color="#FF8A3D" />

      <Float speed={2} rotationIntensity={0.25} floatIntensity={0.7}>
        <group ref={boxRef}>
          {/* Stylized insulated delivery box */}
          <RoundedBox args={[1.65, 1.35, 1.65]} radius={0.18} smoothness={4}>
            <meshStandardMaterial color="#F04438" roughness={0.25} metalness={0.15} />
          </RoundedBox>
          {/* Warm cream lid stripe */}
          <RoundedBox args={[1.72, 0.24, 1.72]} radius={0.08} smoothness={3} position={[0, 0.38, 0]}>
            <meshStandardMaterial color="#FFF8F2" roughness={0.35} metalness={0.05} />
          </RoundedBox>
          {/* Top badge */}
          <mesh position={[0, 0.72, 0]} rotation={[-Math.PI / 2, 0, 0]}>
            <cylinderGeometry args={[0.38, 0.38, 0.1, 32]} />
            <meshStandardMaterial color="#FF8A3D" roughness={0.25} metalness={0.3} />
          </mesh>
        </group>
      </Float>

      {/* Orbiting dispatch radar ring */}
      <mesh ref={ringRef} rotation={[Math.PI / 2.2, 0, 0]} position={[0, -0.1, 0]}>
        <torusGeometry args={[2.35, 0.035, 16, 80]} />
        <meshStandardMaterial color="#FF8A3D" emissive="#F04438" emissiveIntensity={0.5} />
      </mesh>

      {/* Live delivery route tube */}
      <mesh geometry={routeGeo}>
        <meshStandardMaterial color="#FFF8F2" emissive="#FF8A3D" emissiveIntensity={0.35} roughness={0.2} />
      </mesh>

      {/* Moving courier beacon sphere */}
      <mesh ref={courierRef}>
        <sphereGeometry args={[0.17, 24, 24]} />
        <MeshDistortMaterial color="#16A34A" emissive="#16A34A" emissiveIntensity={0.6} speed={3} distort={0.2} />
      </mesh>

      {/* Pickup & destination pins */}
      <mesh position={[-2.3, -0.6, 0.8]}>
        <sphereGeometry args={[0.19, 20, 20]} />
        <meshStandardMaterial color="#FF8A3D" emissive="#FF8A3D" emissiveIntensity={0.4} />
      </mesh>
      <mesh position={[2.3, -0.5, -0.7]}>
        <sphereGeometry args={[0.19, 20, 20]} />
        <meshStandardMaterial color="#3B82F6" emissive="#3B82F6" emissiveIntensity={0.4} />
      </mesh>

      <OrbitControls enableZoom={false} enablePan={false} autoRotate={false} />
    </>
  );
}

const StaticFallback: React.FC = () => (
  <div className="flex h-full w-full items-center justify-center">
    <div className="relative flex h-64 w-64 items-center justify-center rounded-full bg-gradient-to-br from-tomato/30 via-tomato-orange/20 to-transparent blur-[1px]">
      <div className="flex h-40 w-40 flex-col items-center justify-center rounded-3xl bg-gradient-to-br from-tomato to-tomato-orange shadow-glow">
        <span className="text-4xl">📦</span>
        <span className="mt-2 text-xs font-bold uppercase tracking-widest text-white">Live Dispatch</span>
      </div>
      <span className="absolute -left-2 bottom-8 h-4 w-4 rounded-full bg-amber-400 shadow-lg" />
      <span className="absolute -right-2 top-8 h-4 w-4 rounded-full bg-emerald-400 shadow-lg" />
    </div>
  </div>
);

export const DeliveryHero3D: React.FC = () => {
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    setReducedMotion(mq.matches);
    const handler = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq.addEventListener('change', handler);
    return () => mq.removeEventListener('change', handler);
  }, []);

  if (reducedMotion) {
    return <StaticFallback />;
  }

  return (
    <div className="h-[340px] w-full sm:h-[420px] lg:h-[480px]" aria-label="Interactive 3D delivery route illustration">
      <Canvas
        dpr={[1, 1.75]}
        camera={{ position: [0, 1.2, 6.2], fov: 42 }}
        gl={{ antialias: true, powerPreference: 'low-power' }}
      >
        <DeliveryCoreScene />
      </Canvas>
    </div>
  );
};

export default DeliveryHero3D;
