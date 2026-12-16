import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import {Extension, gettext as _} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {
    DBUS_IFACE,
    DBUS_NAME,
    DBUS_PATH,
    LANGUAGE_OPTIONS,
    MODEL_OPTIONS,
    TERMINAL_WM_CLASSES,
    hotkeyLabel,
    languageShortLabel,
} from './constants.js';

const PASTE_DELAY_MS = 80;
const KEY_STEP_MS = 15;
const SUBMIT_DELAY_MS = 90;
const KEYCODE_LEFTCTRL = 29;
const KEYCODE_LEFTSHIFT = 42;
const KEYCODE_V = 47;
const KEYCODE_ENTER = 28;
const OSD_HIDE_DELAY_MS = 1400;
const OSD_BOTTOM_OFFSET_PX = 96;
const OSD_ENTER_MS = 180;
const OSD_EXIT_MS = 220;
const EQ_TICK_MS = 130;
const EQ_BAR_PATTERNS = [
    [5, 13, 8, 11],
    [11, 7, 15, 6],
    [7, 15, 10, 14],
    [13, 9, 6, 12],
];

const DAEMON_SYNC_KEYS = new Set([
    'hotkey',
    'model-size',
    'language',
    'task',
    'max-recording-seconds',
    'activation-mode',
    'device',
    'compute-type',
    'custom-vocabulary',
    'corrections-json',
    'noise-filter',
    'vad-min-silence-ms',
]);

const PARTIAL_PREVIEW_MAX_CHARS = 48;

export default class ZavoxExtension extends Extension {
    enable() {
        this._settings = this.getSettings();
        this._daemonPresent = false;
        this._state = 'offline';
        this._timeouts = new Set();
        this._dbusSignals = [];
        this._virtualKeyboard = null;
        this._eqTimerId = 0;
        this._eqStep = 0;
        this._osdHideId = 0;
        this._languageItems = new Map();
        this._modelItems = new Map();

        this._buildPanelIndicator();
        this._buildOsdPill();
        this._connectSettings();
        this._watchDaemon();
    }

    disable() {
        this._stopListeningAnimation();
        this._clearTimeouts();

        if (this._nameWatcherId) {
            Gio.bus_unwatch_name(this._nameWatcherId);
            this._nameWatcherId = 0;
        }

        for (const subId of this._dbusSignals)
            Gio.DBus.session.signal_unsubscribe(subId);
        this._dbusSignals = [];

        if (this._settingsChangedId && this._settings) {
            this._settings.disconnect(this._settingsChangedId);
            this._settingsChangedId = 0;
        }

        if (this._osd) {
            this._osd.remove_all_transitions();
            Main.layoutManager.removeChrome(this._osd);
            this._osd.destroy();
            this._osd = null;
        }

        if (this._indicator) {
            this._indicator.destroy();
            this._indicator = null;
        }

        this._languageItems.clear();
        this._modelItems.clear();
        this._virtualKeyboard = null;
        this._settings = null;
    }

