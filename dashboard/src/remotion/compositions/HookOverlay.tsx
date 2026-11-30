import React from "react";
import {
  AbsoluteFill,
  Sequence,
  useCurrentFrame,
  useVideoConfig,
  spring,
  interpolate,
  staticFile,
} from "remotion";
import type { HookConfig, HookTextLook } from "../lib/types";
import {
  notoSerifFontFace,
  montserratFontFace,
  antonFontFace,
  HOOK_FONTS,
} from "../lib/fonts";

interface HookOverlayProps {
  config: HookConfig;
}

const SIZE_SCALE: Record<string, number> = {
  S: 0.8,
  M: 1.0,
  L: 1.3,
};

// Percentages must match hooks.py's overlay_y math (top 20% / bottom 70%),
// or the preview drifts from what the server path renders.
const POSITION_STYLE: Record<string, React.CSSProperties> = {
  top: { top: "20%", bottom: "auto" },
  center: { top: "50%", bottom: "auto", transform: "translateY(-50%)" },
  bottom: { top: "70%", bottom: "auto" },
};

// Must mirror hooks.py HOOK_STYLES (the server-side FFmpeg fallback).
interface HookLook {
  box: string | null;
  text: string;
  outlinePx: number;
  shadow: boolean;
  /** One rounded box per line (hooks.py _draw_pills) instead of one card. */
  pills?: boolean;
}

// The text looks' extra typefaces (hooks.HOOK_FONTS), all bundled.
const extraFontFaces = [
  ["Bangers-Regular", "Bangers-Regular.ttf", 400],
  ["BebasNeue-Regular", "BebasNeue-Regular.ttf", 400],
  ["Poppins-SemiBold", "Poppins-SemiBold.ttf", 600],
]
  .map(
    ([family, file, weight]) =>
      `@font-face{font-family:'${family}';src:url('${staticFile(`fonts/${file}`)}') format('truetype');font-weight:${weight};}`,
  )
  .join("");

/** Where a hook sits: a name, or its middle at a percent of the height. */
function positionFor(position: HookConfig["position"]): React.CSSProperties {
  const n = Number(position);
  if (position !== "" && position !== null && Number.isFinite(n)) {
    return { top: `${n}%`, bottom: "auto", transform: "translateY(-50%)" };
  }
  return POSITION_STYLE[position as string] ?? POSITION_STYLE.top;
}

// The box-less text looks (caption, bold, mrbeast, neon, clean, yellow_text)
// arrive resolved in config.look (lib/hookStyles), drawn by TextLook below.
const HOOK_LOOKS: Record<string, HookLook> = {
  pill: { box: "rgba(255, 255, 255, 0.98)", text: "#000000", outlinePx: 0, shadow: false, pills: true },
  classic: { box: "rgba(255, 255, 255, 0.94)", text: "#000000", outlinePx: 0, shadow: true },
  dark: { box: "rgba(18, 18, 20, 0.92)", text: "#FFFFFF", outlinePx: 0, shadow: true },
  yellow: { box: "rgba(255, 214, 0, 0.96)", text: "#000000", outlinePx: 0, shadow: true },
  red: { box: "rgba(220, 38, 38, 0.96)", text: "#FFFFFF", outlinePx: 0, shadow: true },
  outline: { box: null, text: "#FFFFFF", outlinePx: 8, shadow: false },
  outline_yellow: { box: null, text: "#FFD600", outlinePx: 8, shadow: false },
};

export const HookOverlay: React.FC<HookOverlayProps> = ({ config }) => {
  const { fps } = useVideoConfig();
  const displayFrames = Math.round(config.displayDurationSec * fps);

  return (
    <AbsoluteFill>
      <style>{notoSerifFontFace + montserratFontFace + antonFontFace + extraFontFaces}</style>
      <Sequence from={0} durationInFrames={displayFrames} layout="none">
        <HookBox config={config} displayFrames={displayFrames} />
      </Sequence>
    </AbsoluteFill>
  );
};

interface HookBoxProps {
  config: HookConfig;
  displayFrames: number;
}

