.pragma library

var STRINGS = {
    en: {
        status_connected: "Connected",
        status_in_case: "In case / Standby",
        status_hid_open: "USB HID Open",
        status_disconnected: "Disconnected",
        status_permission_denied: "HID Permission Denied",
        status_demo: "Preview Mode (Demo)",

        short_left: "L",
        short_right: "R",
        short_case: "C",
        left_earbud: "Left Earbud",
        right_earbud: "Right Earbud",
        charging_case: "Charging Case",
        batt_in_case: "In case",
        batt_no_reading: "No reading",
        batt_connected: "Connected",

        section_battery: "Battery Status",
        section_anc: "Noise Control (ANC)",
        section_audio: "USB Audio (ALSA)",
        section_device: "Device Info",

        anc_anc: "ANC",
        anc_ambient_aware: "Ambient Aware",
        anc_talk_thru: "TalkThru",
        anc_off: "Off",
        anc_unknown: "Unknown",
        anc_short_anc: "ANC",
        anc_short_ambient_aware: "Amb",
        anc_short_talk_thru: "Talk",
        anc_short_off: "Off",
        anc_short_unknown: "--",

        audio_card: "Card",
        audio_output: "Headphones",
        audio_mic: "Microphone",
        audio_muted: "Muted",
        audio_unavailable: "Audio card unavailable",

        info_chip: "Chip",
        info_firmware: "Firmware",
        info_hidraw: "HID Path",
        info_source: "Source",
        source_app: "OpenJBL App",
        source_probe: "Direct Probe",
        source_none: "Idle",
        last_updated: "Updated",
        never: "--",

        btn_refresh: "Refresh",
        btn_open_app: "Open OpenJBL",
        hint_disconnected: "Connect a compatible JBL USB device or open OpenJBL.",
        hint_permission: "USB-HID permission denied. Open OpenJBL -> Help to install the udev rule.",

        cfg_section_panel: "Panel Display (Compact)",
        cfg_panel_icon: "JBL icon",
        cfg_panel_left: "Left earbud battery",
        cfg_panel_right: "Right earbud battery",
        cfg_panel_case: "Charging case battery",
        cfg_panel_status: "Connection status badge",
        cfg_panel_anc: "Active ANC mode",
        cfg_panel_device: "Device name",
        cfg_panel_volume: "USB audio volume",

        cfg_section_popup: "Popup Details",
        cfg_popup_status: "Connection status badge",
        cfg_popup_left: "Left earbud battery card",
        cfg_popup_right: "Right earbud battery card",
        cfg_popup_case: "Charging case battery card",
        cfg_popup_anc: "Noise Control (ANC) switcher",
        cfg_popup_audio: "USB audio volume & mic levels",
        cfg_popup_device: "Device info (chip, firmware, HID path)",
        cfg_popup_updated: "Last updated timestamp",

        cfg_section_general: "General & Polling",
        cfg_poll_interval: "Refresh interval (seconds)",
        cfg_allow_probe: "Read USB HID directly when OpenJBL window is closed",
        cfg_language: "Widget language",
        lang_auto: "System default",
        lang_en: "English",
        lang_pl: "Polski"
    },
    pl: {
        status_connected: "Połączono",
        status_in_case: "W etui / Czuwanie",
        status_hid_open: "USB HID otwarty",
        status_disconnected: "Rozłączono",
        status_permission_denied: "Brak uprawnień HID",
        status_demo: "Tryb podglądu (Demo)",

        short_left: "L",
        short_right: "P",
        short_case: "E",
        left_earbud: "Lewa słuchawka",
        right_earbud: "Prawa słuchawka",
        charging_case: "Etui do ładowania",
        batt_in_case: "W etui",
        batt_no_reading: "Brak odczytu",
        batt_connected: "Połączono",

        section_battery: "Stan baterii",
        section_anc: "Redukcja hałasu (ANC)",
        section_audio: "Dźwięk USB (ALSA)",
        section_device: "Informacje o urządzeniu",

        anc_anc: "ANC",
        anc_ambient_aware: "Ambient Aware",
        anc_talk_thru: "TalkThru",
        anc_off: "Wyłączone",
        anc_unknown: "Nieznany",
        anc_short_anc: "ANC",
        anc_short_ambient_aware: "Amb",
        anc_short_talk_thru: "Talk",
        anc_short_off: "Off",
        anc_short_unknown: "--",

        audio_card: "Karta",
        audio_output: "Słuchawki",
        audio_mic: "Mikrofon",
        audio_muted: "Wycisz.",
        audio_unavailable: "Karta audio niedostępna",

        info_chip: "Układ",
        info_firmware: "Firmware",
        info_hidraw: "Ścieżka HID",
        info_source: "Źródło",
        source_app: "Aplikacja OpenJBL",
        source_probe: "Bezpośredni odczyt",
        source_none: "Bezczynny",
        last_updated: "Aktualizacja",
        never: "--",

        btn_refresh: "Odśwież",
        btn_open_app: "Otwórz OpenJBL",
        hint_disconnected: "Podłącz kompatybilne urządzenie JBL USB lub otwórz OpenJBL.",
        hint_permission: "Brak uprawnień USB-HID. Otwórz OpenJBL -> Pomoc, aby zainstalować regułę udev.",

        cfg_section_panel: "Wyświetlanie na panelu",
        cfg_panel_icon: "Ikona JBL",
        cfg_panel_left: "Bateria lewej słuchawki",
        cfg_panel_right: "Bateria prawej słuchawki",
        cfg_panel_case: "Bateria etui do ładowania",
        cfg_panel_status: "Status połączenia",
        cfg_panel_anc: "Aktywny tryb ANC",
        cfg_panel_device: "Nazwa urządzenia",
        cfg_panel_volume: "Głośność USB audio",

        cfg_section_popup: "Szczegóły w oknie",
        cfg_popup_status: "Status połączenia",
        cfg_popup_left: "Karta baterii lewej słuchawki",
        cfg_popup_right: "Karta baterii prawej słuchawki",
        cfg_popup_case: "Karta baterii etui",
        cfg_popup_anc: "Sterowanie trybem ANC",
        cfg_popup_audio: "Poziom głośności i mikrofonu USB",
        cfg_popup_device: "Informacje o urządzeniu (układ, firmware, HID)",
        cfg_popup_updated: "Czas ostatniej aktualizacji",

        cfg_section_general: "Ogólne i odświeżanie",
        cfg_poll_interval: "Interwał odświeżania (sekundy)",
        cfg_allow_probe: "Odczytuj USB HID bezpośrednio, gdy okno OpenJBL jest zamknięte",
        cfg_language: "Język widżetu",
        lang_auto: "Domyślny systemu",
        lang_en: "English",
        lang_pl: "Polski"
    }
};

function resolveLang(setting, localeName) {
    if (setting === "pl" || setting === "en") {
        return setting;
    }
    var loc = (localeName || "").toLowerCase();
    if (loc.indexOf("pl") === 0) {
        return "pl";
    }
    return "en";
}

function tr(lang, key) {
    var table = STRINGS[lang] || STRINGS.en;
    if (table[key] !== undefined) {
        return table[key];
    }
    if (STRINGS.en[key] !== undefined) {
        return STRINGS.en[key];
    }
    return key;
}
