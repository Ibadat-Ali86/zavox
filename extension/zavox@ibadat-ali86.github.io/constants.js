export const DBUS_NAME = 'com.github.ibadatali86.Zavox';
export const DBUS_PATH = '/com/github/ibadatali86/Zavox';
export const DBUS_IFACE = 'com.github.ibadatali86.Zavox';

export const HOTKEY_OPTIONS = [
    {id: 'KEY_RIGHTALT', label: 'Right Alt'},
    {id: 'KEY_RIGHTCTRL', label: 'Right Ctrl'},
    {id: 'KEY_F8', label: 'F8'},
    {id: 'KEY_F9', label: 'F9'},
    {id: 'KEY_F10', label: 'F10'},
    {id: 'KEY_F12', label: 'F12'},
    {id: 'KEY_PAUSE', label: 'Pause / Break'},
    {id: 'KEY_SCROLLLOCK', label: 'Scroll Lock'},
    {id: 'KEY_CAPSLOCK', label: 'Caps Lock'},
];

export const ACTIVATION_MODE_OPTIONS = [
    {id: 'hold', label: 'Hold-to-Talk (Walkie-Talkie)'},
    {id: 'toggle', label: 'Toggle (Press to Start / Stop)'},
];

export const MAX_DURATION_OPTIONS = [
    {value: 60.0, label: '60 seconds (1 min)'},
    {value: 120.0, label: '120 seconds (2 min)'},
    {value: 180.0, label: '180 seconds (3 min)'},
    {value: 300.0, label: '300 seconds (5 min)'},
];

export const MODEL_OPTIONS = [
    {id: 'medium', label: 'medium (Multilingual · Best Accuracy Default)'},
    {id: 'small', label: 'small (Multilingual · Fast CPU Option)'},
    {id: 'base', label: 'base (Multilingual · Lightweight)'},
    {id: 'tiny', label: 'tiny (Multilingual · Fastest)'},
    {id: 'large-v3-turbo', label: 'large-v3-turbo (Opt-in · Heavy CPU / GPU)'},
    {id: 'large-v3', label: 'large-v3 (Opt-in · Highest Accuracy / GPU)'},
    {id: 'base.en', label: 'base.en (English-only · Balanced)'},
    {id: 'tiny.en', label: 'tiny.en (English-only · Fastest)'},
    {id: 'small.en', label: 'small.en (English-only · Accurate)'},
    {id: 'medium.en', label: 'medium.en (English-only · Heavy CPU)'},
];

export const LANGUAGE_OPTIONS = [
    {id: 'auto', label: 'Auto-detect (Urdu / Hindi / English)'},
    {id: 'ur', label: 'Urdu (ur)'},
    {id: 'hi', label: 'Hindi (hi)'},
    {id: 'pa', label: 'Punjabi (pa)'},
    {id: 'ps', label: 'Pashto (ps)'},
    {id: 'sd', label: 'Sindhi (sd)'},
    {id: 'ar', label: 'Arabic (ar)'},
    {id: 'en', label: 'English (en)'},
];

export const TASK_OPTIONS = [
    {id: 'translate', label: 'Translate to English'},
    {id: 'transcribe', label: 'Transcribe original language'},
];

export const DEVICE_OPTIONS = [
    {id: 'cpu', label: 'CPU (Default · No GPU required)'},
    {id: 'cuda', label: 'NVIDIA CUDA (Opt-in · Auto-fallback to CPU)'},
];

export const COMPUTE_TYPE_OPTIONS = [
    {id: 'int8', label: 'int8 (Recommended for CPU)'},
    {id: 'float16', label: 'float16 (Recommended for CUDA GPU)'},
    {id: 'float32', label: 'float32 (Full precision)'},
];

export const TERMINAL_WM_CLASSES = new Set([
    'gnome-terminal-server',
    'org.gnome.terminal',
    'org.gnome.console',
    'kgx',
    'alacritty',
    'kitty',
    'wezterm',
    'org.wezfurlong.wezterm',
    'tilix',
    'terminator',
    'konsole',
    'foot',
    'xterm',
    'urxvt',
    'xfce4-terminal',
    'mate-terminal',
]);

export function hotkeyLabel(id) {
    return HOTKEY_OPTIONS.find(opt => opt.id === id)?.label ?? id;
}

export function languageShortLabel(id) {
    const map = {
        auto: 'Auto',
        ur: 'Urdu',
        hi: 'Hindi',
        pa: 'Punjabi',
        ps: 'Pashto',
        sd: 'Sindhi',
        ar: 'Arabic',
        en: 'EN',
    };
    return map[id] ?? id;
}