    _buildPanelIndicator() {
        this._indicator = new PanelMenu.Button(0.0, this.metadata.name, false);

        this._panelBox = new St.BoxLayout({style_class: 'zavox-panel-box'});
        this._panelDot = new St.Widget({
            style_class: 'zavox-panel-dot',
            y_align: Clutter.ActorAlign.CENTER,
            visible: false,
        });
        this._panelIcon = new St.Icon({
            icon_name: 'audio-input-microphone-symbolic',
            style_class: 'system-status-icon zavox-panel-offline',
        });
        this._panelLabel = new St.Label({
            text: '',
            style_class: 'zavox-panel-label',
            y_align: Clutter.ActorAlign.CENTER,
            visible: false,
        });

        this._panelBox.add_child(this._panelDot);
        this._panelBox.add_child(this._panelIcon);
        this._panelBox.add_child(this._panelLabel);
        this._indicator.add_child(this._panelBox);

        this._statusItem = new PopupMenu.PopupMenuItem(_('Daemon offline — start zavox.service'), {
            reactive: false,
        });
        this._indicator.menu.addMenuItem(this._statusItem);
        this._indicator.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        this._toggleItem = new PopupMenu.PopupMenuItem(_('Start Listening'));
        this._toggleItem.connect('activate', () => this._toggleListening());
        this._indicator.menu.addMenuItem(this._toggleItem);

        this._translateSwitch = new PopupMenu.PopupSwitchMenuItem(
            _('Translate to English'),
            this._settings.get_string('task') === 'translate'
        );
        this._translateSwitch.connect('toggled', (_item, active) => {
            this._settings?.set_string('task', active ? 'translate' : 'transcribe');
        });
        this._indicator.menu.addMenuItem(this._translateSwitch);

        this._buildSubmenus();

        this._autoPasteSwitch = new PopupMenu.PopupSwitchMenuItem(
            _('Auto-paste on release'),
            this._settings.get_boolean('auto-paste')
        );
        this._autoPasteSwitch.connect('toggled', (_item, state) => {
            this._settings?.set_boolean('auto-paste', state);
        });
        this._indicator.menu.addMenuItem(this._autoPasteSwitch);

        this._autoSubmitSwitch = new PopupMenu.PopupSwitchMenuItem(
            _('Auto-press Enter after paste'),
            this._settings.get_boolean('auto-submit')
        );
        this._autoSubmitSwitch.connect('toggled', (_item, state) => {
            this._settings?.set_boolean('auto-submit', state);
        });
        this._indicator.menu.addMenuItem(this._autoSubmitSwitch);

        this._indicator.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        const prefsItem = new PopupMenu.PopupMenuItem(_('Preferences…'));
        prefsItem.connect('activate', () => this.openPreferences());
        this._indicator.menu.addMenuItem(prefsItem);

        Main.panel.addToStatusArea(this.uuid, this._indicator);
        this._syncMenuOrnaments();
    }

    _buildSubmenus() {
        const langMenu = new PopupMenu.PopupSubMenuMenuItem(_('Spoken Language'));
        for (const opt of LANGUAGE_OPTIONS) {
            const item = new PopupMenu.PopupMenuItem(opt.label);
            item.connect('activate', () => this._settings?.set_string('language', opt.id));
            langMenu.menu.addMenuItem(item);
            this._languageItems.set(opt.id, item);
        }
        this._indicator.menu.addMenuItem(langMenu);

        const modelMenu = new PopupMenu.PopupSubMenuMenuItem(_('Whisper Model'));
        for (const opt of MODEL_OPTIONS) {
            const item = new PopupMenu.PopupMenuItem(opt.label);
            item.connect('activate', () => this._settings?.set_string('model-size', opt.id));
            modelMenu.menu.addMenuItem(item);
            this._modelItems.set(opt.id, item);
        }
        this._indicator.menu.addMenuItem(modelMenu);
    }

    _syncMenuOrnaments() {
        if (!this._settings)
            return;

        const lang = this._settings.get_string('language');
        for (const [id, item] of this._languageItems)
            item.setOrnament(id === lang ? PopupMenu.Ornament.DOT : PopupMenu.Ornament.NONE);

        const model = this._settings.get_string('model-size');
        for (const [id, item] of this._modelItems)
            item.setOrnament(id === model ? PopupMenu.Ornament.DOT : PopupMenu.Ornament.NONE);

        const isTranslate = this._settings.get_string('task') === 'translate';
        if (this._translateSwitch && this._translateSwitch.state !== isTranslate)
            this._translateSwitch.setToggleState(isTranslate);

        const autoPaste = this._settings.get_boolean('auto-paste');
        if (this._autoPasteSwitch && this._autoPasteSwitch.state !== autoPaste)
            this._autoPasteSwitch.setToggleState(autoPaste);

        const autoSubmit = this._settings.get_boolean('auto-submit');
        if (this._autoSubmitSwitch && this._autoSubmitSwitch.state !== autoSubmit)
            this._autoSubmitSwitch.setToggleState(autoSubmit);
    }

