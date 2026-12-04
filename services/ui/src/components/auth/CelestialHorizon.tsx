import { motion, type MotionValue, useReducedMotion, useTransform } from "motion/react";
import type { Theme } from "../../theme";

interface Props {
  theme: Theme;
  focused: boolean;
  mouseX: MotionValue<number>;
  mouseY: MotionValue<number>;
}

/**
 * Celestial Horizon — Photorealistic Apple-wallpaper backdrop:
 * - Dark: Starry alpine astronomical twilight with a distant burnt-copper sun in the valley.
 * - Light: Golden-hour alpine dawn with misty layered mountain ridges and soft morning sun.
 * Includes smooth cursor parallax, gentle focus breathing, subtle night shooting star, and
 * a cinematic Dark ↔ Light cross-fade.
 */
export function CelestialHorizon({ theme, focused, mouseX, mouseY }: Props) {
  const reduce = useReducedMotion();
  const isDark = theme === "dark";

  const px = useTransform(mouseX, [-0.5, 0.5], [14, -14]);
  const py = useTransform(mouseY, [-0.5, 0.5], [10, -10]);

  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[var(--bg-canvas)]">
      {/* Parallax Wallpaper Stage */}
      <motion.div
        style={reduce ? undefined : { x: px, y: py }}
        animate={reduce ? undefined : { scale: focused ? 1.035 : 1.015 }}
        transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
        className="absolute inset-[-24px]"
      >
        {/* Dark Mode: Photorealistic Alpine Twilight with Distant Copper Sun */}
        <motion.img
          src="/auth-night.jpg"
          alt=""
          decoding="async"
          initial={false}
          animate={{
            opacity: isDark ? 1 : 0,
            scale: isDark ? 1 : 1.03,
          }}
          transition={{ duration: 0.75, ease: [0.22, 1, 0.36, 1] }}
          className="absolute inset-0 h-full w-full object-cover object-center select-none"
        />

        {/* Light Mode: Photorealistic Golden-Hour Alpine Dawn */}
        <motion.img
          src="/auth-dawn.jpg"
          alt=""
          decoding="async"
          initial={false}
          animate={{
            opacity: isDark ? 0 : 1,
            scale: isDark ? 1.03 : 1,
          }}
          transition={{ duration: 0.75, ease: [0.22, 1, 0.36, 1] }}
          className="absolute inset-0 h-full w-full object-cover object-center select-none"
        />
      </motion.div>

      {/* Delicate Shooting Star over Dark Night Sky */}
      {isDark && !reduce && (
        <svg
          viewBox="0 0 1440 900"
          preserveAspectRatio="xMidYMin slice"
          className="absolute inset-0 h-full w-full"
          fill="none"
        >
          <defs>
            <linearGradient id="shooting-star-grad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="0" />
              <stop offset="70%" stopColor="#ffe5c4" stopOpacity="0.65" />
              <stop offset="100%" stopColor="#ffffff" stopOpacity="0.95" />
            </linearGradient>
          </defs>
          <motion.line
            x1="0"
            y1="0"
            x2="110"
            y2="38"
            stroke="url(#shooting-star-grad)"
            strokeWidth="1.4"
            strokeLinecap="round"
            initial={{ x: 180, y: 80, opacity: 0 }}
            animate={{ x: [180, 560], y: [80, 210], opacity: [0, 0.9, 0] }}
            transition={{ duration: 1.1, repeat: Infinity, repeatDelay: 9.5, ease: "easeOut" }}
          />
        </svg>
      )}

      {/* Subtle atmospheric vignette for razor-sharp UI legibility */}
      <div
        className="absolute inset-0 transition-opacity duration-700"
        style={{
          background: isDark
            ? "radial-gradient(circle at 50% 48%, rgb(5 6 10 / 0.12) 0%, rgb(5 6 10 / 0.48) 100%)"
            : "radial-gradient(circle at 50% 48%, rgb(255 255 255 / 0.08) 0%, rgb(20 26 36 / 0.16) 100%)",
        }}
      />
      {/* Gentle top gradient scrim so the header logo & theme toggle stay crisp */}
      <div
        className="absolute inset-x-0 top-0 h-28 transition-opacity duration-700"
        style={{
          background: isDark
            ? "linear-gradient(180deg, rgb(4 6 11 / 0.55) 0%, transparent 100%)"
            : "linear-gradient(180deg, rgb(245 244 240 / 0.55) 0%, transparent 100%)",
        }}
      />
    </div>
  );
}
