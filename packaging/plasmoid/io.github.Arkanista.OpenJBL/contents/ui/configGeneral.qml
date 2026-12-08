import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami
import "i18n.js" as I18n

KCM.SimpleKCM {
    id: configRoot

    property alias cfg_panelShowIcon: panelShowIcon.checked
    property alias cfg_panelShowLeftBattery: panelShowLeftBattery.checked
    property alias cfg_panelShowRightBattery: panelShowRightBattery.checked
    property alias cfg_panelShowCaseBattery: panelShowCaseBattery.checked
    property alias cfg_panelShowStatus: panelShowStatus.checked
    property alias cfg_panelShowAncMode: panelShowAncMode.checked
    property alias cfg_panelShowDeviceName: panelShowDeviceName.checked
    property alias cfg_panelShowVolume: panelShowVolume.checked

    property alias cfg_popupShowStatus: popupShowStatus.checked
    property alias cfg_popupShowLeftBattery: popupShowLeftBattery.checked
    property alias cfg_popupShowRightBattery: popupShowRightBattery.checked
    property alias cfg_popupShowCaseBattery: popupShowCaseBattery.checked
    property alias cfg_popupShowAncControls: popupShowAncControls.checked
    property alias cfg_popupShowAudio: popupShowAudio.checked
    property alias cfg_popupShowDeviceInfo: popupShowDeviceInfo.checked
    property alias cfg_popupShowLastUpdated: popupShowLastUpdated.checked

    property alias cfg_pollIntervalSec: pollIntervalSec.value
    property alias cfg_allowStandaloneProbe: allowStandaloneProbe.checked
    property string cfg_language: "auto"

    readonly property var languageCodes: ["auto", "en", "pl"]
    readonly property string effectiveLang: I18n.resolveLang(cfg_language, Qt.locale().name)

    function tr(key) {
        return I18n.tr(effectiveLang, key);
    }

    function syncLanguageCombo() {
        var idx = languageCodes.indexOf(cfg_language);
        languageCombo.currentIndex = idx >= 0 ? idx : 0;
    }

    onCfg_languageChanged: syncLanguageCombo()
    Component.onCompleted: syncLanguageCombo()

    Kirigami.FormLayout {
        Kirigami.Separator {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: configRoot.tr("cfg_section_panel")
        }

        QQC2.CheckBox {
            id: panelShowIcon
            text: configRoot.tr("cfg_panel_icon")
        }
        QQC2.CheckBox {
            id: panelShowLeftBattery
            text: configRoot.tr("cfg_panel_left")
        }
        QQC2.CheckBox {
            id: panelShowRightBattery
            text: configRoot.tr("cfg_panel_right")
        }
        QQC2.CheckBox {
            id: panelShowCaseBattery
            text: configRoot.tr("cfg_panel_case")
        }
        QQC2.CheckBox {
            id: panelShowStatus
            text: configRoot.tr("cfg_panel_status")
        }
        QQC2.CheckBox {
            id: panelShowAncMode
            text: configRoot.tr("cfg_panel_anc")
        }
        QQC2.CheckBox {
            id: panelShowDeviceName
            text: configRoot.tr("cfg_panel_device")
        }
        QQC2.CheckBox {
            id: panelShowVolume
            text: configRoot.tr("cfg_panel_volume")
        }

        Kirigami.Separator {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: configRoot.tr("cfg_section_popup")
        }

        QQC2.CheckBox {
            id: popupShowStatus
            text: configRoot.tr("cfg_popup_status")
        }
        QQC2.CheckBox {
            id: popupShowLeftBattery
            text: configRoot.tr("cfg_popup_left")
        }
        QQC2.CheckBox {
            id: popupShowRightBattery
            text: configRoot.tr("cfg_popup_right")
        }
        QQC2.CheckBox {
            id: popupShowCaseBattery
            text: configRoot.tr("cfg_popup_case")
        }
        QQC2.CheckBox {
            id: popupShowAncControls
            text: configRoot.tr("cfg_popup_anc")
        }
        QQC2.CheckBox {
            id: popupShowAudio
            text: configRoot.tr("cfg_popup_audio")
        }
        QQC2.CheckBox {
            id: popupShowDeviceInfo
            text: configRoot.tr("cfg_popup_device")
        }
        QQC2.CheckBox {
            id: popupShowLastUpdated
            text: configRoot.tr("cfg_popup_updated")
        }

        Kirigami.Separator {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: configRoot.tr("cfg_section_general")
        }

        QQC2.SpinBox {
            id: pollIntervalSec
            Kirigami.FormData.label: configRoot.tr("cfg_poll_interval")
            from: 2
            to: 60
            stepSize: 1
        }

        QQC2.CheckBox {
            id: allowStandaloneProbe
            text: configRoot.tr("cfg_allow_probe")
        }

        QQC2.ComboBox {
            id: languageCombo
            Kirigami.FormData.label: configRoot.tr("cfg_language")
            model: [
                configRoot.tr("lang_auto"),
                configRoot.tr("lang_en"),
                configRoot.tr("lang_pl")
            ]
            onActivated: function(index) {
                var code = configRoot.languageCodes[index] || "auto";
                configRoot.cfg_language = code;
            }
        }
    }
}
