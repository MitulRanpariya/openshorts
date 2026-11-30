// Hook title looks. Must mirror hooks.py HOOK_STYLES / TEXT_LOOKS
// (tests/test_hooks.py checks every server style is named here).
//
// text: true = no box, drawn like a caption (outline / shadow / glow), the
// second sentence (or the second half of a one-sentence hook) in `accent`.
// "caption" copies the clip's caption look.

export const HOOK_STYLES = [
    { value: 'caption', label: 'Match captions', text: true, font: 'anton', color: '#FFFFFF', accent: '#FFE500', outline: 0.07, shadow: true, upper: true, match: true },
    { value: 'bold', label: 'Bold', text: true, font: 'anton', color: '#FFFFFF', accent: '#FFE500', outline: 0.08, shadow: true, upper: true },
    { value: 'mrbeast', label: 'MrBeast', text: true, font: 'bangers', color: '#FFFFFF', accent: '#FFD700', outline: 0.11, shadow: true, upper: true },
    { value: 'neon', label: 'Neon', text: true, font: 'bebas', color: '#FFFFFF', accent: '#00F0FF', outline: 0.04, glow: '#00F0FF', upper: true },
    { value: 'clean', label: 'Clean', text: true, font: 'poppins', color: '#FFFFFF', accent: null, outline: 0, shadow: true, upper: false },
    { value: 'yellow_text', label: 'Yellow', text: true, font: 'montserrat', color: '#FFE500', accent: null, outline: 0.09, shadow: true, upper: true },
    { value: 'outline', label: 'Outline', text: true, font: 'serif', color: '#FFFFFF', accent: null, outline: 0.1, upper: false },
    { value: 'outline_yellow', label: 'Outline+', text: true, font: 'serif', color: '#FFD600', accent: null, outline: 0.1, upper: false },
    { value: 'pill', label: 'Pills', box: 'rgba(255,255,255,0.98)', color: '#000000', font: 'montserrat', pills: true },
    { value: 'classic', label: 'White card', box: 'rgba(255,255,255,0.94)', color: '#000000', font: 'serif' },
    { value: 'dark', label: 'Dark card', box: 'rgba(18,18,20,0.92)', color: '#FFFFFF', font: 'serif' },
    { value: 'yellow', label: 'Yellow card', box: 'rgba(255,214,0,0.96)', color: '#000000', font: 'serif' },
    { value: 'red', label: 'Red card', box: 'rgba(220,38,38,0.96)', color: '#FFFFFF', font: 'serif' },
];

export const DEFAULT_HOOK_STYLE = 'caption';
export const hookStyleById = (id) => HOOK_STYLES.find((s) => s.value === id) || HOOK_STYLES[0];

// hooks.HOOK_FONTS: file, CSS family and the size factor (share of the 90%
// box width) the server renders with.
export const HOOK_FONTS = {
    montserrat: { family: "'Montserrat-ExtraBold', 'Montserrat', sans-serif", weight: 800, factor: 0.064 },
    anton: { family: "'Anton-Regular', Impact, sans-serif", weight: 400, factor: 0.08 },
    serif: { family: "'Noto Serif', Georgia, serif", weight: 700, factor: 0.05 },
    bangers: { family: "'Bangers-Regular', 'Bangers', sans-serif", weight: 400, factor: 0.082 },
    bebas: { family: "'BebasNeue-Regular', 'Bebas Neue', sans-serif", weight: 400, factor: 0.094 },
    poppins: { family: "'Poppins-SemiBold', 'Poppins', sans-serif", weight: 600, factor: 0.062 },
};

// hooks.CAPTION_FONT_KEYS: caption font name -> hook font.
const CAPTION_FONT_KEYS = {
    Anton: 'anton', Impact: 'anton', 'Montserrat ExtraBold': 'montserrat', Bangers: 'bangers',
    'Bebas Neue': 'bebas', 'Poppins SemiBold': 'poppins', 'Poppins Medium': 'poppins', 'Poppins Black': 'poppins',
};

// The "caption" look resolved against a caption preset (clipOptions
// JOB_CAPTION_PRESETS entry or a caption_style record), as hooks.text_look.
export function resolveHookLook(style, caption) {
    const look = { ...hookStyleById(style) };
    if (!look.match || !caption) return look;
    const fontName = caption.font_name || caption.fontName || caption.font;
    const keyByFile = { 'Anton-Regular': 'anton', 'Montserrat-ExtraBold': 'montserrat', 'Bangers-Regular': 'bangers', 'BebasNeue-Regular': 'bebas', 'Poppins-SemiBold': 'poppins', 'Poppins-Medium': 'poppins' };
    look.font = CAPTION_FONT_KEYS[fontName] || keyByFile[fontName] || look.font;
    look.color = caption.font_color || caption.color || look.color;
    const accent = caption.highlight_color || caption.active || look.accent;
    look.accent = accent && accent.toUpperCase() !== String(look.color).toUpperCase() ? accent : null;
    const border = Number(caption.border_width ?? caption.outline ?? 2);
    const units = Math.max(10, Number(caption.font_size ?? caption.size ?? 40));
    look.outline = border > 0 ? Math.min(0.12, Math.max(0.04, (1.6 * border) / units)) : 0;
    look.shadow = !!caption.shadow || !border;
    look.upper = !!(caption.uppercase ?? caption.upper) && !(caption.lowercase ?? caption.lower);
    look.glow = (caption.effect === 'glow') ? accent : null;
    return look;
}

// Named spots as the slider's percent (hooks.HOOK_POSITION_Y); the middle of
// the hook sits there. 'auto' keeps it off faces and captions (server only).
export const HOOK_POSITION_Y = { top: 16, center: 50, bottom: 74 };
export const HOOK_Y_RANGE = { min: 4, max: 92 };
export const HOOK_SIZE_RANGE = { min: 50, max: 160, step: 5 };

// Hook text split the way the server colours it (hooks._accent_flags): from
// the second sentence on, or, for a one-sentence hook, its second half, so
// the accent colour always shows. The server splits a wrapped hook at a line
// break, so this preview is close but can differ by a word.
export function accentWords(text) {
    let seen = false;
    const words = String(text || '').split(/\s+/).filter(Boolean).map((w) => {
        const out = { w, accent: seen };
        if (/[.!?:]["'”’)]*$/.test(w)) seen = true;
        return out;
    });
    if (words.some((x) => x.accent) || words.length < 2) return words;
    const half = Math.floor(words.length / 2);
    return words.map((x, i) => ({ ...x, accent: i >= half }));
}

// Inline CSS for one hook rendered `px` tall (font size in CSS px).
export function hookTextCss(look, px) {
    const font = HOOK_FONTS[look.font] || HOOK_FONTS.anton;
    const stroke = look.outline ? Math.max(1, px * look.outline) : 0;
    const shadows = [];
    if (look.glow) shadows.push(`0 0 ${px * 0.25}px ${look.glow}`, `0 0 ${px * 0.5}px ${look.glow}`);
    if (look.shadow) shadows.push(`0 ${px * 0.06}px ${px * 0.14}px rgba(0,0,0,0.7)`);
    return {
        fontFamily: font.family,
        fontWeight: font.weight,
        fontSize: px,
        color: look.color,
        WebkitTextStroke: stroke ? `${stroke}px #000` : undefined,
        paintOrder: 'stroke fill',
        textShadow: shadows.length ? shadows.join(', ') : undefined,
        textTransform: look.upper ? 'uppercase' : undefined,
        lineHeight: 1.12,
    };
}
