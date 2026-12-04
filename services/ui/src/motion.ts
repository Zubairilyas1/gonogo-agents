import type { Transition, Variants } from "motion/react";

/** Crisp Apple-style spring: zero overshoot bounce, immediate tactile response. */
export const TACTILE_SPRING: Transition = {
  type: "spring",
  stiffness: 420,
  damping: 36,
  mass: 0.8,
};

/** Fluid layout spring for accordions, drawers, and floating docks. */
export const FLUID_SPRING: Transition = {
  type: "spring",
  stiffness: 320,
  damping: 32,
};

/** Quiet presence spring for page cross-fades and modal sheets. */
export const QUIET_SPRING: Transition = {
  type: "spring",
  stiffness: 360,
  damping: 34,
};

export const BAR_SPRING: Transition = {
  type: "spring",
  stiffness: 220,
  damping: 28,
};

export const pageVariants: Variants = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0, transition: QUIET_SPRING },
  exit: { opacity: 0, y: -6, transition: { duration: 0.14 } },
};

export const staggerListVariants: Variants = {
  initial: {},
  animate: {
    transition: {
      staggerChildren: 0.045,
    },
  },
};

export const staggerItemVariants: Variants = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0, transition: QUIET_SPRING },
};

export const modalSheetVariants: Variants = {
  initial: { opacity: 0, scale: 0.96, y: 10 },
  animate: { opacity: 1, scale: 1, y: 0, transition: QUIET_SPRING },
  exit: { opacity: 0, scale: 0.97, y: 6, transition: { duration: 0.14 } },
};

export const drawerVariants: Variants = {
  initial: { opacity: 0, y: -4 },
  animate: { opacity: 1, y: 0, transition: FLUID_SPRING },
  exit: { opacity: 0, y: -4, transition: { duration: 0.12 } },
};

export const dockVariants: Variants = {
  initial: { opacity: 0, y: 20 },
  animate: { opacity: 1, y: 0, transition: FLUID_SPRING },
  exit: { opacity: 0, y: 16, transition: { duration: 0.14 } },
};
