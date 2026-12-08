import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid

Item {
    id: compactRoot
    clip: true

    required property var rootItem

    readonly property bool isVertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool inSystemTray: Boolean(
        Plasmoid.containmentDisplayHints & PlasmaCore.Types.ContainmentDrawsPlasmoidHeading
    )
    readonly property bool anyOptionVisible: (
        Plasmoid.configuration.panelShowIcon
        || Plasmoid.configuration.panelShowDeviceName
        || Plasmoid.configuration.panelShowStatus
        || Plasmoid.configuration.panelShowLeftBattery
        || Plasmoid.configuration.panelShowRightBattery
        || Plasmoid.configuration.panelShowCaseBattery
        || Plasmoid.configuration.panelShowAncMode
        || Plasmoid.configuration.panelShowVolume
    )

    readonly property int contentPadding: Kirigami.Units.smallSpacing
    implicitWidth: flowGrid.implicitWidth + contentPadding * 2
    implicitHeight: flowGrid.implicitHeight + contentPadding * 2

    Layout.minimumWidth: inSystemTray ? Kirigami.Units.iconSizes.small : (isVertical ? Kirigami.Units.iconSizes.small : implicitWidth)
    Layout.preferredWidth: inSystemTray ? Kirigami.Units.iconSizes.smallMedium : (isVertical ? -1 : implicitWidth)
    Layout.maximumWidth: inSystemTray ? Kirigami.Units.iconSizes.medium : (isVertical ? -1 : implicitWidth)
    Layout.minimumHeight: inSystemTray ? Kirigami.Units.iconSizes.small : (isVertical ? implicitHeight : Kirigami.Units.iconSizes.small)
    Layout.preferredHeight: inSystemTray ? Kirigami.Units.iconSizes.smallMedium : (isVertical ? implicitHeight : -1)
    Layout.fillHeight: !isVertical && !inSystemTray
    Layout.fillWidth: isVertical && !inSystemTray

    GridLayout {
        id: flowGrid
        anchors.centerIn: parent
        flow: compactRoot.isVertical ? GridLayout.TopToBottom : GridLayout.LeftToRight
        columnSpacing: Kirigami.Units.smallSpacing + 2
        rowSpacing: Kirigami.Units.smallSpacing

        Image {
            visible: compactRoot.inSystemTray || Plasmoid.configuration.panelShowIcon || !compactRoot.anyOptionVisible
            source: compactRoot.rootItem.iconSource
            sourceSize.width: Kirigami.Units.iconSizes.smallMedium
            sourceSize.height: Kirigami.Units.iconSizes.smallMedium
            Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
            Layout.preferredHeight: Kirigami.Units.iconSizes.smallMedium
            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
            fillMode: Image.PreserveAspectFit
            smooth: true
            opacity: (compactRoot.rootItem.connected || compactRoot.rootItem.demoMode) ? 1.0 : 0.65
        }

        PlasmaComponents.Label {
            visible: !compactRoot.inSystemTray && Plasmoid.configuration.panelShowDeviceName
            text: compactRoot.rootItem.shortDeviceName()
            font.bold: true
            font.pointSize: Kirigami.Theme.smallFont.pointSize
            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
        }

        Rectangle {
            visible: !compactRoot.inSystemTray && Plasmoid.configuration.panelShowStatus
            radius: height / 2
            color: Qt.alpha(compactRoot.rootItem.statusColor(compactRoot.rootItem.statusCode), 0.18)
            border.color: compactRoot.rootItem.statusColor(compactRoot.rootItem.statusCode)
            border.width: 1
            implicitWidth: statusLbl.implicitWidth + Kirigami.Units.smallSpacing * 2
            implicitHeight: statusLbl.implicitHeight + 2
            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter

            PlasmaComponents.Label {
                id: statusLbl
                anchors.centerIn: parent
                text: compactRoot.rootItem.statusLabel()
                font.pointSize: Kirigami.Theme.smallFont.pointSize
                color: compactRoot.rootItem.statusColor(compactRoot.rootItem.statusCode)
            }
        }

        RowLayout {
            visible: !compactRoot.inSystemTray && Plasmoid.configuration.panelShowLeftBattery
            spacing: 2
            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter

            Rectangle {
                width: 6
                height: 6
                radius: 3
                color: compactRoot.rootItem.batteryColor(compactRoot.rootItem.battLeft)
                Layout.alignment: Qt.AlignVCenter
            }
            PlasmaComponents.Label {
                text: compactRoot.rootItem.tr("short_left") + " " + compactRoot.rootItem.formatBatteryCompact(compactRoot.rootItem.battLeft)
                font.pointSize: Kirigami.Theme.smallFont.pointSize
                font.bold: compactRoot.rootItem.battLeft !== null
            }
        }

        RowLayout {
            visible: !compactRoot.inSystemTray && Plasmoid.configuration.panelShowRightBattery
            spacing: 2
            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter

            Rectangle {
                width: 6
                height: 6
                radius: 3
                color: compactRoot.rootItem.batteryColor(compactRoot.rootItem.battRight)
                Layout.alignment: Qt.AlignVCenter
            }
            PlasmaComponents.Label {
                text: compactRoot.rootItem.tr("short_right") + " " + compactRoot.rootItem.formatBatteryCompact(compactRoot.rootItem.battRight)
                font.pointSize: Kirigami.Theme.smallFont.pointSize
                font.bold: compactRoot.rootItem.battRight !== null
            }
        }

        RowLayout {
            visible: !compactRoot.inSystemTray && Plasmoid.configuration.panelShowCaseBattery
            spacing: 2
            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter

            Rectangle {
                width: 6
                height: 6
                radius: 3
                color: compactRoot.rootItem.batteryColor(compactRoot.rootItem.battCase)
                Layout.alignment: Qt.AlignVCenter
            }
            PlasmaComponents.Label {
                text: compactRoot.rootItem.tr("short_case") + " " + compactRoot.rootItem.formatBatteryCompact(compactRoot.rootItem.battCase)
                font.pointSize: Kirigami.Theme.smallFont.pointSize
                font.bold: compactRoot.rootItem.battCase !== null
            }
        }

        Rectangle {
            visible: !compactRoot.inSystemTray && Plasmoid.configuration.panelShowAncMode && (
                compactRoot.rootItem.earbudsConnected || compactRoot.rootItem.demoMode
            )
            radius: 4
            color: Qt.alpha("#FF5500", 0.16)
            border.color: Qt.alpha("#FF5500", 0.65)
            border.width: 1
            implicitWidth: ancCompactLbl.implicitWidth + Kirigami.Units.smallSpacing * 2
            implicitHeight: ancCompactLbl.implicitHeight + 2
            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter

            PlasmaComponents.Label {
                id: ancCompactLbl
                anchors.centerIn: parent
                text: compactRoot.rootItem.ancShortLabel(compactRoot.rootItem.ancMode)
                font.pointSize: Kirigami.Theme.smallFont.pointSize
                font.bold: true
                color: "#FF8A5B"
            }
        }

        PlasmaComponents.Label {
            visible: !compactRoot.inSystemTray && Plasmoid.configuration.panelShowVolume && compactRoot.rootItem.audioAvailable
            text: compactRoot.rootItem.audioOutMuted
                ? ("🔇 " + compactRoot.rootItem.tr("audio_muted"))
                : ("🔊 " + compactRoot.rootItem.audioOutVol + "%")
            font.pointSize: Kirigami.Theme.smallFont.pointSize
            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
        }
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton
        hoverEnabled: true
        onClicked: function(mouse) {
            if (mouse.button === Qt.MiddleButton) {
                compactRoot.rootItem.requestRefresh();
            } else {
                compactRoot.rootItem.expanded = !compactRoot.rootItem.expanded;
            }
        }
    }
}
