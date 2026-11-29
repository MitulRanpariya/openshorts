// Pre-generation choices: content category and caption look.
//
// Mirrors clip_categories.CATEGORIES and subtitles.CAPTION_PRESETS on the
// server (tests/test_clip_categories.py checks the ids match). The server
// also serves them at /api/clipforge/options; this copy keeps the form usable
// before that answers and offline.

export const CATEGORIES = [
    { id: 'auto', label: 'Auto', icon: '✨', blurb: 'Let the AI judge the video as it is.' },
    { id: 'podcast', label: 'Podcast / Interview', icon: '🎙️', blurb: 'Hot takes, stories, guest confessions.', seconds: [20, 60], captionPreset: 'hormozi', hookStyle: 'pill' },
    { id: 'business', label: 'Business / Finance', icon: '💰', blurb: 'Numbers, frameworks, money mistakes.', seconds: [30, 60], captionPreset: 'hormozi', hookStyle: 'yellow' },
    { id: 'motivation', label: 'Motivation', icon: '🔥', blurb: 'Quotable lines, emotional peaks.', seconds: [15, 45], captionPreset: 'karaoke', hookStyle: 'dark' },
    { id: 'education', label: 'Education', icon: '🧠', blurb: 'Aha facts, myth-busts, how-to steps.', seconds: [30, 60], captionPreset: 'ali', hookStyle: 'pill' },
    { id: 'spiritual', label: 'Spiritual', icon: '🕉️', blurb: 'Teachings, scripture, testimonies.', seconds: [25, 60], captionPreset: 'karaoke', hookStyle: 'classic' },
    { id: 'comedy', label: 'Comedy / Stand-up', icon: '😂', blurb: 'Self-contained bits, big laughs.', seconds: [20, 50], captionPreset: 'mrbeast', hookStyle: 'yellow' },
    { id: 'gaming', label: 'Gaming / Streamer', icon: '🎮', blurb: 'Clutches, fails, rage, reactions.', seconds: [15, 40], captionPreset: 'neon', hookStyle: 'outline_yellow' },
    { id: 'irl', label: 'IRL / Just Chatting', icon: '📱', blurb: 'Chat moments, confrontations.', seconds: [15, 40], captionPreset: 'mrbeast', hookStyle: 'outline_yellow' },
    { id: 'sports', label: 'Sports', icon: '⚽', blurb: 'Big plays, calls, celebrations.', seconds: [10, 35], captionPreset: 'mrbeast', hookStyle: 'red' },
    { id: 'tech', label: 'Tech / AI', icon: '🤖', blurb: 'Demos, capabilities, hot takes.', seconds: [20, 50], captionPreset: 'ali', hookStyle: 'dark' },
    { id: 'news', label: 'News / Commentary', icon: '📰', blurb: 'Heated exchanges, rebuttals.', seconds: [20, 60], captionPreset: 'boxed', hookStyle: 'red' },
    { id: 'reaction', label: 'Reaction', icon: '😮', blurb: 'The reactor’s peak moment.', seconds: [15, 35], captionPreset: 'mrbeast', hookStyle: 'yellow' },
    { id: 'vlog', label: 'Vlog / Lifestyle', icon: '🎒', blurb: 'Story beats, reveals, travel.', seconds: [20, 45], captionPreset: 'gadzhi', hookStyle: 'pill' },
    { id: 'music', label: 'Music / Performance', icon: '🎵', blurb: 'Drops, vocal runs, the chorus.', seconds: [15, 35], captionPreset: 'karaoke', hookStyle: 'dark' },
];