    _buildOsdPill() {
        this._osd = new St.BoxLayout({
            style_class: 'zavox-pill',
            visible: false,
            reactive: false,
            can_focus: false,
            opacity: 0,
        });

        this._osdDot = new St.Widget({
            style_class: 'zavox-pill-dot',
            y_align: Clutter.ActorAlign.CENTER,
            visible: false,
        });

        this._osdIcon = new St.Icon({
            icon_name: 'audio-input-microphone-symbolic',
            style_class: 'zavox-pill-icon',
        });

        this._eqBox = new St.BoxLayout({
            style_class: 'zavox-eq-box',
            y_align: Clutter.ActorAlign.CENTER,
            visible: false,
        });
        this._eqBars = [];
        for (let i = 0; i < 4; i++) {
            const bar = new St.Widget({
                style_class: 'zavox-eq-bar',
                height: 8,
                y_align: Clutter.ActorAlign.CENTER,
            });
            this._eqBars.push(bar);
            this._eqBox.add_child(bar);
        }

        this._osdLabel = new St.Label({
            text: '',
            style_class: 'zavox-pill-label',
            y_align: Clutter.ActorAlign.CENTER,
        });

        this._osd.add_child(this._osdDot);
        this._osd.add_child(this._osdIcon);
        this._osd.add_child(this._osdLabel);
        this._osd.add_child(this._eqBox);

        Main.layoutManager.addChrome(this._osd, {
            affectsInputRegion: false,
            trackFullscreen: true,
        });
    }

    _connectSettings() {
        this._settingsChangedId = this._settings.connect('changed', (_settings, key) => {
            this._syncMenuOrnaments();
            if (DAEMON_SYNC_KEYS.has(key))
                this._pushConfigToDaemon();
            if (this._daemonPresent && this._state === 'idle')
                this._updateStatusDisplay('idle', '');
        });
    }

    _watchDaemon() {
        this._dbusSignals.push(
            Gio.DBus.session.signal_subscribe(
                DBUS_NAME,
                DBUS_IFACE,
                'StateChanged',
                DBUS_PATH,
                null,
                Gio.DBusSignalFlags.NONE,
                (_conn, _sender, _path, _iface, _signal, params) => {
                    const [state, detail] = params.deepUnpack();
                    this._onStateChanged(state, detail);
                }
            )
        );

        this._dbusSignals.push(
            Gio.DBus.session.signal_subscribe(
                DBUS_NAME,
                DBUS_IFACE,
                'TranscriptReady',
                DBUS_PATH,
                null,
                Gio.DBusSignalFlags.NONE,
                (_conn, _sender, _path, _iface, _signal, params) => {
                    const [text] = params.deepUnpack();
                    this._deliverTranscript(text);
                }
            )
        );

        this._dbusSignals.push(
            Gio.DBus.session.signal_subscribe(
                DBUS_NAME,
                DBUS_IFACE,
                'PartialTranscript',
                DBUS_PATH,
                null,
                Gio.DBusSignalFlags.NONE,
                (_conn, _sender, _path, _iface, _signal, params) => {
                    const [text] = params.deepUnpack();
                    this._onPartialTranscript(text);
                }
            )
        );

        this._dbusSignals.push(
            Gio.DBus.session.signal_subscribe(
                DBUS_NAME,
                DBUS_IFACE,
                'ErrorOccurred',
                DBUS_PATH,
                null,
                Gio.DBusSignalFlags.NONE,
                (_conn, _sender, _path, _iface, _signal, params) => {
                    const [_code, message] = params.deepUnpack();
                    this._showTransientOsd('error', message || _('Transcription error'));
                }
            )
        );

        this._nameWatcherId = Gio.bus_watch_name(
            Gio.BusType.SESSION,
            DBUS_NAME,
            Gio.BusNameWatcherFlags.NONE,
            () => {
                this._daemonPresent = true;
                this._pushConfigToDaemon();
                this._fetchDaemonStatus();
            },
            () => {
                this._daemonPresent = false;
                this._onStateChanged('offline', '');
            }
        );
    }

