import React from 'react';
import {
    CATEGORIES, JOB_CAPTION_PRESETS, POPULAR_COUNT, CAPTION_POSITIONS, CAPTION_SCALE,
    captionFontFaces, categoryById,
} from '../lib/clipOptions';

// The sample line every preview shows: one spoken word (active), one keyword
// (emphasis) and the rest plain, so each look shows all three states.
const SAMPLE = [
    { w: 'this', role: 'plain' },
    { w: 'changes', role: 'active' },
    { w: '97%', role: 'emphasis' },
    { w: 'of', role: 'plain' },
];

const caseOf = (p, w) => (p.upper ? w.toUpperCase() : p.lower ? w.toLowerCase() : w);

function wordStyle(p, role, px) {
    const outline = p.outline ? Math.max(1, p.outline * px * 0.06) : 0;
    const s = {
        color: p.color,
        WebkitTextStroke: outline ? `${outline}px #000` : undefined,
        paintOrder: 'stroke fill',
        textShadow: p.shadow ? `0 ${p.shadow}px ${p.shadow * 2}px rgba(0,0,0,0.65)` : undefined,
        opacity: p.dim && role === 'plain' ? 0.5 + 0.5 * p.dim : 1,
        display: 'inline-block',
        padding: '0 0.08em',
        borderRadius: '0.18em',
    };
    if (role === 'emphasis' && p.emphasis) s.color = p.emphasis;
    if (role === 'active') {
        if (p.effect === 'highlight') {
            s.background = p.active;
            s.color = '#000';
            s.WebkitTextStroke = undefined;
        } else {
            s.color = p.active;
        }
        if (p.effect === 'pop') s.transform = 'scale(1.08)';
        if (p.effect === 'glow') s.textShadow = `0 0 ${px * 0.25}px ${p.active}, 0 0 ${px * 0.5}px ${p.active}`;
    }
    return s;
}

export function CaptionPreview({ preset, scale = 100, position = 'lower', height = 150 }) {
    const px = Math.max(9, (preset.size / 44) * (height / 9.2) * (scale / 100));
    const words = preset.oneWord ? SAMPLE.filter((x) => x.role === 'active') : SAMPLE;
    const vertical = { top: 'flex-start', middle: 'center', lower: 'flex-end', bottom: 'flex-end' }[position] || 'flex-end';
    const pad = { top: '12%', middle: '0', lower: '30%', bottom: '14%' }[position] || '14%';
    return (
        <div
            className="relative rounded-[6px] overflow-hidden flex justify-center"
            style={{
                height, aspectRatio: '9 / 16',
                background: 'linear-gradient(160deg,#3b4a5e 0%,#1d2633 55%,#0f141b 100%)',
                alignItems: vertical,
                paddingTop: position === 'top' ? pad : 0,
                paddingBottom: position === 'lower' || position === 'bottom' ? pad : 0,
            }}
        >
            <span
                className="text-center leading-tight px-1"
                style={{
                    fontFamily: `'${preset.font}', sans-serif`,
                    fontSize: px,
                    background: preset.bg,
                    borderRadius: preset.bg ? '0.25em' : undefined,
                    padding: preset.bg ? '0.1em 0.35em' : undefined,
                }}
            >
                {words.map((x, i) => (
                    <span key={i} style={wordStyle(preset, x.role, px)}>{caseOf(preset, x.w)}</span>
                ))}
            </span>
        </div>
    );
}