// Browser preview of each server preset. css: the font as the browser has it
// (public/fonts), size: the preset's font_size (the preview scales it).
export const JOB_CAPTION_PRESETS = [
    { id: 'default', label: 'Bold Pop', font: 'Anton-Regular', size: 40, color: '#FFFFFF', active: '#FFE500', emphasis: '#22E55C', outline: 2, upper: true, effect: 'pop' },
    { id: 'hormozi', label: 'Hormozi', font: 'Montserrat-ExtraBold', size: 44, color: '#FFFFFF', active: '#FFE500', emphasis: '#22E55C', outline: 4, shadow: 2, upper: true, effect: 'pop', reveal: true },
    { id: 'mrbeast', label: 'MrBeast', font: 'Bangers-Regular', size: 54, color: '#FFFFFF', active: '#FFD700', emphasis: '#22E55C', outline: 5, shadow: 3, upper: true, effect: 'pop' },
    { id: 'karaoke', label: 'Karaoke fill', font: 'Montserrat-ExtraBold', size: 38, color: '#FFFFFF', active: '#FFE600', outline: 2, shadow: 1, upper: true, dim: 0.6 },
    { id: 'pill', label: 'Box highlight', font: 'Montserrat-ExtraBold', size: 44, color: '#FFFFFF', active: '#7C3AED', emphasis: '#FFE500', outline: 3, upper: true, effect: 'highlight' },
    { id: 'boxed', label: 'TikTok box', font: 'Poppins-SemiBold', size: 34, color: '#FFFFFF', active: '#FFE600', outline: 0, bg: 'rgba(0,0,0,0.72)' },
    { id: 'ali', label: 'Ali Abdaal', font: 'Poppins-SemiBold', size: 36, color: '#FFFFFF', active: '#FFE8A3', emphasis: '#FFD34D', outline: 1, shadow: 2 },
    { id: 'gadzhi', label: 'Gadzhi', font: 'Poppins-Medium', size: 34, color: '#FFFFFF', active: '#FFFFFF', outline: 0, shadow: 1, lower: true, dim: 0.55 },
    { id: 'neon', label: 'Neon gaming', font: 'BebasNeue-Regular', size: 46, color: '#FFFFFF', active: '#00F0FF', emphasis: '#FF2BD6', outline: 2, upper: true, effect: 'glow' },
    { id: 'oneword', label: 'One word', font: 'Anton-Regular', size: 70, color: '#FFFFFF', active: '#FFFFFF', outline: 5, upper: true, effect: 'pop', oneWord: true },
    { id: 'lime', label: 'Lime box', font: 'Montserrat-ExtraBold', size: 44, color: '#FFFFFF', active: '#A3FF12', emphasis: '#FFE500', outline: 3, upper: true, effect: 'highlight' },
    { id: 'clean', label: 'Clean', font: 'Montserrat-ExtraBold', size: 34, color: '#FFFFFF', active: '#FFFFFF', outline: 0, shadow: 2, dim: 0.7 },
    { id: 'cine', label: 'Cine', font: 'Montserrat-ExtraBold', size: 36, color: '#FFFFFF', active: '#FF5A1F', outline: 0, shadow: 2, dim: 0.8 },
];

export const POPULAR_COUNT = 10; // the first ten above are the most copied looks

export const CAPTION_POSITIONS = [
    { value: 'lower', label: 'safe lower' },
    { value: 'bottom', label: 'bottom' },
    { value: 'middle', label: 'middle' },
    { value: 'top', label: 'top' },
];

export const CAPTION_SCALE = { min: 60, max: 160, step: 5 };

// Each font under its file name and under the name the server's caption
// styles use (subtitles.CAPTION_PRESETS font_name), so either previews right.
export const captionFontFaces = [
    ['Anton-Regular', 'Anton-Regular.ttf', 400],
    ['Montserrat-ExtraBold', 'Montserrat-ExtraBold.ttf', 800],
    ['Montserrat ExtraBold', 'Montserrat-ExtraBold.ttf', 800],
    ['Bangers-Regular', 'Bangers-Regular.ttf', 400],
    ['Bangers', 'Bangers-Regular.ttf', 400],
    ['BebasNeue-Regular', 'BebasNeue-Regular.ttf', 400],
    ['Bebas Neue', 'BebasNeue-Regular.ttf', 400],
    ['Poppins-SemiBold', 'Poppins-SemiBold.ttf', 600],
    ['Poppins SemiBold', 'Poppins-SemiBold.ttf', 600],
    ['Poppins-Medium', 'Poppins-Medium.ttf', 500],
    ['Poppins Medium', 'Poppins-Medium.ttf', 500],
].map(([family, file, weight]) =>
    `@font-face{font-family:'${family}';src:url('/fonts/${file}') format('truetype');font-weight:${weight};font-display:swap;}`
).join('');

export const categoryById = (id) => CATEGORIES.find((c) => c.id === id) || CATEGORIES[0];
export const presetById = (id) => JOB_CAPTION_PRESETS.find((p) => p.id === id) || JOB_CAPTION_PRESETS[0];
