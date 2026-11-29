import React, { useState } from 'react';
import { Loader2 } from 'lucide-react';
import RemotionPreview from './RemotionPreview';
import Modal from './ui/Modal';
import SegmentedControl from './ui/SegmentedControl';
import { HookText } from './ClipStylePicker';
import { captionFontFaces } from '../lib/clipOptions';
import {
    HOOK_STYLES, HOOK_FONTS, HOOK_POSITION_Y, HOOK_Y_RANGE, HOOK_SIZE_RANGE,
    DEFAULT_HOOK_STYLE, hookStyleById, resolveHookLook,
} from '../lib/hookStyles';

const ENTRANCE_OPTIONS = [
    { value: 'spring', label: 'Bounce' },
    { value: 'fade', label: 'Fade' },
    { value: 'slide-up', label: 'Slide Up' },
    { value: 'none', label: 'None' },
];

// Typefaces (hooks.HOOK_FONTS); null = the style's own.
const FONT_OPTIONS = [
    { value: null, label: 'Style' },
    { value: 'anton', label: 'Anton' },
    { value: 'montserrat', label: 'Montserrat' },
    { value: 'bangers', label: 'Bangers' },
    { value: 'bebas', label: 'Bebas' },
    { value: 'poppins', label: 'Poppins' },
    { value: 'serif', label: 'Serif' },
];

// Shortcuts for the height slider; 'auto' = the server keeps the hook off
// the speaker's face and the captions (hook_placement.py).
const SPOTS = [
    { label: 'top', value: HOOK_POSITION_Y.top },
    { label: 'upper', value: 28 },
    { label: 'center', value: HOOK_POSITION_Y.center },
    { label: 'bottom', value: HOOK_POSITION_Y.bottom },
    { label: 'auto', value: 'auto' },
];
const SIZE_CHIPS = [{ label: 'S', value: 80 }, { label: 'M', value: 100 }, { label: 'L', value: 130 }];

// Last-used hook settings, restored on the next open.
function loadHookPrefs() {
    try { return JSON.parse(localStorage.getItem('os_hook_prefs_v2')) || {}; } catch { return {}; }
}

// A stored position (name or number) as a slider value / 'auto'.
function spotOf(position) {
    if (position === 'auto') return 'auto';
    if (position in HOOK_POSITION_Y) return HOOK_POSITION_Y[position];
    const n = Number(position);
    return Number.isFinite(n) ? n : HOOK_POSITION_Y.top;
}