export default function ClipStylePicker({
    category, onCategory, captionPreset, onCaptionPreset,
    captionSize, onCaptionSize, captionPosition, onCaptionPosition,
}) {
    const cat = categoryById(category);
    const [showAll, setShowAll] = React.useState(false);
    const presets = showAll ? JOB_CAPTION_PRESETS : JOB_CAPTION_PRESETS.slice(0, POPULAR_COUNT);
    const active = JOB_CAPTION_PRESETS.find((p) => p.id === captionPreset) || JOB_CAPTION_PRESETS[0];

    return (
        <div className="mt-5 space-y-5" data-tutorial="clip-style">
            <style>{captionFontFaces}</style>

            <div>
                <p className="eyebrow mb-2">Content category</p>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    {CATEGORIES.map((c) => {
                        const on = c.id === category;
                        return (
                            <button
                                key={c.id}
                                type="button"
                                onClick={() => onCategory(c.id)}
                                title={c.blurb}
                                className={`px-2 py-2 rounded-input border text-left text-xs transition-colors flex items-center gap-2 min-w-0
                                    ${on ? 'border-[color:var(--color-accent)] text-ink bg-[color:color-mix(in_srgb,var(--color-accent)_12%,transparent)]'
                                        : 'border-rule2 text-muted hover:border-[color:var(--color-accent)]'}`}
                            >
                                <span aria-hidden className="text-base leading-none">{c.icon}</span>
                                <span className="truncate">{c.label}</span>
                            </button>
                        );
                    })}
                </div>
                <p className="text-[11px] leading-relaxed text-muted mt-2">
                    {cat.blurb}
                    {cat.seconds && ` Clips of ${cat.seconds[0]}-${cat.seconds[1]}s; the AI hunts for this genre's viral moments and tunes hooks, endings, audio and captions to it.`}
                </p>
            </div>

            <div>
                <div className="flex items-center justify-between mb-2">
                    <p className="eyebrow">Caption style</p>
                    <button type="button" onClick={() => setShowAll((v) => !v)}
                        className="text-[11px] text-muted hover:text-ink2 lowercase">
                        {showAll ? 'top 10 only' : `all ${JOB_CAPTION_PRESETS.length} styles`}
                    </button>
                </div>
                <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
                    {presets.map((p) => {
                        const on = p.id === active.id;
                        return (
                            <button
                                key={p.id}
                                type="button"
                                onClick={() => onCaptionPreset(p.id)}
                                className={`p-1.5 rounded-input border flex flex-col items-center gap-1.5 transition-colors
                                    ${on ? 'border-[color:var(--color-accent)]' : 'border-rule2 hover:border-[color:var(--color-accent)]'}`}
                            >
                                <CaptionPreview preset={p} height={110} position="middle" />
                                <span className={`text-[11px] leading-none ${on ? 'text-ink' : 'text-muted'}`}>
                                    {p.label}{cat.captionPreset === p.id ? ' ★' : ''}
                                </span>
                            </button>
                        );
                    })}
                </div>
                {cat.captionPreset && (
                    <p className="text-[11px] text-muted mt-1.5">★ recommended for {cat.label}</p>
                )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-[auto_1fr] gap-4 items-start">
                <CaptionPreview preset={active} scale={captionSize} position={captionPosition} height={190} />
                <div className="space-y-4">
                    <div>
                        <div className="flex justify-between mb-1">
                            <span className="eyebrow">Caption size</span>
                            <span className="readout">{captionSize}%</span>
                        </div>
                        <input
                            type="range" min={CAPTION_SCALE.min} max={CAPTION_SCALE.max} step={CAPTION_SCALE.step}
                            value={captionSize}
                            onChange={(e) => onCaptionSize(parseInt(e.target.value, 10))}
                            className="w-full accent-[var(--color-accent)]"
                            aria-label="caption size"
                        />
                        <div className="flex justify-between text-[10px] text-muted mt-0.5">
                            <button type="button" onClick={() => onCaptionSize(80)}>smaller</button>
                            <button type="button" onClick={() => onCaptionSize(100)}>as designed</button>
                            <button type="button" onClick={() => onCaptionSize(125)}>bigger</button>
                        </div>
                    </div>
                    <div>
                        <p className="eyebrow mb-1.5">Caption position</p>
                        <div className="flex flex-wrap gap-1.5">
                            {CAPTION_POSITIONS.map((o) => (
                                <button
                                    key={o.value}
                                    type="button"
                                    onClick={() => onCaptionPosition(o.value)}
                                    className={`px-2.5 py-1 rounded-input border text-xs transition-colors
                                        ${captionPosition === o.value ? 'border-[color:var(--color-accent)] text-ink' : 'border-rule2 text-muted hover:border-[color:var(--color-accent)]'}`}
                                >
                                    {o.label}
                                </button>
                            ))}
                        </div>
                        <p className="text-[11px] leading-relaxed text-muted mt-1.5">
                            “safe lower” keeps captions above the TikTok/Reels/Shorts buttons and caption area.
                            Coloured words are each clip&apos;s keywords, picked by the AI.
                        </p>
                    </div>
                </div>
            </div>
        </div>
    );
}