    _callDaemon(methodName, parameters = null, onReply = null) {
        Gio.DBus.session.call(
            DBUS_NAME,
            DBUS_PATH,
            DBUS_IFACE,
            methodName,
            parameters,
            null,
            Gio.DBusCallFlags.NONE,
            5000,
            null,
            (conn, res) => {
                try {
                    const reply = conn.call_finish(res);
                    if (onReply)
                        onReply(reply);
                } catch (err) {
                    logError(err, `Zavox D-Bus call ${methodName} failed`);
                }
            }
        );
    }

    _fetchDaemonStatus() {
        this._callDaemon('GetStatus', null, reply => {
            const [state, _model, _hotkey, lastError] = reply.deepUnpack();
            this._onStateChanged(state, lastError);
        });
    }

    _pushConfigToDaemon() {
        if (!this._daemonPresent || !this._settings)
            return;

        const model = this._settings.get_string('model-size');
        const hotkey = this._settings.get_string('hotkey');
        const language = this._settings.get_string('language');
        const task = this._settings.get_string('task');
        const maxDuration = this._settings.get_double('max-recording-seconds');
        const activationMode = this._settings.get_string('activation-mode');
        const device = this._settings.get_string('device');
        const computeType = this._settings.get_string('compute-type');
        const customVocab = this._settings.get_strv('custom-vocabulary');
        const correctionsJson = this._settings.get_string('corrections-json');
        const noiseFilter = this._settings.get_boolean('noise-filter');
        const vadMinSilenceMs = this._settings.get_int('vad-min-silence-ms');

        this._callDaemon(
            'SetConfig',
            new GLib.Variant('(ssssdssssassbi)', [
                model,
                hotkey,
                language,
                task,
                maxDuration,
                activationMode,
                device,
                computeType,
                customVocab,
                correctionsJson,
                noiseFilter,
                vadMinSilenceMs,
            ])
        );
    }

    _toggleListening() {
        if (!this._daemonPresent) {
            this._showTransientOsd('error', _('Daemon offline'));
            return;
        }
        if (this._state === 'listening')
            this._callDaemon('StopRecording');
        else if (this._state === 'idle')
            this._callDaemon('StartRecording');
    }

    _onPartialTranscript(text) {
        if (this._state !== 'listening' || !this._osd || !this._osd.visible)
            return;
        const cleaned = (text ?? '').trim();
        if (!cleaned)
            return;
        const truncated = cleaned.length > PARTIAL_PREVIEW_MAX_CHARS
            ? `${cleaned.slice(0, PARTIAL_PREVIEW_MAX_CHARS - 1)}…`
            : cleaned;
        this._osdLabel.text = _('Listening') + ` · “${truncated}”`;
    }

    _onStateChanged(state, detail) {
        this._state = state;
        this._updateStatusDisplay(state, detail);
    }

