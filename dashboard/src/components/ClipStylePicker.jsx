import React from 'react';
import {
    CATEGORIES, JOB_CAPTION_PRESETS, POPULAR_COUNT, CAPTION_POSITIONS, CAPTION_SCALE, CAPTION_Y,
    captionFontFaces, categoryById, captionY,
} from '../lib/clipOptions';
import {
    HOOK_STYLES, HOOK_POSITION_Y, HOOK_Y_RANGE, HOOK_SIZE_RANGE, HOOK_FONTS,
    resolveHookLook, accentWords, hookTextCss,
} from '../lib/hookStyles';

// The sample line every preview shows: one spoken word (active), one keyword
// (emphasis) and the rest plain, so each look shows all three states.
const SAMPLE = [
    { w: 'this', role: 'plain' },
    { w: 'changes', role: 'active' },
    { w: '97%', role: 'emphasis' },
    { w: 'of', role: 'plain' },
];
// One sentence, like most AI hooks: shows the accent on its second half.
const HOOK_SAMPLE = 'Nobody tells you this about success';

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

function CaptionLine({ preset, px }) {
    const words = preset.oneWord ? SAMPLE.filter((x) => x.role === 'active') : SAMPLE;
    return (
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
    );
}

// The hook as the server draws it (hooks.py text looks / boxed cards).
export function HookText({ look, text, px }) {
    const words = accentWords(text);
    if (!look.text) {
        const font = HOOK_FONTS[look.font] || HOOK_FONTS.serif;
        return (
            <span style={{
                fontFamily: font.family, fontWeight: font.weight, fontSize: px, color: look.color,
                background: look.box, borderRadius: px * 0.3, padding: `${px * 0.15}px ${px * 0.4}px`,
                lineHeight: 1.5, WebkitBoxDecorationBreak: 'clone', boxDecorationBreak: 'clone',
            }}>{text}</span>
        );
    }
    const css = hookTextCss(look, px);
    return (
        <span style={css}>
            {words.map((x, i) => (
                <React.Fragment key={i}>
                    <span style={x.accent && look.accent ? { color: look.accent } : undefined}>{x.w}</span>
                    {i < words.length - 1 ? ' ' : ''}
                </React.Fragment>
            ))}
        </span>
    );
}

// A 9:16 frame with the caption line (and, when given, the hook) where the
// server puts them: the middle of each at its percent of the height.
export function CaptionPreview({ preset, scale = 100, position = 66, height = 150, hook = null }) {
    const width = (height * 9) / 16;
    const px = Math.max(5, (preset.size / 44) * (height / 9.2) * (scale / 100));
    const y = captionY(position);
    return (
        <div
            className="relative rounded-[6px] overflow-hidden"
            style={{
                height, aspectRatio: '9 / 16',
                background: 'linear-gradient(160deg,#3b4a5e 0%,#1d2633 55%,#0f141b 100%)',
            }}
        >
            {hook && (
                <div className="absolute inset-x-0 flex justify-center text-center"
                    style={{ top: `${hook.y}%`, transform: 'translateY(-50%)', padding: '0 5%' }}>
                    <HookText look={hook.look} text={hook.text}
                        px={Math.max(5, width * 0.9 * (HOOK_FONTS[hook.look.font] || HOOK_FONTS.anton).factor * (hook.scale / 100))} />
                </div>
            )}
            <div className="absolute inset-x-0 flex justify-center text-center px-[4%]"
                style={{ top: `${y}%`, transform: 'translateY(-50%)' }}>
                <CaptionLine preset={preset} px={px} />
            </div>
        </div>
    );
}

function Slider({ label, value, readout, min, max, step = 1, onChange, aria }) {
    return (
        <div>
            <div className="flex justify-between mb-1">
                <span className="eyebrow">{label}</span>
                <span className="readout">{readout}</span>
            </div>
            <input
                type="range" min={min} max={max} step={step} value={value}
                onChange={(e) => onChange(parseInt(e.target.value, 10))}
                className="w-full accent-[var(--color-accent)]"
                aria-label={aria || label}
            />
        </div>
    );
}

function Chips({ options, isOn, onPick }) {
    return (
        <div className="flex flex-wrap gap-1.5 mt-1.5">
            {options.map((o) => (
                <button
                    key={o.label}
                    type="button"
                    onClick={() => onPick(o)}
                    className={`px-2 py-0.5 rounded-input border text-[11px] transition-colors
                        ${isOn(o) ? 'border-[color:var(--color-accent)] text-ink' : 'border-rule2 text-muted hover:border-[color:var(--color-accent)]'}`}
                >
                    {o.label}
                </button>
            ))}
        </div>
    );
}

const HOOK_SPOTS = [
    { label: 'top', value: HOOK_POSITION_Y.top },
    { label: 'upper', value: 28 },
    { label: 'center', value: HOOK_POSITION_Y.center },
    { label: 'bottom', value: HOOK_POSITION_Y.bottom },
    { label: 'auto (off faces)', value: 'auto' },
];