const HookBox: React.FC<HookBoxProps> = ({ config, displayFrames }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const scale = config.scale ? config.scale / 100 : SIZE_SCALE[config.size] ?? 1.0;

  // Entrance animation
  let animOpacity = 1;
  let animScale = 1;
  let animTranslateY = 0;

  switch (config.entranceAnimation) {
    case "spring": {
      const prog = spring({
        frame,
        fps,
        config: { mass: 0.8, stiffness: 200, damping: 15 },
        durationInFrames: 20,
      });
      animScale = interpolate(prog, [0, 1], [0.7, 1]);
      animOpacity = interpolate(prog, [0, 1], [0, 1]);
      break;
    }
    case "fade": {
      animOpacity = interpolate(frame, [0, 15], [0, 1], {
        extrapolateRight: "clamp",
      });
      break;
    }
    case "slide-up": {
      const prog = spring({
        frame,
        fps,
        config: { mass: 1, stiffness: 150, damping: 18 },
        durationInFrames: 20,
      });
      animTranslateY = interpolate(prog, [0, 1], [60, 0]);
      animOpacity = interpolate(prog, [0, 1], [0, 1]);
      break;
    }
    default:
      break;
  }

  // Exit fade (last 15 frames)
  const fadeOutStart = displayFrames - 15;
  if (frame > fadeOutStart) {
    animOpacity *= interpolate(frame, [fadeOutStart, displayFrames], [1, 0], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
  }

  const positionStyle = positionFor(config.position);
  const look = HOOK_LOOKS[config.style ?? "pill"] ?? HOOK_LOOKS.pill;
  const animation = {
    opacity: animOpacity,
    transform: `scale(${animScale}) translateY(${animTranslateY}px)`,
  };

  if (config.look?.text) {
    return (
      <div style={{ position: "absolute", left: 0, right: 0, display: "flex",
                    justifyContent: "center", ...positionStyle }}>
        <div style={{ ...animation, maxWidth: "90%", textAlign: "center" }}>
          <TextLook look={config.look} text={config.text}
                    fontSize={Math.round(1080 * 0.9 * config.look.factor * scale)} />
        </div>
      </div>
    );
  }

  // Typeface and size as hooks.py: the chosen font, else the style's own;
  // font size = factor x the 90%-of-width box.
  const typeface = HOOK_FONTS[config.font ?? (look.pills ? "montserrat" : "serif")] ?? HOOK_FONTS.serif;
  const fontSize = Math.round(1080 * 0.9 * typeface.factor * scale);
  const outlinePx = Math.round(look.outlinePx * scale);

  if (look.pills) {
    // box-decoration-break: clone gives every wrapped line its own padded,
    // rounded box, the same stack hooks.py draws for the FFmpeg path.
    return (
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          display: "flex",
          justifyContent: "center",
          ...positionStyle,
        }}
      >
        <div
          style={{
            opacity: animOpacity,
            transform: `scale(${animScale}) translateY(${animTranslateY}px)`,
            maxWidth: "90%",
            textAlign: "center",
            lineHeight: 1.62,
          }}
        >
          <span
            style={{
              fontFamily: typeface.family,
              fontSize,
              fontWeight: typeface.weight,
              color: look.text,
              backgroundColor: look.box ?? "transparent",
              padding: `${Math.round(fontSize * 0.2)}px ${Math.round(fontSize * 0.48)}px`,
              borderRadius: Math.round(fontSize * 0.36),
              WebkitBoxDecorationBreak: "clone",
              boxDecorationBreak: "clone",
              wordBreak: "break-word",
            }}
          >
            {config.text}
          </span>
        </div>
      </div>
    );
  }

  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        display: "flex",
        justifyContent: "center",
        ...positionStyle,
      }}
    >
      <div
        style={{
          opacity: animOpacity,
          transform: `scale(${animScale}) translateY(${animTranslateY}px)`,
          maxWidth: "90%",
          backgroundColor: look.box ?? "transparent",
          borderRadius: 20,
          padding: look.box ? `${25 * scale}px ${30 * scale}px` : 0,
          boxShadow: look.shadow ? "5px 5px 15px rgba(0, 0, 0, 0.25)" : "none",
          textAlign: "center",
        }}
      >
        <span
          style={{
            fontFamily: typeface.family,
            fontSize,
            fontWeight: typeface.weight,
            color: look.text,
            lineHeight: 1.4,
            wordBreak: "break-word",
            ...(outlinePx > 0
              ? {
                  WebkitTextStroke: `${outlinePx}px #000000`,
                  paintOrder: "stroke fill",
                }
              : {}),
          }}
        >
          {config.text}
        </span>
      </div>
    </div>
  );
};

/** A box-less hook (hooks.py _draw_text_look): outline, soft shadow or
 * glow, and the accent colour from the second sentence on (or the second
 * half of a one-sentence hook). */
const TextLook: React.FC<{ look: HookTextLook; text: string; fontSize: number }> = ({
  look,
  text,
  fontSize,
}) => {
  const stroke = look.outline ? Math.max(1, Math.round(fontSize * look.outline)) : 0;
  const shadows: string[] = [];
  if (look.glow) shadows.push(`0 0 ${fontSize * 0.25}px ${look.glow}`, `0 0 ${fontSize * 0.5}px ${look.glow}`);
  if (look.shadow) shadows.push(`0 ${fontSize * 0.06}px ${fontSize * 0.14}px rgba(0,0,0,0.7)`);
  // hooks._accent_flags: the second sentence on, else the second half.
  let accented = false;
  let words = text.split(/\s+/).filter(Boolean).map((w) => {
    const out = { w, accent: accented };
    if (/[.!?:]["'”’)]*$/.test(w)) accented = true;
    return out;
  });
  if (!words.some((x) => x.accent) && words.length >= 2) {
    const half = Math.floor(words.length / 2);
    words = words.map((x, i) => ({ ...x, accent: i >= half }));
  }
  return (
    <span
      style={{
        fontFamily: look.family,
        fontWeight: look.weight,
        fontSize,
        color: look.color,
        lineHeight: 1.12,
        textTransform: look.upper ? "uppercase" : undefined,
        WebkitTextStroke: stroke ? `${stroke}px #000000` : undefined,
        paintOrder: "stroke fill",
        textShadow: shadows.length ? shadows.join(", ") : undefined,
        wordBreak: "break-word",
      }}
    >
      {words.map((x, i) => (
        <React.Fragment key={i}>
          <span style={x.accent && look.accent ? { color: look.accent } : undefined}>{x.w}</span>
          {i < words.length - 1 ? " " : ""}
        </React.Fragment>
      ))}
    </span>
  );
};
