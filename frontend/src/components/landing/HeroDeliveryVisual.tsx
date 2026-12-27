import React from 'react';
import { motion } from 'framer-motion';
import { Bike, CheckCircle2, Clock, Flame, MapPin, Navigation, Sparkles } from 'lucide-react';

/**
 * High-craft GPU-friendly hero composition featuring a stylized red scooter rider,
 * neon city skyline, glowing motion trails, floating live tracking card, and ETA card.
 * Designed to replace heavy WebGL scenes and avoid WebGL Context Lost errors across GPUs.
 */
export const HeroDeliveryVisual: React.FC = () => {
  return (
    <div className="relative mx-auto flex min-h-[380px] w-full max-w-[560px] items-center justify-center sm:min-h-[450px] lg:min-h-[500px]">
      {/* Ambient layered glow */}
      <div className="pointer-events-none absolute inset-6 rounded-full bg-[radial-gradient(circle_at_55%_50%,rgba(255,48,56,0.34),rgba(255,122,50,0.14)_45%,transparent_72%)] blur-2xl" />

      {/* Main glass stage card */}
      <div className="relative w-full overflow-hidden rounded-[32px] border border-white/10 bg-gradient-to-br from-[#19192A]/95 via-[#131322]/95 to-[#0E0E1A]/95 p-5 shadow-floating sm:p-7">
        {/* Top subtle city skyline + glowing route SVG */}
        <svg
          viewBox="0 0 540 340"
          className="h-auto w-full select-none"
          role="img"
          aria-label="Stylized delivery rider on a red scooter racing through a midnight city"
        >
          <defs>
            <linearGradient id="skyGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#1B1B30" />
              <stop offset="55%" stopColor="#121222" />
              <stop offset="100%" stopColor="#0C0C16" />
            </linearGradient>
            <linearGradient id="scooterGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#FF3038" />
              <stop offset="100%" stopColor="#FF7A32" />
            </linearGradient>
            <linearGradient id="trailGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#FF3038" stopOpacity="0" />
              <stop offset="55%" stopColor="#FF3038" stopOpacity="0.85" />
              <stop offset="100%" stopColor="#FF7A32" stopOpacity="1" />
            </linearGradient>
            <radialGradient id="headlight" cx="0%" cy="50%" r="100%">
              <stop offset="0%" stopColor="#FFB547" stopOpacity="0.65" />
              <stop offset="100%" stopColor="#FF7A32" stopOpacity="0" />
            </radialGradient>
            <filter id="neonBlur" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="5" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Background rounded viewport */}
          <rect x="0" y="0" width="540" height="340" rx="22" fill="url(#skyGrad)" />

          {/* Ambient moon / radar glow */}
          <circle cx="405" cy="92" r="68" fill="#FF3038" opacity="0.12" />
          <circle cx="405" cy="92" r="42" fill="#FF7A32" opacity="0.16" />
          <circle cx="405" cy="92" r="6" fill="#FF7A32" filter="url(#neonBlur)" />

          {/* Midnight City Skyline Silhouette */}
          <g fill="#1E1E32" opacity="0.95">
            <rect x="18" y="132" width="46" height="140" rx="4" />
            <rect x="72" y="96" width="54" height="176" rx="4" />
            <rect x="134" y="150" width="38" height="122" rx="4" />
            <rect x="180" y="114" width="60" height="158" rx="4" />
            <rect x="252" y="82" width="52" height="190" rx="4" />
            <rect x="314" y="128" width="44" height="144" rx="4" />
            <rect x="366" y="102" width="66" height="170" rx="4" />
            <rect x="442" y="136" width="48" height="136" rx="4" />
            <rect x="498" y="112" width="32" height="160" rx="4" />
          </g>

          {/* Glowing City Windows */}
          <g fill="#FF7A32" opacity="0.35">
            <rect x="86" y="114" width="6" height="6" rx="1" />
            <rect x="102" y="114" width="6" height="6" rx="1" />
            <rect x="86" y="132" width="6" height="6" rx="1" />
            <rect x="196" y="134" width="7" height="7" rx="1" />
            <rect x="216" y="134" width="7" height="7" rx="1" />
            <rect x="268" y="104" width="6" height="8" rx="1" />
            <rect x="284" y="120" width="6" height="8" rx="1" />
            <rect x="384" y="124" width="8" height="6" rx="1" />
            <rect x="404" y="144" width="8" height="6" rx="1" />
          </g>

          {/* Elevated Delivery Route Arc */}
          <path
            d="M 55 215 Q 210 60 470 112"
            fill="none"
            stroke="rgba(255,122,50,0.32)"
            strokeWidth="2.5"
            strokeDasharray="6 6"
          />
          <path
            d="M 55 215 Q 210 60 470 112"
            fill="none"
            stroke="url(#trailGrad)"
            strokeWidth="3"
            strokeDasharray="28 92"
            className="animate-trailMove"
            filter="url(#neonBlur)"
          />
          {/* Route endpoints */}
          <circle cx="55" cy="215" r="7" fill="#FF7A32" />
          <circle cx="55" cy="215" r="13" fill="none" stroke="#FF7A32" strokeOpacity="0.4" strokeWidth="2" />
          <circle cx="470" cy="112" r="7" fill="#20D68A" />
          <circle cx="470" cy="112" r="13" fill="none" stroke="#20D68A" strokeOpacity="0.4" strokeWidth="2" />

          {/* Road Surface */}
          <rect x="0" y="266" width="540" height="74" fill="#10101A" />
          <line x1="0" y1="266" x2="540" y2="266" stroke="rgba(255,255,255,0.08)" strokeWidth="1.5" />
          <line x1="0" y1="302" x2="540" y2="302" stroke="rgba(255,255,255,0.08)" strokeWidth="3" strokeDasharray="26 22" />

          {/* Speed Motion Trails behind scooter */}
          <g filter="url(#neonBlur)">
            <path d="M 48 232 L 188 232" stroke="url(#trailGrad)" strokeWidth="5" strokeLinecap="round" />
            <path d="M 76 250 L 178 250" stroke="url(#trailGrad)" strokeWidth="3.5" strokeLinecap="round" />
            <path d="M 102 214 L 184 214" stroke="url(#trailGrad)" strokeWidth="2.5" strokeLinecap="round" opacity="0.8" />
          </g>

          {/* Headlight cone */}
          <polygon points="338,208 465,172 465,248" fill="url(#headlight)" />

          {/* Stylized Red Delivery Scooter & Rider */}
          <g transform="translate(178, 128)">
            {/* Shadow on road */}
            <ellipse cx="96" cy="144" rx="88" ry="11" fill="#000000" opacity="0.55" />

            {/* Thermal food delivery box on back */}
            <rect x="2" y="42" width="56" height="50" rx="10" fill="url(#scooterGrad)" stroke="#F5F5FA" strokeWidth="1.5" strokeOpacity="0.2" />
            <rect x="12" y="54" width="36" height="6" rx="3" fill="#FFFFFF" opacity="0.88" />
            <circle cx="30" cy="74" r="9" fill="#0B0B14" opacity="0.28" />
            <path d="M27 74 L30 70 L33 74 L30 79 Z" fill="#FFFFFF" />

            {/* Rear Wheel */}
            <circle cx="42" cy="126" r="21" fill="#181826" stroke="#2D2D44" strokeWidth="4" />
            <circle cx="42" cy="126" r="9" fill="#FF3038" />
            <circle cx="42" cy="126" r="4" fill="#F5F5FA" />

            {/* Front Wheel */}
            <circle cx="150" cy="126" r="21" fill="#181826" stroke="#2D2D44" strokeWidth="4" />
            <circle cx="150" cy="126" r="9" fill="#FF7A32" />
            <circle cx="150" cy="126" r="4" fill="#F5F5FA" />

            {/* Scooter Body */}
            <path
              d="M 24 108 L 58 88 L 106 88 L 128 54 L 152 60 L 142 98 L 160 116 L 128 118 L 62 118 L 28 118 Z"
              fill="url(#scooterGrad)"
            />
            {/* Footboard / chassis accent */}
            <rect x="64" y="102" width="56" height="10" rx="5" fill="#171725" />
            {/* Headlight lamp */}
            <ellipse cx="157" cy="76" rx="5" ry="7" fill="#FFE8A3" filter="url(#neonBlur)" />

            {/* Rider Legs */}
            <path d="M 86 68 L 108 88 L 104 114" fill="none" stroke="#1E1E32" strokeWidth="14" strokeLinecap="round" strokeLinejoin="round" />

            {/* Rider Jacket Torso */}
            <path d="M 68 38 C 72 24 98 24 106 38 L 100 72 L 66 72 Z" fill="#F5F5FA" />
            <path d="M 74 44 L 96 44 L 94 70 L 70 70 Z" fill="#FF3038" opacity="0.92" />

            {/* Rider Arm gripping handlebar */}
            <path d="M 96 40 L 130 56" fill="none" stroke="#F5F5FA" strokeWidth="11" strokeLinecap="round" />
            {/* Handlebar */}
            <line x1="126" y1="54" x2="146" y2="50" stroke="#A5A5B8" strokeWidth="5" strokeLinecap="round" />

            {/* Rider Helmet */}
            <circle cx="90" cy="14" r="19" fill="url(#scooterGrad)" />
            <path d="M 93 6 C 106 6 111 16 107 23 L 94 22 C 92 17 92 10 93 6 Z" fill="#0B0B14" />
            <path d="M 96 9 L 105 11" stroke="#FFFFFF" strokeWidth="2.5" strokeLinecap="round" opacity="0.7" />
          </g>
        </svg>

        {/* Bottom live telemetry bar inside visual */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/10 bg-[#11111D]/90 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span className="flex h-2.5 w-2.5 rounded-full bg-mint shadow-[0_0_10px_#20D68A]" />
            <span className="text-xs font-semibold text-ink">Sample Live Dispatch View</span>
          </div>
          <span className="rounded-full bg-elevated px-2.5 py-0.5 text-[11px] font-medium text-ink-muted">
            Demo Preview • WebSocket Ready
          </span>
        </div>
      </div>

      {/* Floating Card 1 — Live Tracking (Top-Left) */}
      <motion.div
        initial={{ opacity: 0, x: -20 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ delay: 0.25, duration: 0.6 }}
        className="glass-panel animate-floatSlow absolute -left-2 top-5 hidden rounded-2xl p-3.5 shadow-floating sm:block sm:-left-6"
      >
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-tomato-soft text-tomato">
            <Navigation className="h-4 w-4" />
          </div>
          <div>
            <p className="text-[11px] font-bold text-ink">Live Tracking</p>
            <p className="text-[10px] text-mint">● GPS active • 5s sync</p>
          </div>
        </div>
        <div className="mt-2.5 h-1.5 w-40 overflow-hidden rounded-full bg-white/10">
          <div className="h-full w-3/4 rounded-full cta-gradient" />
        </div>
      </motion.div>

      {/* Floating Card 2 — Rider ETA (Bottom-Right) */}
      <motion.div
        initial={{ opacity: 0, x: 20 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ delay: 0.35, duration: 0.6 }}
        className="glass-panel animate-floatAlt absolute -bottom-3 right-2 hidden rounded-2xl p-3.5 shadow-floating sm:block sm:-right-4"
      >
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl cta-gradient text-white shadow-glow">
            <Clock className="h-5 w-5" />
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-wider text-ink-muted">Est. Arrival (Demo)</p>
            <p className="text-lg font-extrabold leading-tight text-ink">12 min</p>
          </div>
        </div>
      </motion.div>

      {/* Floating Pill — Dispatch Verified (Top-Right) */}
      <motion.div
        initial={{ opacity: 0, y: -14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.45, duration: 0.6 }}
        className="glass-panel absolute -right-1 top-14 hidden items-center gap-1.5 rounded-full px-3 py-1.5 text-[11px] font-semibold text-ink shadow-floating md:flex"
      >
        <CheckCircle2 className="h-3.5 w-3.5 text-mint" />
        Nearest Rider Locked
      </motion.div>

      {/* Floating Food Badge (Bottom-Left) */}
      <motion.div
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.5, duration: 0.6 }}
        className="glass-panel absolute bottom-8 -left-3 hidden items-center gap-2 rounded-2xl px-3.5 py-2 shadow-floating md:flex"
      >
        <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#FFB547]/15 text-[#FFB547]">
          <Sparkles className="h-3.5 w-3.5" />
        </span>
        <div>
          <p className="text-[11px] font-bold text-ink">AI Support</p>
          <p className="text-[10px] text-ink-muted">Tool-grounded</p>
        </div>
      </motion.div>

      {/* Mobile compact badges */}
      <div className="sr-only">
        <Bike />
        <Flame />
        <MapPin />
      </div>
    </div>
  );
};

export default HeroDeliveryVisual;