export default function ClipStylePicker({
    category, onCategory, captionPreset, onCaptionPreset,
    captionSize, onCaptionSize, captionPosition, onCaptionPosition,
    autoHook = true, onAutoHook, hookStyle = 'caption', onHookStyle,
    hookSize = 100, onHookSize, hookPosition = HOOK_POSITION_Y.top, onHookPosition,
}) {
    const cat = categoryById(category);
    const [showAll, setShowAll] = React.useState(false);
    const presets = showAll ? JOB_CAPTION_PRESETS : JOB_CAPTION_PRESETS.slice(0, POPULAR_COUNT);
    const active = JOB_CAPTION_PRESETS.find((p) => p.id === captionPreset) || JOB_CAPTION_PRESETS[0];
    const capY = captionY(captionPosition);
    const hookAuto = hookPosition === 'auto';
    const hookY = hookAuto ? HOOK_POSITION_Y.top : Number(hookPosition) || HOOK_POSITION_Y.top;
    const hookLook = resolveHookLook(hookStyle, active);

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
                                <CaptionPreview preset={p} height={110} position={50} />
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

            <div>
                <div className="flex items-center justify-between mb-2">
                    <p className="eyebrow">Hook title style</p>
                    {onAutoHook && (
                        <label className="flex items-center gap-2 text-[11px] text-muted cursor-pointer select-none">
                            <input type="checkbox" checked={autoHook} onChange={(e) => onAutoHook(e.target.checked)}
                                className="w-3.5 h-3.5 accent-[var(--color-accent)] cursor-pointer" />
                            hook on every clip
                        </label>
                    )}
                </div>
                {autoHook && (
                    <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
                        {HOOK_STYLES.map((s) => {
                            const on = s.value === hookStyle;
                            const look = resolveHookLook(s.value, active);
                            return (
                                <button
                                    key={s.value}
                                    type="button"
                                    onClick={() => onHookStyle(s.value)}
                                    className={`p-1.5 rounded-input border flex flex-col items-center gap-1.5 transition-colors
                                        ${on ? 'border-[color:var(--color-accent)]' : 'border-rule2 hover:border-[color:var(--color-accent)]'}`}
                                >
                                    <span className="w-full h-[46px] rounded-[6px] flex items-center justify-center text-center overflow-hidden px-1"
                                        style={{ background: 'linear-gradient(160deg,#3b4a5e 0%,#1d2633 70%)' }}>
                                        <HookText look={look} text="Wait. Watch this." px={11} />
                                    </span>
                                    <span className={`text-[11px] leading-none ${on ? 'text-ink' : 'text-muted'}`}>{s.label}</span>
                                </button>
                            );
                        })}
                    </div>
                )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-[auto_1fr] gap-4 items-start">
                <CaptionPreview
                    preset={active} scale={captionSize} position={capY} height={260}
                    hook={autoHook ? { look: hookLook, text: HOOK_SAMPLE, y: hookY, scale: hookSize } : null}
                />
                <div className="space-y-4">
                    <div>
                        <Slider label="Caption size" value={captionSize} readout={`${captionSize}%`}
                            min={CAPTION_SCALE.min} max={CAPTION_SCALE.max} step={CAPTION_SCALE.step}
                            onChange={onCaptionSize} aria="caption size" />
                        <Chips
                            options={[{ label: 'tiny', value: 45 }, { label: 'small', value: 70 },
                                { label: 'as designed', value: 100 }, { label: 'big', value: 125 }]}
                            isOn={(o) => o.value === captionSize}
                            onPick={(o) => onCaptionSize(o.value)}
                        />
                    </div>
                    <div>
                        <Slider label="Caption height" value={capY} readout={`${capY}% from top`}
                            min={CAPTION_Y.min} max={CAPTION_Y.max} onChange={(v) => onCaptionPosition(String(v))}
                            aria="caption height" />
                        <Chips options={CAPTION_POSITIONS} isOn={(o) => o.value === capY}
                            onPick={(o) => onCaptionPosition(String(o.value))} />
                    </div>
                    {autoHook && (
                        <>
                            <div>
                                <Slider label="Hook size" value={hookSize} readout={`${hookSize}%`}
                                    min={HOOK_SIZE_RANGE.min} max={HOOK_SIZE_RANGE.max} step={HOOK_SIZE_RANGE.step}
                                    onChange={onHookSize} aria="hook size" />
                            </div>
                            <div>
                                <Slider label="Hook height" value={hookY}
                                    readout={hookAuto ? 'auto' : `${hookY}% from top`}
                                    min={HOOK_Y_RANGE.min} max={HOOK_Y_RANGE.max}
                                    onChange={(v) => onHookPosition(String(v))} aria="hook height" />
                                <Chips options={HOOK_SPOTS}
                                    isOn={(o) => (o.value === 'auto' ? hookAuto : !hookAuto && o.value === hookY)}
                                    onPick={(o) => onHookPosition(String(o.value))} />
                            </div>
                        </>
                    )}
                    <p className="text-[11px] leading-relaxed text-muted">
                        Drag to place the hook and the captions anywhere. 66% keeps captions above the
                        TikTok/Reels/Shorts buttons; coloured caption words are each clip&apos;s keywords.
                    </p>
                </div>
            </div>
        </div>
    );
}