    _updateStatusDisplay(state, detail) {
        if (!this._panelIcon || !this._statusItem || !this._settings)
            return;

        const hotkey = hotkeyLabel(this._settings.get_string('hotkey'));
        const model = this._settings.get_string('model-size');
        const lang = languageShortLabel(this._settings.get_string('language'));
        const mode = this._settings.get_string('activation-mode');
        const actionVerb = mode === 'toggle' ? _('Press') : _('Hold');
        const isTranslate = this._settings.get_string('task') === 'translate' && !model.endsWith('.en');
        const modeTag = isTranslate ? `${lang} → EN` : lang;

        this._panelIcon.remove_style_class_name('zavox-panel-listening');
        this._panelIcon.remove_style_class_name('zavox-panel-transcribing');
        this._panelIcon.remove_style_class_name('zavox-panel-offline');
        this._panelBox.remove_style_class_name('zavox-panel-active-listening');
        this._panelBox.remove_style_class_name('zavox-panel-active-transcribing');
        this._panelDot.visible = false;

        if (state === 'listening') {
            this._panelIcon.add_style_class_name('zavox-panel-listening');
            this._panelBox.add_style_class_name('zavox-panel-active-listening');
            this._panelDot.visible = true;
            this._panelLabel.text = _('Listening');
            this._panelLabel.visible = true;
            this._statusItem.label.text = mode === 'toggle'
                ? _(`Listening (${modeTag})… press ${hotkey} to stop`)
                : _(`Listening (${modeTag})… release ${hotkey}`);
            this._toggleItem.label.text = _('Stop Listening');
            this._showOsd('listening', _(`Listening (${modeTag})…`));
        } else if (state === 'transcribing') {
            this._panelIcon.add_style_class_name('zavox-panel-transcribing');
            this._panelBox.add_style_class_name('zavox-panel-active-transcribing');
            this._panelLabel.text = isTranslate ? _('Translating…') : _('Transcribing…');
            this._panelLabel.visible = true;
            this._statusItem.label.text = isTranslate
                ? _('Translating to English…')
                : _('Transcribing with faster-whisper…');
            this._toggleItem.label.text = _('Working…');
            this._showOsd(
                'transcribing',
                isTranslate ? _('Translating to English…') : _('Transcribing…')
            );
        } else if (state === 'loading') {
            this._panelLabel.text = _('Loading…');
            this._panelLabel.visible = true;
            this._statusItem.label.text = _(`Loading ${model}…`);
            this._toggleItem.label.text = _('Loading model…');
            this._showOsd('transcribing', _(`Loading ${model}…`));
        } else if (state === 'idle') {
            this._panelLabel.visible = false;
            this._statusItem.label.text = _(`Ready · ${model} · ${modeTag} · ${actionVerb} ${hotkey}`);
            this._toggleItem.label.text = _('Start Listening');
            if (!this._osdHideId)
                this._hideOsd();
        } else if (state === 'error') {
            this._panelLabel.visible = false;
            this._statusItem.label.text = _(`Error: ${detail || 'Check logs'}`);
            this._toggleItem.label.text = _('Start Listening');
            this._showTransientOsd('error', detail || _('Error'));
        } else {
            this._panelIcon.add_style_class_name('zavox-panel-offline');
            this._panelLabel.visible = false;
            this._statusItem.label.text = _('Daemon offline — systemctl --user start zavox');
            this._toggleItem.label.text = _('Daemon Offline');
            this._hideOsd();
        }
    }

    _showOsd(mode, text) {
        if (!this._osd || !this._settings?.get_boolean('show-osd'))
            return;

        this._cancelOsdHideTimeout();
        this._osd.remove_all_transitions();

        this._osd.remove_style_class_name('zavox-pill-listening');
        this._osd.remove_style_class_name('zavox-pill-transcribing');
        this._osd.remove_style_class_name('zavox-pill-ready');
        this._osd.remove_style_class_name('zavox-pill-error');

        this._osdIcon.remove_style_class_name('zavox-pill-icon-listening');
        this._osdIcon.remove_style_class_name('zavox-pill-icon-transcribing');
        this._osdIcon.remove_style_class_name('zavox-pill-icon-ready');
        this._osdIcon.remove_style_class_name('zavox-pill-icon-error');

        this._osd.add_style_class_name(`zavox-pill-${mode}`);
        this._osdIcon.add_style_class_name(`zavox-pill-icon-${mode}`);
        this._osdLabel.text = text;

        if (mode === 'listening') {
            this._osdDot.visible = true;
            this._eqBox.visible = true;
            this._startListeningAnimation();
        } else {
            this._stopListeningAnimation();
            this._osdDot.visible = false;
            this._eqBox.visible = false;
        }

        const wasHidden = !this._osd.visible;
        this._osd.visible = true;
        this._positionOsd();

        if (wasHidden) {
            this._osd.opacity = 0;
            this._osd.translation_y = 14;
        }
        this._osd.ease({
            opacity: 255,
            translation_y: 0,
            duration: OSD_ENTER_MS,
            mode: Clutter.AnimationMode.EASE_OUT_QUAD,
        });
    }

