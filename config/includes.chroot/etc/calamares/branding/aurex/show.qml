import QtQuick 2.0
import calamares.slideshow 1.0

Presentation {
    id: presentation
    function onActivate() {}
    function onLeave() {}
    Slide {
        Rectangle { anchors.fill: parent; color: "#0b1220" }
        Text {
            anchors.centerIn: parent
            color: "#e2e8f0"
            font.pixelSize: 22
            horizontalAlignment: Text.AlignHCenter
            text: "Installing AUREX OS\n\nExtraordinary Experience. Ordinary Hardware.\nBased on Debian."
        }
    }
}