export default function HookModal({ isOpen, onClose, onGenerate, onRemove, isProcessing, videoUrl, initialText, durationInSeconds, existingSubtitles, hasCaptions, serverRender, burnedHook, burnedConfig, captionStyle }) {
    const prefs = loadHookPrefs();
    const start = burnedConfig || prefs;
    const [text, setText] = useState(initialText || 'POV: You are using the viral hook feature');
    const [position, setPosition] = useState(() => spotOf(start.position ?? HOOK_POSITION_Y.top));
    const [scale, setScale] = useState(() => Number(start.scale) || 100);
    const [style, setStyle] = useState(() =>
        (HOOK_STYLES.some((s) => s.value === start.style) ? start.style : DEFAULT_HOOK_STYLE));
    const [font, setFont] = useState(start.font || null);
    const [entranceAnimation, setEntranceAnimation] = useState(prefs.entranceAnimation || 'spring');
    const [displayDuration, setDisplayDuration] = useState(Number(start.duration_seconds) || 5);

    if (!isOpen) return null;

    const auto = position === 'auto';
    const base = resolveHookLook(style, captionStyle);
    const look = font ? { ...base, font } : base;
    const fontCss = HOOK_FONTS[look.font] || HOOK_FONTS.anton;

    // Remotion preview: a text look travels resolved (font CSS + factor).
    const hookConfig = {
        text: text || 'Enter your text...',
        position: auto ? HOOK_POSITION_Y.top : position,
        size: 'M',
        scale,
        style,
        font: look.font,
        look: look.text && !['outline', 'outline_yellow'].includes(style)
            ? { ...look, family: fontCss.family, weight: fontCss.weight, factor: fontCss.factor }
            : undefined,
        entranceAnimation,
        displayDurationSec: displayDuration,
    };

    const useRemotionPreview = !!videoUrl;

    return (
        <Modal isOpen={isOpen} onClose={onClose} size="lg" eyebrow="EDITOR · HOOK" title="edit hook">
            <style>{captionFontFaces}</style>
            <div className="flex flex-col md:flex-row gap-6">
                {/* Left: Preview */}
                <div className="w-full max-w-[300px] mx-auto md:mx-0 md:w-[300px] shrink-0 self-start flex flex-col items-center justify-center bg-black rounded-card border border-rule overflow-hidden relative aspect-[9/16]">
                    {useRemotionPreview ? (
                        <RemotionPreview
                            videoUrl={videoUrl}
                            durationInSeconds={durationInSeconds || 30}
                            hook={hookConfig}
                            subtitles={existingSubtitles || null}
                        />
                    ) : (
                        <div className="absolute inset-x-0 flex justify-center text-center px-[5%]"
                            style={{ top: `${auto ? HOOK_POSITION_Y.top : position}%`, transform: 'translateY(-50%)' }}>
                            <HookText look={look} text={text || 'Enter your text...'}
                                px={300 * 0.9 * fontCss.factor * (scale / 100)} />
                        </div>
                    )}
                </div>

                {/* Right: Controls */}
                <div className="w-full md:w-80 flex flex-col">
                    <div className="space-y-5 flex-1 overflow-y-auto custom-scrollbar pr-1">
                        <div>
                            <p className="eyebrow mb-2">Text</p>
                            <textarea
                                value={text}
                                onChange={(e) => setText(e.target.value)}
                                rows={3}
                                className="input-field resize-none"
                                placeholder="Enter text that will stop the scroll..."
                            />
                            <p className="text-[11px] text-muted mt-1 leading-relaxed">
                                Two sentences = two colours (&quot;It works. Here&apos;s why.&quot;).
                            </p>
                        </div>

                        <div>
                            <p className="eyebrow mb-2">Style</p>
                            <div className="grid grid-cols-3 gap-1.5">
                                {HOOK_STYLES.map((s) => (
                                    <button
                                        key={s.value}
                                        onClick={() => setStyle(s.value)}
                                        className={`p-1 rounded-input border text-xs transition-colors flex flex-col items-center gap-1
                                            ${style === s.value ? 'border-[color:var(--color-accent)]' : 'border-rule2 hover:border-[color:var(--color-accent)]'}`}
                                        title={s.label}
                                    >
                                        <span className="w-full h-9 rounded-[5px] flex items-center justify-center overflow-hidden"
                                            style={{ background: 'linear-gradient(160deg,#3b4a5e 0%,#1d2633 70%)' }}>
                                            <HookText look={resolveHookLook(s.value, captionStyle)} text="Wow. This." px={12} />
                                        </span>
                                        <span className="text-[11px] text-muted leading-none">{s.label}</span>
                                    </button>
                                ))}
                            </div>
                        </div>

                        <div>
                            <p className="eyebrow mb-2">Font</p>
                            <div className="flex flex-wrap gap-1.5">
                                {FONT_OPTIONS.map((f) => (
                                    <button
                                        key={f.label}
                                        onClick={() => setFont(f.value)}
                                        className={`px-2 py-1 rounded-input border text-[13px] text-ink transition-colors
                                            ${font === f.value ? 'border-[color:var(--color-accent)]' : 'border-rule2 hover:border-[color:var(--color-accent)]'}`}
                                        style={f.value ? { fontFamily: HOOK_FONTS[f.value].family, fontWeight: HOOK_FONTS[f.value].weight } : undefined}
                                    >
                                        {f.label}
                                    </button>
                                ))}
                            </div>
                        </div>

                        <div>
                            <div className="flex justify-between mb-1">
                                <span className="eyebrow">Height</span>
                                <span className="readout">{auto ? 'auto' : `${position}% from top`}</span>
                            </div>
                            <input
                                type="range" min={HOOK_Y_RANGE.min} max={HOOK_Y_RANGE.max}
                                value={auto ? HOOK_POSITION_Y.top : position}
                                onChange={(e) => setPosition(parseInt(e.target.value, 10))}
                                className="w-full accent-[var(--color-accent)]"
                                aria-label="hook height"
                            />
                            <div className="flex flex-wrap gap-1.5 mt-1.5">
                                {SPOTS.map((o) => (
                                    <button key={o.label} type="button" onClick={() => setPosition(o.value)}
                                        className={`px-2 py-0.5 rounded-input border text-[11px] transition-colors
                                            ${position === o.value ? 'border-[color:var(--color-accent)] text-ink' : 'border-rule2 text-muted hover:border-[color:var(--color-accent)]'}`}>
                                        {o.label}
                                    </button>
                                ))}
                            </div>
                            {auto && (
                                <p className="text-[11px] text-muted mt-1.5 leading-relaxed">
                                    Placed where it covers no face and no captions. The preview shows it at the top.
                                </p>
                            )}
                            {!auto && position > 60 && hasCaptions && (
                                <p className="text-[11px] text-warn mt-1.5 leading-relaxed">
                                    Low hooks can meet the captions and the app buttons; the top is the safe zone.
                                </p>
                            )}
                        </div>

                        <div>
                            <div className="flex justify-between mb-1">
                                <span className="eyebrow">Size</span>
                                <span className="readout">{scale}%</span>
                            </div>
                            <input
                                type="range" min={HOOK_SIZE_RANGE.min} max={HOOK_SIZE_RANGE.max} step={HOOK_SIZE_RANGE.step}
                                value={scale}
                                onChange={(e) => setScale(parseInt(e.target.value, 10))}
                                className="w-full accent-[var(--color-accent)]"
                                aria-label="hook size"
                            />
                            <div className="flex gap-1.5 mt-1.5">
                                {SIZE_CHIPS.map((o) => (
                                    <button key={o.label} type="button" onClick={() => setScale(o.value)}
                                        className={`px-2 py-0.5 rounded-input border text-[11px] transition-colors
                                            ${scale === o.value ? 'border-[color:var(--color-accent)] text-ink' : 'border-rule2 text-muted hover:border-[color:var(--color-accent)]'}`}>
                                        {o.label}
                                    </button>
                                ))}
                            </div>
                        </div>

                        {!serverRender && (
                            <div>
                                <p className="eyebrow mb-2">Entrance</p>
                                <SegmentedControl
                                    options={ENTRANCE_OPTIONS}
                                    value={entranceAnimation}
                                    onChange={setEntranceAnimation}
                                    columns={2}
                                    size="sm"
                                />
                            </div>
                        )}

                        <div>
                            <div className="flex items-center justify-between mb-2">
                                <p className="eyebrow">Duration</p>
                                <span className="readout">{displayDuration}S</span>
                            </div>
                            <input
                                type="range"
                                min="2"
                                max="15"
                                value={displayDuration}
                                onChange={(e) => setDisplayDuration(parseInt(e.target.value, 10))}
                                className="w-full accent-[var(--color-accent)]"
                            />
                            <div className="flex justify-between">
                                <span className="readout">2S</span>
                                <span className="readout">15S</span>
                            </div>
                        </div>

                        {burnedHook && (
                            <div className="p-3 border border-rule rounded-input text-xs text-muted space-y-2">
                                <p>
                                    This clip has a hook burned in (&quot;{burnedHook}&quot;).
                                    Generating replaces it with the new one.
                                </p>
                                {onRemove && (
                                    <button
                                        onClick={onRemove}
                                        disabled={isProcessing}
                                        className="text-warn underline underline-offset-2 hover:opacity-80 transition-opacity"
                                    >
                                        remove hook from clip
                                    </button>
                                )}
                            </div>
                        )}
                    </div>

                    <div className="flex gap-2 mt-5 shrink-0">
                        <button onClick={onClose} className="btn-ghost">
                            cancel
                        </button>
                        <button
                            onClick={() => {
                                try {
                                    localStorage.setItem('os_hook_prefs_v2', JSON.stringify({
                                        style, font, position, scale, entranceAnimation,
                                    }));
                                } catch { /* ignore */ }
                                onGenerate({
                                    text,
                                    position: String(position),
                                    size: 'M',
                                    scale,
                                    style: hookStyleById(style).value,
                                    font,
                                    remotion: hookConfig,
                                });
                            }}
                            disabled={isProcessing || !text.trim()}
                            className="btn-primary flex-1"
                        >
                            {isProcessing && <Loader2 size={16} className="animate-spin text-brassink" />}
                            {isProcessing ? 'saving...' : (burnedHook ? 'update hook' : 'add hook')}
                        </button>
                    </div>
                </div>
            </div>
        </Modal>
    );
}
