import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import Gtk from 'gi://Gtk';

import {ExtensionPreferences, gettext as _} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

import {
    ACTIVATION_MODE_OPTIONS,
    COMPUTE_TYPE_OPTIONS,
    DEVICE_OPTIONS,
    HOTKEY_OPTIONS,
    LANGUAGE_OPTIONS,
    MAX_DURATION_OPTIONS,
    MODEL_OPTIONS,
    TASK_OPTIONS,
    VAD_SILENCE_OPTIONS,
} from './constants.js';

function createStringComboRow(title, subtitle, options, settings, key) {
    const model = Gtk.StringList.new(options.map(opt => opt.label));
    const row = new Adw.ComboRow({title, subtitle, model, enable_search: true});

    const syncFromSettings = () => {
        const current = settings.get_string(key);
        const idx = options.findIndex(opt => opt.id === current);
        if (idx >= 0 && row.selected !== idx)
            row.selected = idx;
    };

    syncFromSettings();
    row.connect('notify::selected', () => {
        const chosen = options[row.selected];
        if (chosen && chosen.id !== settings.get_string(key))
            settings.set_string(key, chosen.id);
    });
    settings.connect(`changed::${key}`, syncFromSettings);
    return row;
}

function createDurationComboRow(title, subtitle, settings) {    const model = Gtk.StringList.new(MAX_DURATION_OPTIONS.map(opt => opt.label));
    const row = new Adw.ComboRow({title, subtitle, model});

    const syncFromSettings = () => {
        const current = settings.get_double('max-recording-seconds');
        const idx = MAX_DURATION_OPTIONS.findIndex(opt => Math.abs(opt.value - current) < 1.0);
        if (idx >= 0 && row.selected !== idx)
            row.selected = idx;
    };

    syncFromSettings();
    row.connect('notify::selected', () => {
        const chosen = MAX_DURATION_OPTIONS[row.selected];
        if (chosen && Math.abs(chosen.value - settings.get_double('max-recording-seconds')) >= 1.0)
            settings.set_double('max-recording-seconds', chosen.value);
    });
    settings.connect('changed::max-recording-seconds', syncFromSettings);
    return row;
}

function createVadComboRow(title, subtitle, settings) {
    const model = Gtk.StringList.new(VAD_SILENCE_OPTIONS.map(opt => opt.label));
    const row = new Adw.ComboRow({title, subtitle, model});

    const syncFromSettings = () => {
        const current = settings.get_int('vad-min-silence-ms');
        const idx = VAD_SILENCE_OPTIONS.findIndex(opt => opt.value === current);
        if (idx >= 0 && row.selected !== idx)
            row.selected = idx;
    };

    syncFromSettings();
    row.connect('notify::selected', () => {
        const chosen = VAD_SILENCE_OPTIONS[row.selected];
        if (chosen && chosen.value !== settings.get_int('vad-min-silence-ms'))
            settings.set_int('vad-min-silence-ms', chosen.value);
    });
    settings.connect('changed::vad-min-silence-ms', syncFromSettings);
    return row;
}

