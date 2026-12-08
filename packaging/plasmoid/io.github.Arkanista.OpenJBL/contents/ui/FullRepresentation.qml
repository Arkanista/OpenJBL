import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.plasmoid

Item {
    id: fullRoot

    required property var rootItem

    readonly property bool showAnyBattery: (
        Plasmoid.configuration.popupShowLeftBattery
        || Plasmoid.configuration.popupShowRightBattery
        || Plasmoid.configuration.popupShowCaseBattery
    )
    readonly property bool ancInteractive: rootItem.demoMode || (rootItem.connected && rootItem.earbudsConnected)
    readonly property var batteryEntries: {
        var items = [];
        var r = fullRoot.rootItem;
        var inCaseOnly = (!r.demoMode && r.connected && !r.earbudsConnected && r.statusCode === "in_case");
        if (Plasmoid.configuration.popupShowLeftBattery) {
            items.push({
                label: r.tr("left_earbud"),
                value: r.battLeft,
                note: r.battLeft !== null ? r.tr("batt_connected") : (inCaseOnly ? r.tr("batt_in_case") : r.tr("batt_no_reading"))
            });
        }
        if (Plasmoid.configuration.popupShowRightBattery) {
            items.push({
                label: r.tr("right_earbud"),
                value: r.battRight,
                note: r.battRight !== null ? r.tr("batt_connected") : (inCaseOnly ? r.tr("batt_in_case") : r.tr("batt_no_reading"))
            });
        }
        if (Plasmoid.configuration.popupShowCaseBattery) {
            items.push({
                label: r.tr("charging_case"),
                value: r.battCase,
                note: r.battCase !== null ? r.tr("batt_connected") : r.tr("batt_no_reading")
            });
        }
        return items;
    }

    implicitWidth: Kirigami.Units.gridUnit * 22
    implicitHeight: mainColumn.implicitHeight + Kirigami.Units.largeSpacing * 2

    Layout.minimumWidth: Kirigami.Units.gridUnit * 19
    Layout.preferredWidth: Kirigami.Units.gridUnit * 22
    Layout.minimumHeight: mainColumn.implicitHeight + Kirigami.Units.largeSpacing * 2
    Layout.preferredHeight: implicitHeight

    ColumnLayout {
        id: mainColumn
        anchors {
            fill: parent
            margins: Kirigami.Units.largeSpacing
        }
        spacing: Kirigami.Units.mediumSpacing

        // Header
        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.mediumSpacing

            Image {
                source: fullRoot.rootItem.iconSource
                sourceSize.width: Kirigami.Units.iconSizes.medium
                sourceSize.height: Kirigami.Units.iconSizes.medium
                Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                Layout.preferredHeight: Kirigami.Units.iconSizes.medium
                fillMode: Image.PreserveAspectFit
                smooth: true
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                PlasmaComponents.Label {
                    text: fullRoot.rootItem.deviceName ? fullRoot.rootItem.deviceName : "OpenJBL"
                    font.bold: true
                    font.pointSize: Kirigami.Theme.defaultFont.pointSize + 2
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }

                Rectangle {
                    visible: Plasmoid.configuration.popupShowStatus
                    radius: height / 2
                    color: Qt.alpha(fullRoot.rootItem.statusColor(fullRoot.rootItem.statusCode), 0.16)
                    border.color: fullRoot.rootItem.statusColor(fullRoot.rootItem.statusCode)
                    border.width: 1
                    implicitWidth: hdrStatusLbl.implicitWidth + Kirigami.Units.smallSpacing * 2
                    implicitHeight: hdrStatusLbl.implicitHeight + 4

                    PlasmaComponents.Label {
                        id: hdrStatusLbl
                        anchors.centerIn: parent
                        text: fullRoot.rootItem.statusLabel()
                        font.pointSize: Kirigami.Theme.smallFont.pointSize
                        font.bold: true
                        color: fullRoot.rootItem.statusColor(fullRoot.rootItem.statusCode)
                    }
                }
            }

            PlasmaComponents.ToolButton {
                icon.name: "view-refresh"
                enabled: !fullRoot.rootItem.busy
                onClicked: fullRoot.rootItem.requestRefresh()
                PlasmaComponents.ToolTip.text: fullRoot.rootItem.tr("btn_refresh")
                PlasmaComponents.ToolTip.visible: hovered
            }

            PlasmaComponents.ToolButton {
                icon.name: "window-new"
                onClicked: fullRoot.rootItem.requestOpenApp()
                PlasmaComponents.ToolTip.text: fullRoot.rootItem.tr("btn_open_app")
                PlasmaComponents.ToolTip.visible: hovered
            }
        }

        // Permission or disconnected hint
        Rectangle {
            visible: fullRoot.rootItem.permissionDenied || (!fullRoot.rootItem.connected && !fullRoot.rootItem.demoMode)
            Layout.fillWidth: true
            radius: Kirigami.Units.smallSpacing
            color: fullRoot.rootItem.permissionDenied
                ? Qt.alpha("#F59E0B", 0.14)
                : Qt.alpha(Kirigami.Theme.textColor, 0.06)
            border.color: fullRoot.rootItem.permissionDenied
                ? Qt.alpha("#F59E0B", 0.5)
                : Qt.alpha(Kirigami.Theme.textColor, 0.12)
            border.width: 1
            implicitHeight: hintLbl.implicitHeight + Kirigami.Units.smallSpacing * 2

            PlasmaComponents.Label {
                id: hintLbl
                anchors.fill: parent
                anchors.margins: Kirigami.Units.smallSpacing
                wrapMode: Text.WordWrap
                font.pointSize: Kirigami.Theme.smallFont.pointSize
                text: fullRoot.rootItem.permissionDenied
                    ? fullRoot.rootItem.tr("hint_permission")
                    : fullRoot.rootItem.tr("hint_disconnected")
            }
        }

        // Battery Cards
        ColumnLayout {
            visible: fullRoot.showAnyBattery
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing

            PlasmaComponents.Label {
                text: fullRoot.rootItem.tr("section_battery")
                font.bold: true
                font.pointSize: Kirigami.Theme.smallFont.pointSize
                opacity: 0.75
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing

                Repeater {
                    model: fullRoot.batteryEntries

                    delegate: Rectangle {
                        required property var modelData
                        Layout.fillWidth: true
                        radius: Kirigami.Units.smallSpacing
                        color: Qt.alpha(Kirigami.Theme.textColor, 0.05)
                        border.color: Qt.alpha(fullRoot.rootItem.batteryColor(modelData.value), 0.45)
                        border.width: 1
                        implicitHeight: cardCol.implicitHeight + Kirigami.Units.mediumSpacing * 2

                        ColumnLayout {
                            id: cardCol
                            anchors.fill: parent
                            anchors.margins: Kirigami.Units.mediumSpacing
                            spacing: 4

                            PlasmaComponents.Label {
                                text: modelData.label
                                font.pointSize: Kirigami.Theme.smallFont.pointSize
                                opacity: 0.8
                                elide: Text.ElideRight
                                horizontalAlignment: Text.AlignHCenter
                                Layout.fillWidth: true
                            }

                            PlasmaComponents.Label {
                                text: fullRoot.rootItem.formatBattery(modelData.value)
                                font.bold: true
                                font.pointSize: Kirigami.Theme.defaultFont.pointSize + 4
                                color: fullRoot.rootItem.batteryColor(modelData.value)
                                horizontalAlignment: Text.AlignHCenter
                                Layout.fillWidth: true
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                height: 4
                                radius: 2
                                color: Qt.alpha(Kirigami.Theme.textColor, 0.14)

                                Rectangle {
                                    height: parent.height
                                    radius: 2
                                    color: fullRoot.rootItem.batteryColor(modelData.value)
                                    width: (modelData.value !== null && modelData.value !== undefined)
                                        ? Math.max(0, Math.min(1, Number(modelData.value) / 100.0)) * parent.width
                                        : 0
                                }
                            }

                            PlasmaComponents.Label {
                                text: modelData.note
                                font.pointSize: Kirigami.Theme.smallFont.pointSize - 1
                                opacity: 0.68
                                elide: Text.ElideRight
                                horizontalAlignment: Text.AlignHCenter
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }
        }

        // ANC Controls
        ColumnLayout {
            visible: Plasmoid.configuration.popupShowAncControls
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing

            RowLayout {
                Layout.fillWidth: true
                PlasmaComponents.Label {
                    text: fullRoot.rootItem.tr("section_anc")
                    font.bold: true
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    opacity: 0.75
                    Layout.fillWidth: true
                }
                PlasmaComponents.Label {
                    text: fullRoot.rootItem.ancLabel(fullRoot.rootItem.ancMode)
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    font.bold: true
                    color: "#FF8A5B"
                }
            }

            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: Kirigami.Units.smallSpacing
                rowSpacing: Kirigami.Units.smallSpacing

                Repeater {
                    model: ["anc", "ambient_aware", "talk_thru", "off"]

                    delegate: Rectangle {
                        required property string modelData
                        readonly property bool isActive: fullRoot.rootItem.ancMode === modelData
                        Layout.fillWidth: true
                        radius: Kirigami.Units.smallSpacing
                        implicitHeight: ancBtnLbl.implicitHeight + Kirigami.Units.smallSpacing * 2 + 4
                        color: isActive
                            ? Qt.alpha("#FF5500", 0.22)
                            : (ancArea.containsMouse && fullRoot.ancInteractive ? Qt.alpha(Kirigami.Theme.textColor, 0.1) : Qt.alpha(Kirigami.Theme.textColor, 0.05))
                        border.color: isActive ? "#FF5500" : Qt.alpha(Kirigami.Theme.textColor, 0.14)
                        border.width: isActive ? 2 : 1
                        opacity: fullRoot.ancInteractive ? 1.0 : 0.45

                        PlasmaComponents.Label {
                            id: ancBtnLbl
                            anchors.centerIn: parent
                            text: fullRoot.rootItem.ancLabel(modelData)
                            font.bold: isActive
                            font.pointSize: Kirigami.Theme.smallFont.pointSize
                        }

                        MouseArea {
                            id: ancArea
                            anchors.fill: parent
                            enabled: fullRoot.ancInteractive
                            hoverEnabled: true
                            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onClicked: fullRoot.rootItem.requestSetAnc(modelData)
                        }
                    }
                }
            }
        }

        // USB Audio (ALSA)
        Rectangle {
            visible: Plasmoid.configuration.popupShowAudio
            Layout.fillWidth: true
            radius: Kirigami.Units.smallSpacing
            color: Qt.alpha(Kirigami.Theme.textColor, 0.05)
            border.color: Qt.alpha(Kirigami.Theme.textColor, 0.12)
            border.width: 1
            implicitHeight: audioCol.implicitHeight + Kirigami.Units.mediumSpacing * 2

            ColumnLayout {
                id: audioCol
                anchors.fill: parent
                anchors.margins: Kirigami.Units.mediumSpacing
                spacing: 4

                RowLayout {
                    Layout.fillWidth: true
                    PlasmaComponents.Label {
                        text: fullRoot.rootItem.tr("section_audio")
                        font.bold: true
                        font.pointSize: Kirigami.Theme.smallFont.pointSize
                        opacity: 0.75
                        Layout.fillWidth: true
                    }
                    PlasmaComponents.Label {
                        text: fullRoot.rootItem.audioAvailable
                            ? (fullRoot.rootItem.audioCard || "ALSA")
                            : fullRoot.rootItem.tr("audio_unavailable")
                        font.pointSize: Kirigami.Theme.smallFont.pointSize
                        opacity: 0.75
                    }
                }

                RowLayout {
                    visible: fullRoot.rootItem.audioAvailable
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.largeSpacing

                    PlasmaComponents.Label {
                        text: fullRoot.rootItem.tr("audio_output") + ": " + (
                            fullRoot.rootItem.audioOutMuted
                                ? fullRoot.rootItem.tr("audio_muted")
                                : (fullRoot.rootItem.audioOutVol + "%")
                        )
                        font.pointSize: Kirigami.Theme.smallFont.pointSize
                        Layout.fillWidth: true
                    }

                    PlasmaComponents.Label {
                        text: fullRoot.rootItem.tr("audio_mic") + ": " + (
                            fullRoot.rootItem.audioMicMuted
                                ? fullRoot.rootItem.tr("audio_muted")
                                : (fullRoot.rootItem.audioMicVol + "%")
                        )
                        font.pointSize: Kirigami.Theme.smallFont.pointSize
                    }
                }
            }
        }

        // Device Info
        Rectangle {
            visible: Plasmoid.configuration.popupShowDeviceInfo
            Layout.fillWidth: true
            radius: Kirigami.Units.smallSpacing
            color: Qt.alpha(Kirigami.Theme.textColor, 0.05)
            border.color: Qt.alpha(Kirigami.Theme.textColor, 0.12)
            border.width: 1
            implicitHeight: infoGrid.implicitHeight + Kirigami.Units.mediumSpacing * 2

            GridLayout {
                id: infoGrid
                anchors.fill: parent
                anchors.margins: Kirigami.Units.mediumSpacing
                columns: 2
                columnSpacing: Kirigami.Units.mediumSpacing
                rowSpacing: 2

                PlasmaComponents.Label {
                    text: fullRoot.rootItem.tr("info_chip")
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    opacity: 0.7
                }
                PlasmaComponents.Label {
                    text: fullRoot.rootItem.chipName || "--"
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }

                PlasmaComponents.Label {
                    text: fullRoot.rootItem.tr("info_firmware")
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    opacity: 0.7
                }
                PlasmaComponents.Label {
                    text: fullRoot.rootItem.firmware || "--"
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }

                PlasmaComponents.Label {
                    text: fullRoot.rootItem.tr("info_hidraw")
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    opacity: 0.7
                }
                PlasmaComponents.Label {
                    text: fullRoot.rootItem.hidrawPath || "--"
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }

                PlasmaComponents.Label {
                    text: fullRoot.rootItem.tr("info_source")
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    opacity: 0.7
                }
                PlasmaComponents.Label {
                    text: fullRoot.rootItem.tr("source_" + fullRoot.rootItem.sourceKind)
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }
        }

        // Footer
        RowLayout {
            Layout.fillWidth: true

            PlasmaComponents.Label {
                visible: Plasmoid.configuration.popupShowLastUpdated
                text: fullRoot.rootItem.tr("last_updated") + ": " + fullRoot.rootItem.formatUpdatedTime()
                font.pointSize: Kirigami.Theme.smallFont.pointSize
                opacity: 0.65
                Layout.fillWidth: true
            }

            Item {
                visible: !Plasmoid.configuration.popupShowLastUpdated
                Layout.fillWidth: true
            }

            PlasmaComponents.Button {
                text: fullRoot.rootItem.tr("btn_open_app")
                icon.name: "window-new"
                onClicked: fullRoot.rootItem.requestOpenApp()
            }
        }
    }
}