    _positionOsd() {
        const monitor = Main.layoutManager.primaryMonitor;
        if (!monitor || !this._osd)
            return;

        const x = Math.round(monitor.x + (monitor.width - this._osd.width) / 2);
        const y = Math.round(monitor.y + monitor.height - this._osd.height - OSD_BOTTOM_OFFSET_PX);
        this._osd.set_position(x, y);
    }

    _startListeningAnimation() {
        if (this._eqTimerId)
            return;

        this._eqTimerId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, EQ_TICK_MS, () => {
            if (!this._osd || this._state !== 'listening') {
                this._eqTimerId = 0;
                return GLib.SOURCE_REMOVE;
            }
            const pattern = EQ_BAR_PATTERNS[this._eqStep % EQ_BAR_PATTERNS.length];
            for (let i = 0; i < this._eqBars.length; i++) {
                this._eqBars[i].ease({
                    height: pattern[i],
                    duration: EQ_TICK_MS - 20,
                    mode: Clutter.AnimationMode.EASE_IN_OUT_QUAD,
                });
            }
            if (this._osdDot) {
                this._osdDot.ease({
                    opacity: this._eqStep % 2 === 0 ? 110 : 255,
                    duration: EQ_TICK_MS,
                    mode: Clutter.AnimationMode.EASE_IN_OUT_QUAD,
                });
            }
            if (this._panelDot)
                this._panelDot.opacity = this._eqStep % 2 === 0 ? 120 : 255;

            this._eqStep++;
            return GLib.SOURCE_CONTINUE;
        });
    }

    _stopListeningAnimation() {
        if (this._eqTimerId) {
            GLib.source_remove(this._eqTimerId);
            this._eqTimerId = 0;
        }
        if (this._osdDot) {
            this._osdDot.remove_all_transitions();
            this._osdDot.opacity = 255;
        }
        if (this._panelDot)
            this._panelDot.opacity = 255;
        for (const bar of this._eqBars ?? [])
            bar.remove_all_transitions();
    }

    _showTransientOsd(mode, text) {
        this._showOsd(mode, text);
        this._cancelOsdHideTimeout();
        this._osdHideId = this._scheduleTimeout(OSD_HIDE_DELAY_MS, () => {
            this._osdHideId = 0;
            this._hideOsd();
        });
    }

    _hideOsd() {
        this._stopListeningAnimation();
        this._cancelOsdHideTimeout();
        if (!this._osd || !this._osd.visible)
            return;

        this._osd.remove_all_transitions();
        this._osd.ease({
            opacity: 0,
            translation_y: 8,
            duration: OSD_EXIT_MS,
            mode: Clutter.AnimationMode.EASE_IN_QUAD,
            onComplete: () => {
                if (this._osd) {
                    this._osd.visible = false;
                    this._osd.translation_y = 0;
                }
            },
        });
    }

    _cancelOsdHideTimeout() {
        if (this._osdHideId) {
            GLib.source_remove(this._osdHideId);
            this._timeouts.delete(this._osdHideId);
            this._osdHideId = 0;
        }
    }

    _deliverTranscript(text) {
        const cleaned = (text ?? '').trim();
        if (!cleaned) {
            this._showTransientOsd('error', _('No speech detected'));
            return;
        }

        const clipboard = St.Clipboard.get_default();
        clipboard.set_text(St.ClipboardType.CLIPBOARD, cleaned);
        clipboard.set_text(St.ClipboardType.PRIMARY, cleaned);

        if (!this._settings?.get_boolean('auto-paste')) {
            this._showTransientOsd('ready', _('✓ Copied to clipboard'));
            return;
        }

        this._scheduleTimeout(PASTE_DELAY_MS, () => {
            this._sendPasteShortcut();
            if (this._settings?.get_boolean('auto-submit')) {
                this._scheduleTimeout(SUBMIT_DELAY_MS, () => {
                    this._sendKeyCombo([KEYCODE_ENTER]);
                    this._showTransientOsd('ready', _('✓ Submitted'));
                });
            } else {
                this._showTransientOsd('ready', _('✓ Pasted'));
            }
        });
    }

    _ensureVirtualKeyboard() {
        if (!this._virtualKeyboard) {
            const seat = Clutter.get_default_backend().get_default_seat();
            this._virtualKeyboard = seat.create_virtual_device(
                Clutter.InputDeviceType.KEYBOARD_DEVICE
            );
        }
        return this._virtualKeyboard;
    }

    _isTerminalFocused() {
        const focusWin = global.display.focus_window;
        if (!focusWin)
            return false;
        const wmClass = (focusWin.get_wm_class() ?? '').toLowerCase();
        const wmInstance = (focusWin.get_wm_class_instance?.() ?? '').toLowerCase();
        return TERMINAL_WM_CLASSES.has(wmClass) || TERMINAL_WM_CLASSES.has(wmInstance);
    }

    _sendPasteShortcut() {
        if (this._isTerminalFocused())
            this._sendKeyCombo([KEYCODE_LEFTCTRL, KEYCODE_LEFTSHIFT, KEYCODE_V]);
        else
            this._sendKeyCombo([KEYCODE_LEFTCTRL, KEYCODE_V]);
    }

    _sendKeyCombo(keycodes) {
        const vkbd = this._ensureVirtualKeyboard();
        if (keycodes.length === 0)
            return;

        if (keycodes.length === 1) {
            vkbd.notify_key(GLib.get_monotonic_time(), keycodes[0], Clutter.KeyState.PRESSED);
            this._scheduleTimeout(KEY_STEP_MS, () => {
                vkbd.notify_key(GLib.get_monotonic_time(), keycodes[0], Clutter.KeyState.RELEASED);
            });
            return;
        }

        // Use notify_key (evdev hardware keycodes) so Mutter updates XKB modifier state
        // properly for both native Wayland and XWayland/Electron apps.
        const modifiers = keycodes.slice(0, -1);
        const mainKey = keycodes[keycodes.length - 1];
        const t0 = GLib.get_monotonic_time();
        for (const mod of modifiers)
            vkbd.notify_key(t0, mod, Clutter.KeyState.PRESSED);

        this._scheduleTimeout(KEY_STEP_MS, () => {
            vkbd.notify_key(GLib.get_monotonic_time(), mainKey, Clutter.KeyState.PRESSED);
            this._scheduleTimeout(KEY_STEP_MS, () => {
                vkbd.notify_key(GLib.get_monotonic_time(), mainKey, Clutter.KeyState.RELEASED);
                this._scheduleTimeout(KEY_STEP_MS, () => {
                    const tRel = GLib.get_monotonic_time();
                    for (let i = modifiers.length - 1; i >= 0; i--)
                        vkbd.notify_key(tRel, modifiers[i], Clutter.KeyState.RELEASED);
                });
            });
        });
    }

    _scheduleTimeout(delayMs, callback) {
        let id = 0;
        id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, delayMs, () => {
            this._timeouts.delete(id);
            callback();
            return GLib.SOURCE_REMOVE;
        });
        this._timeouts.add(id);
        return id;
    }

    _clearTimeouts() {
        for (const id of this._timeouts)
            GLib.source_remove(id);
        this._timeouts.clear();
        this._osdHideId = 0;
    }
}