export default class ZavoxPreferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const settings = this.getSettings();
        window.set_default_size(580, 680);

        const page = new Adw.PreferencesPage({
            title: _('Zavox'),
            icon_name: 'audio-input-microphone-symbolic',
        });

        const hotkeyGroup = new Adw.PreferencesGroup({
            title: _('Voice Trigger & Translation'),
            description: _('Hold or toggle the key to speak any of 100 supported languages; release to translate & paste.'),
        });

        hotkeyGroup.add(createStringComboRow(
            _('Trigger Key'),
            _('Global evdev key detected across all Wayland and X11 apps'),
            HOTKEY_OPTIONS,
            settings,
            'hotkey'
        ));

        hotkeyGroup.add(createStringComboRow(
            _('Activation Mode'),
            _('Hold-to-Talk (walkie-talkie) or Toggle (press to start/stop)'),
            ACTIVATION_MODE_OPTIONS,
            settings,
            'activation-mode'
        ));

        hotkeyGroup.add(createDurationComboRow(
            _('Max Recording Duration'),
            _('Upper limit per dictation clip (up to 5 minutes)'),
            settings
        ));

        hotkeyGroup.add(createStringComboRow(
            _('Faster-Whisper Model'),
            _('medium is best for Urdu/Hindi; small is faster on CPU; large-v3-turbo/large-v3 for heavy accuracy'),
            MODEL_OPTIONS,
            settings,
            'model-size'
        ));

        hotkeyGroup.add(createStringComboRow(
            _('Spoken Language'),
            _('Pick a specific language for short phrases, or Auto-detect for Hinglish/code-switching'),
            LANGUAGE_OPTIONS,
            settings,
            'language'
        ));

        hotkeyGroup.add(createStringComboRow(
            _('Output Mode'),
            _('Translate converts spoken Urdu/Hindi/etc. directly into English text'),
            TASK_OPTIONS,
            settings,
            'task'
        ));

        const noiseGroup = new Adw.PreferencesGroup({
            title: _('Microphone & Noise'),
            description: _('Noise-robust capture: high-pass rumble filtering and adaptive pause detection.'),
        });

        const noiseFilterRow = new Adw.SwitchRow({
            title: _('High-pass noise filter'),
            subtitle: _('Removes low-frequency rumble (fans, desk thumps, wind) before recognition'),
        });
        settings.bind('noise-filter', noiseFilterRow, 'active', Gio.SettingsBindFlags.DEFAULT);
        noiseGroup.add(noiseFilterRow);

        noiseGroup.add(createVadComboRow(
            _('Pause detection window'),
            _('How much silence must pass before Whisper treats a segment as finished'),
            settings
        ));

        const accelGroup = new Adw.PreferencesGroup({
            title: _('Hardware Acceleration (Optional)'),
            description: _('GPU mode requires system cuBLAS/cuDNN and falls back to CPU automatically if unavailable.'),
        });

        accelGroup.add(createStringComboRow(
            _('Inference Device'),
            _('CPU by default; opt-in NVIDIA CUDA if installed'),
            DEVICE_OPTIONS,
            settings,
            'device'
        ));

        accelGroup.add(createStringComboRow(
            _('Compute Precision'),
            _('int8 for CPU; float16 for CUDA GPU'),
            COMPUTE_TYPE_OPTIONS,
            settings,
            'compute-type'
        ));

        const vocabGroup = new Adw.PreferencesGroup({
            title: _('Custom Vocabulary & Word Corrections'),
            description: _('Bias Whisper toward exact terms and fix commonly misheard words.'),
        });

        const vocabRow = new Adw.EntryRow({
            title: _('Custom Vocabulary (comma-separated, max 50)'),
            text: settings.get_strv('custom-vocabulary').join(', '),
        });
        vocabRow.connect('apply', () => {
            const items = vocabRow.text
                .split(',')
                .map(s => s.trim())
                .filter(Boolean)
                .slice(0, 50);
            settings.set_strv('custom-vocabulary', items);
        });
        vocabRow.show_apply_button = true;
        vocabGroup.add(vocabRow);

        const correctionsRow = new Adw.EntryRow({
            title: _('Word Corrections JSON (e.g. {"zavoks": "Zavox"})'),
            text: settings.get_string('corrections-json'),
        });
        correctionsRow.connect('apply', () => {
            try {
                const parsed = JSON.parse(correctionsRow.text || '{}');
                if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
                    correctionsRow.remove_css_class('error');
                    settings.set_string('corrections-json', JSON.stringify(parsed));
                } else {
                    correctionsRow.add_css_class('error');
                }
            } catch {
                correctionsRow.add_css_class('error');
            }
        });
        correctionsRow.show_apply_button = true;
        vocabGroup.add(correctionsRow);

        const behaviorGroup = new Adw.PreferencesGroup({
            title: _('Transcript Delivery'),
        });

        const autoPasteRow = new Adw.SwitchRow({
            title: _('Auto-paste into active window'),
            subtitle: _('Uses Ctrl+V in apps/IDEs/browsers and Ctrl+Shift+V in terminals'),
        });
        settings.bind('auto-paste', autoPasteRow, 'active', Gio.SettingsBindFlags.DEFAULT);
        behaviorGroup.add(autoPasteRow);

        const autoSubmitRow = new Adw.SwitchRow({
            title: _('Auto-press Enter after paste'),
            subtitle: _('Immediately submits the transcript to the focused AI agent'),
        });
        settings.bind('auto-submit', autoSubmitRow, 'active', Gio.SettingsBindFlags.DEFAULT);
        behaviorGroup.add(autoSubmitRow);

        const osdRow = new Adw.SwitchRow({
            title: _('Show floating animated pill'),
            subtitle: _('Displays an animated Listening / Translating / Pasted indicator on screen'),
        });
        settings.bind('show-osd', osdRow, 'active', Gio.SettingsBindFlags.DEFAULT);
        behaviorGroup.add(osdRow);

        page.add(hotkeyGroup);
        page.add(noiseGroup);
        page.add(accelGroup);
        page.add(vocabGroup);
        page.add(behaviorGroup);
        window.add(page);
    }
}
