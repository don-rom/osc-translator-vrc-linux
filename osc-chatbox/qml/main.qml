import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtCore
import osc.chatbox

ApplicationWindow {
    id: root
    visible: true
    width: settings.windowWidth
    height: settings.windowHeight
    x: settings.windowX
    y: settings.windowY
    minimumWidth: 460
    minimumHeight: 520
    title: "OSC Chatbox"
    color: theme.bg

    onWidthChanged: settings.windowWidth = width
    onHeightChanged: settings.windowHeight = height
    onXChanged: settings.windowX = x
    onYChanged: settings.windowY = y

    // ── Палітра ──────────────────────────────────────────────────────────
    QtObject {
        id: theme
        readonly property color bg: "#161a2b"
        readonly property color panel: "#1d2340"
        readonly property color field: "#0f3460"
        readonly property color line: "#2c355c"
        readonly property color text: "#dfe2ee"
        readonly property color textDim: "#98a0bd"
        readonly property color accent: "#e94560"
        readonly property color ok: "#00d68f"
        readonly property color bad: "#ff5c5c"
        readonly property color warn: "#f0a92a"
    }

    // ── Налаштування (QtCore.Settings; Qt.labs.settings оголошено застарілим
    //    і буде прибрано з Qt — воно сипало попередженням на кожен запуск) ──
    Settings {
        id: settings
        category: "osc_chatbox"
        property int windowWidth: 520
        property int windowHeight: 760
        property int windowX: 100
        property int windowY: 100

        property string oscAddress: "127.0.0.1:9000"

        property bool statusEnabled: false
        property string statusLine1: ""
        property string statusLine2: ""
        property string statusLine3: ""
        property string statusLine4: ""
        property string statusLine5: ""
        property string statusLine6: ""

        property bool timeEnabled: false
        property string timeFormat: "%H:%M"

        property bool statsEnabled: false
        property bool statsShowCpu: true
        property bool statsShowRam: true
        // Нижче — те, що досі не зберігалося взагалі: у Rust ці властивості
        // були, у Settings — ні, тож усі налаштування заліза губились при
        // кожному перезапуску.
        property bool statsShowTemps: true
        property bool statsShowSpecs: false
        property bool statsSpecsAuto: true
        property string statsSpecsManual: ""
        // Результат визначення зберігаємо: інакше після перезапуску текст
        // порожній, і «періодично показувати характеристики» мовчки нічого
        // не показує, доки не натиснути кнопку вручну.
        property string statsSpecsDetected: ""
        property int statsSpecsIntervalSecs: 60
        property int statsSpecsDurationSecs: 5
        property string statsCpuTempHwmon: ""
        property string statsGpuTempHwmon: ""
        property string statsFanHwmon: ""
        property string statsGpuCard: ""
        property int statsGpuVramTotalGb: 0
        property int statsRamTotalGb: 0

        property bool networkEnabled: false
        property bool mediaEnabled: false
        property bool afkEnabled: false
        property int afkTimeoutSecs: 300
        property string afkText: "AFK"
        property bool systemDetailsEnabled: false
        property bool heartrateEnabled: false
        property string heartrateToken: ""

        property bool translatorEnabled: false
        property string translatorProjectDir: ""
        property string translatorSrcLang: "uk"
        property string translatorDestLang: "en"
        property string translatorDevice: "parakeet"
        property string translatorModel: "parakeet-tdt-0.6b-v3-q8_0"
        property string translatorMode: "realtime"
        property int translatorThreshold: 800
        property bool translatorShowOriginal: true
        property bool translatorShowLangTag: true
    }

    property bool loading: true

    ChatboxController {
        id: controller
    }

    function loadSettings() {
        loading = true
        controller.osc_address = settings.oscAddress

        controller.status_enabled = settings.statusEnabled
        controller.status_line1 = settings.statusLine1
        controller.status_line2 = settings.statusLine2
        controller.status_line3 = settings.statusLine3
        controller.status_line4 = settings.statusLine4
        controller.status_line5 = settings.statusLine5
        controller.status_line6 = settings.statusLine6

        controller.time_enabled = settings.timeEnabled
        controller.time_format = settings.timeFormat

        controller.stats_enabled = settings.statsEnabled
        controller.stats_show_cpu = settings.statsShowCpu
        controller.stats_show_ram = settings.statsShowRam
        controller.stats_show_temps = settings.statsShowTemps
        controller.stats_show_specs = settings.statsShowSpecs
        controller.stats_specs_auto = settings.statsSpecsAuto
        controller.stats_specs_manual = settings.statsSpecsManual
        controller.stats_specs_detected = settings.statsSpecsDetected
        controller.stats_specs_interval_secs = settings.statsSpecsIntervalSecs
        controller.stats_specs_duration_secs = settings.statsSpecsDurationSecs
        controller.stats_cpu_temp_hwmon = settings.statsCpuTempHwmon
        controller.stats_gpu_temp_hwmon = settings.statsGpuTempHwmon
        controller.stats_fan_hwmon = settings.statsFanHwmon
        controller.stats_gpu_card = settings.statsGpuCard
        controller.stats_gpu_vram_total_gb = settings.statsGpuVramTotalGb
        controller.stats_ram_total_gb = settings.statsRamTotalGb

        controller.network_enabled = settings.networkEnabled
        controller.media_enabled = settings.mediaEnabled
        controller.afk_enabled = settings.afkEnabled
        controller.afk_timeout_secs = settings.afkTimeoutSecs
        controller.afk_text = settings.afkText
        controller.system_details_enabled = settings.systemDetailsEnabled
        controller.heartrate_enabled = settings.heartrateEnabled
        controller.heartrate_token = settings.heartrateToken

        // Порожній шлях означає «ще не налаштовано» — лишаємо те, що Rust
        // визначив автоматично, інакше затерли б знайдену теку порожнім рядком.
        if (settings.translatorProjectDir !== "")
            controller.translator_project_dir = settings.translatorProjectDir
        controller.translator_enabled = settings.translatorEnabled
        controller.translator_src_lang = settings.translatorSrcLang
        controller.translator_dest_lang = settings.translatorDestLang
        controller.translator_device = settings.translatorDevice
        controller.translator_model = settings.translatorModel
        controller.translator_mode = settings.translatorMode
        controller.translator_threshold = settings.translatorThreshold
        controller.translator_show_original = settings.translatorShowOriginal
        controller.translator_show_lang_tag = settings.translatorShowLangTag
        loading = false
    }

    function saveSettings() {
        if (loading) return
        settings.oscAddress = controller.osc_address

        settings.statusEnabled = controller.status_enabled
        settings.statusLine1 = controller.status_line1
        settings.statusLine2 = controller.status_line2
        settings.statusLine3 = controller.status_line3
        settings.statusLine4 = controller.status_line4
        settings.statusLine5 = controller.status_line5
        settings.statusLine6 = controller.status_line6

        settings.timeEnabled = controller.time_enabled
        settings.timeFormat = controller.time_format

        settings.statsEnabled = controller.stats_enabled
        settings.statsShowCpu = controller.stats_show_cpu
        settings.statsShowRam = controller.stats_show_ram
        settings.statsShowTemps = controller.stats_show_temps
        settings.statsShowSpecs = controller.stats_show_specs
        settings.statsSpecsAuto = controller.stats_specs_auto
        settings.statsSpecsManual = controller.stats_specs_manual
        settings.statsSpecsDetected = controller.stats_specs_detected
        settings.statsSpecsIntervalSecs = controller.stats_specs_interval_secs
        settings.statsSpecsDurationSecs = controller.stats_specs_duration_secs
        settings.statsCpuTempHwmon = controller.stats_cpu_temp_hwmon
        settings.statsGpuTempHwmon = controller.stats_gpu_temp_hwmon
        settings.statsFanHwmon = controller.stats_fan_hwmon
        settings.statsGpuCard = controller.stats_gpu_card
        settings.statsGpuVramTotalGb = controller.stats_gpu_vram_total_gb
        settings.statsRamTotalGb = controller.stats_ram_total_gb

        settings.networkEnabled = controller.network_enabled
        settings.mediaEnabled = controller.media_enabled
        settings.afkEnabled = controller.afk_enabled
        settings.afkTimeoutSecs = controller.afk_timeout_secs
        settings.afkText = controller.afk_text
        settings.systemDetailsEnabled = controller.system_details_enabled
        settings.heartrateEnabled = controller.heartrate_enabled
        settings.heartrateToken = controller.heartrate_token

        settings.translatorEnabled = controller.translator_enabled
        settings.translatorProjectDir = controller.translator_project_dir
        settings.translatorSrcLang = controller.translator_src_lang
        settings.translatorDestLang = controller.translator_dest_lang
        settings.translatorDevice = controller.translator_device
        settings.translatorModel = controller.translator_model
        settings.translatorMode = controller.translator_mode
        settings.translatorThreshold = controller.translator_threshold
        settings.translatorShowOriginal = controller.translator_show_original
        settings.translatorShowLangTag = controller.translator_show_lang_tag
    }

    // Раніше кожне натискання клавіші в будь-якому полі одразу викликало
    // applySettings() (десятки конвертацій QString) і saveSettings() (запис
    // QSettings). Тепер зміни злипаються в одну пачку.
    Timer {
        id: applyTimer
        interval: 250
        onTriggered: { controller.applySettings(); saveSettings() }
    }
    function scheduleApply() {
        if (loading) return
        applyTimer.restart()
    }

    Timer {
        id: tickTimer
        interval: 1500
        repeat: true
        running: controller.running
        onTriggered: controller.tick()
    }

    // Розібрані списки тримаємо в одному місці. Раніше кожен combobox мав
    // біндинг `entries: root.parseHwmons(...)`, тобто на кожну зміну рядка
    // народжувалось три різні масиви — а зміна масиву перебудовує модель
    // ComboBox, і відкритий список залишався без пунктів.
    readonly property var hwmonEntries: parseHwmons(controller.stats_hwmon_list)
    readonly property var cardEntries: parseCards(controller.stats_gpu_card_list)

    readonly property var deviceEntries: [
        { id: "parakeet",  label: "Parakeet TDT 0.6B v3 — GPU/Vulkan" },
        { id: "gpu",       label: "Whisper — GPU/Vulkan" },
        { id: "cpu",       label: "Whisper — CPU (faster-whisper)" },
        { id: "moonshine", label: "Moonshine base-uk — CPU/ONNX" }
    ]
    readonly property var modeEntries: [
        { id: "realtime",     label: "Реальний час — переклад під час мовлення" },
        { id: "push_to_talk", label: "Рація — переклад після паузи" }
    ]

    function modelEntries(device) {
        if (device === "parakeet")
            return [
                { id: "parakeet-tdt-0.6b-v3-q8_0", label: "q8_0 — 638 МіБ (рекомендовано)" },
                { id: "parakeet-tdt-0.6b-v3-q4_k", label: "q4_k — 396 МіБ" },
                { id: "parakeet-tdt-0.6b-v3-q4_0", label: "q4_0 — 339 МіБ, помітно гірше" },
                { id: "parakeet-tdt-0.6b-v3-f16",  label: "f16 — 1.2 ГіБ, без виграшу в точності" },
                { id: "parakeet-tdt-0.6b-v3-f32",  label: "f32 — 2.4 ГіБ, без виграшу в точності" }
            ]
        if (device === "moonshine")
            return [{ id: "moonshine-uk-base", label: "base-uk — єдиний доступний" }]
        var list = [
            { id: "tiny",   label: "tiny" },
            { id: "base",   label: "base" },
            { id: "small",  label: "small" },
            { id: "medium", label: "medium" }
        ]
        if (device === "gpu")
            list.push({ id: "large-v3-turbo", label: "large-v3-turbo" },
                      { id: "large-v3",       label: "large-v3" })
        return list
    }

    function defaultModelFor(device) {
        if (device === "parakeet") return "parakeet-tdt-0.6b-v3-q8_0"
        if (device === "moonshine") return "moonshine-uk-base"
        return "small"
    }

    function parseHwmons(raw) {
        var out = [{ id: "", label: "— не вибрано —" }]
        if (!raw) return out
        var items = raw.split(";")
        for (var i = 0; i < items.length; i++) {
            if (!items[i]) continue
            var sep = items[i].indexOf(":")
            var id = sep >= 0 ? items[i].substring(0, sep) : items[i]
            var nm = sep >= 0 ? items[i].substring(sep + 1) : ""
            out.push({ id: id, label: nm ? (nm + "  (" + id + ")") : id })
        }
        return out
    }

    function parseCards(raw) {
        var out = [{ id: "", label: "— не вибрано —" }]
        if (!raw) return out
        var items = raw.split(";")
        for (var i = 0; i < items.length; i++)
            if (items[i]) out.push({ id: items[i], label: items[i] })
        return out
    }

    // ── Перевикористовувані елементи в темі ──────────────────────────────
    component Section: GroupBox {
        id: gb
        Layout.fillWidth: true
        label: Label {
            text: gb.title
            color: theme.accent
            font.bold: true
            padding: 6
        }
        background: Rectangle {
            y: gb.topPadding - gb.padding
            height: gb.height - gb.topPadding + gb.padding
            color: theme.panel
            radius: 6
            border.color: theme.line
            border.width: 1
        }
    }

    // Підпис у Switch/CheckBox стилю Basic бере колір із власного contentItem,
    // а не з palette.text — через це написи «CPU» і «RAM» були темні на
    // темному тлі, тобто просто невидимі.
    component ThemedSwitch: Switch {
        id: sw
        contentItem: Text {
            text: sw.text
            color: theme.text
            font: sw.font
            verticalAlignment: Text.AlignVCenter
            leftPadding: sw.indicator.width + sw.spacing
        }
    }

    component ThemedCheck: CheckBox {
        id: cb
        contentItem: Text {
            text: cb.text
            color: theme.text
            font: cb.font
            verticalAlignment: Text.AlignVCenter
            leftPadding: cb.indicator.width + cb.spacing
        }
    }

    component ThemedField: TextField {
        color: theme.text
        placeholderTextColor: theme.textDim
        selectByMouse: true
        background: Rectangle {
            color: theme.field
            radius: 4
            border.color: parent.activeFocus ? theme.accent : theme.line
            border.width: 1
        }
    }

    component ThemedSpin: SpinBox {
        id: sp
        editable: true
        contentItem: TextInput {
            text: sp.textFromValue(sp.value, sp.locale)
            color: theme.text
            horizontalAlignment: Qt.AlignHCenter
            verticalAlignment: Qt.AlignVCenter
            readOnly: !sp.editable
            validator: sp.validator
            selectByMouse: true
        }
        background: Rectangle {
            color: theme.field
            radius: 4
            border.color: theme.line
            border.width: 1
        }
    }

    component IdCombo: ComboBox {
        id: cbx
        property string currentId: ""
        signal picked(string id)

        textRole: "label"
        valueRole: "id"

        /// Відновлення вибору робимо через indexOfValue і ЗАВЖДИ відкладено.
        ///
        /// Раніше було `model: entries.map(...)` плюс `onEntriesChanged:
        /// syncFromId()`. Обидва біндинги реагували на одну й ту саму зміну,
        /// але порядок не гарантований: індекс виставлявся ще під стару
        /// модель, після чого нова модель скидала currentIndex у нуль. Через
        /// це збережений датчик губився, а якщо список був відкритий — пункти
        /// зникали прямо під курсором.
        function syncFromId() {
            var i = indexOfValue(currentId)
            currentIndex = i >= 0 ? i : 0
        }
        onModelChanged: Qt.callLater(syncFromId)
        onCurrentIdChanged: Qt.callLater(syncFromId)
        Component.onCompleted: syncFromId()

        onActivated: function (index) {
            if (index >= 0) picked(valueAt(index))
        }

        contentItem: Text {
            text: cbx.displayText
            color: theme.text
            leftPadding: 8
            rightPadding: cbx.indicator.width + 4
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        background: Rectangle {
            color: theme.field
            radius: 4
            border.color: cbx.activeFocus ? theme.accent : theme.line
            border.width: 1
        }
        popup: Popup {
            y: cbx.height
            width: cbx.width
            implicitHeight: Math.min(contentItem.implicitHeight + 2, 320)
            padding: 1
            background: Rectangle { color: theme.panel; border.color: theme.line; radius: 4 }
            contentItem: ListView {
                clip: true
                implicitHeight: contentHeight
                model: cbx.popup.visible ? cbx.delegateModel : null
                currentIndex: cbx.highlightedIndex
                ScrollIndicator.vertical: ScrollIndicator {}
            }
        }
        delegate: ItemDelegate {
            id: item
            required property var modelData
            required property int index
            width: ListView.view ? ListView.view.width : cbx.width
            highlighted: cbx.highlightedIndex === index
            contentItem: Text {
                text: item.modelData.label
                color: theme.text
                leftPadding: 6
                elide: Text.ElideRight
                verticalAlignment: Text.AlignVCenter
            }
            background: Rectangle {
                color: item.highlighted ? theme.field : "transparent"
            }
        }
    }

    component ThemedButton: Button {
        id: btn
        contentItem: Text {
            text: btn.text
            color: btn.enabled ? theme.text : theme.textDim
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            font: btn.font
        }
        background: Rectangle {
            implicitHeight: 30
            radius: 4
            color: !btn.enabled ? theme.panel
                   : btn.down ? Qt.darker(theme.field, 1.3)
                   : btn.hovered ? Qt.lighter(theme.field, 1.25) : theme.field
            border.color: btn.enabled ? theme.line : theme.panel
            border.width: 1
        }
    }

    component Hint: Label {
        color: theme.textDim
        font.pixelSize: 11
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
    }

    // ── Вміст вікна ──────────────────────────────────────────────────────
    ColumnLayout {
        id: rootColumn
        anchors.fill: parent
        anchors.margins: 12
        spacing: 10

        // Шапка: підключення + стан. Лишається на місці при перемиканні вкладок.
        Section {
            title: "Підключення"

            ColumnLayout {
                width: parent.width
                spacing: 8

                RowLayout {
                    Layout.fillWidth: true
                    Label { text: "OSC-адреса:"; color: theme.text; Layout.preferredWidth: 96 }
                    ThemedField {
                        id: oscAddr
                        text: controller.osc_address
                        placeholderText: "127.0.0.1:9000"
                        enabled: !controller.running
                        Layout.fillWidth: true
                        onTextChanged: { controller.osc_address = text; scheduleApply() }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    ThemedButton {
                        text: controller.running ? "Зупинити" : "Запустити"
                        onClicked: {
                            if (controller.running) {
                                controller.stop()
                            } else {
                                loadSettings()
                                controller.start()
                            }
                        }
                    }
                    Rectangle {
                        width: 10; height: 10; radius: 5
                        color: controller.running ? theme.ok : theme.bad
                    }
                    Label {
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        // last_output існував як властивість, але ніде не
                        // показувався — помилки відправки були невидимі.
                        text: controller.last_output !== ""
                              ? controller.last_output
                              : (controller.running ? "Працює" : "Зупинено")
                        color: controller.last_output.indexOf("Error") === 0
                               || controller.last_output.indexOf("Send failed") === 0
                               ? theme.bad : theme.textDim
                    }
                }
            }
        }

        TabBar {
            id: tabs
            Layout.fillWidth: true
            background: Rectangle { color: "transparent" }
            TabButton {
                text: "Чат"
                contentItem: Text {
                    text: parent.text; color: parent.checked ? theme.accent : theme.textDim
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    font.bold: parent.checked
                }
                background: Rectangle {
                    color: parent.checked ? theme.panel : "transparent"
                    radius: 4
                }
            }
            TabButton {
                text: "Модулі"
                contentItem: Text {
                    text: parent.text; color: parent.checked ? theme.accent : theme.textDim
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    font.bold: parent.checked
                }
                background: Rectangle {
                    color: parent.checked ? theme.panel : "transparent"
                    radius: 4
                }
            }
            TabButton {
                text: "Метрики"
                contentItem: Text {
                    text: parent.text; color: parent.checked ? theme.accent : theme.textDim
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    font.bold: parent.checked
                }
                background: Rectangle {
                    color: parent.checked ? theme.panel : "transparent"
                    radius: 4
                }
            }
            TabButton {
                text: "Перекладач"
                contentItem: Text {
                    text: parent.text
                    color: controller.translator_enabled ? theme.ok
                           : (parent.checked ? theme.accent : theme.textDim)
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    font.bold: parent.checked || controller.translator_enabled
                }
                background: Rectangle {
                    color: parent.checked ? theme.panel : "transparent"
                    radius: 4
                }
            }
        }

        StackLayout {
            id: pages
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: tabs.currentIndex

            // ── Вкладка «Чат» ────────────────────────────────────────────
            ScrollView {
                id: pageChat
                contentWidth: availableWidth
                clip: true

                ColumnLayout {
                    width: pageChat.availableWidth
                    spacing: 10

                    Section {
                        title: "Повідомлення"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            RowLayout {
                                Layout.fillWidth: true
                                ThemedField {
                                    id: chatInput
                                    placeholderText: "Написати в чатбокс..."
                                    Layout.fillWidth: true
                                    enabled: controller.running
                                    onTextChanged: {
                                        if (controller.running)
                                            controller.setTyping(text.length > 0)
                                    }
                                    Keys.onReturnPressed: sendBtn.clicked()
                                }
                                ThemedButton {
                                    id: sendBtn
                                    text: "Надіслати"
                                    enabled: controller.running && chatInput.text.length > 0
                                    onClicked: {
                                        if (chatInput.text.length > 0) {
                                            controller.sendMessage(chatInput.text)
                                            chatInput.text = ""
                                        }
                                    }
                                }
                            }
                            Hint {
                                text: "Повідомлення тримається 20 с, потім знову показуються модулі. "
                                    + "Звук сповіщення програється один раз."
                            }
                        }
                    }

                    Section {
                        title: "Відсутність (AFK)"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            ThemedSwitch {
                                text: "Увімкнено"
                                checked: controller.afk_enabled
                                onCheckedChanged: { controller.afk_enabled = checked; scheduleApply() }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Label { text: "Таймаут, с:"; color: theme.text; Layout.preferredWidth: 96 }
                                ThemedSpin {
                                    value: controller.afk_timeout_secs
                                    from: 30; to: 3600; stepSize: 30
                                    onValueChanged: { controller.afk_timeout_secs = value; scheduleApply() }
                                }
                                Item { Layout.fillWidth: true }
                                ThemedButton {
                                    text: "Я тут"
                                    enabled: controller.running
                                    onClicked: controller.pokeActivity()
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Label { text: "Текст:"; color: theme.text; Layout.preferredWidth: 96 }
                                ThemedField {
                                    text: controller.afk_text
                                    Layout.fillWidth: true
                                    onTextChanged: { controller.afk_text = text; scheduleApply() }
                                }
                            }
                            Hint {
                                text: "Таймер скидається, коли ви пишете в чатбокс або тиснете «Я тут». "
                                    + "Відстеження клавіатури/миші поки не реалізовано."
                            }
                        }
                    }
                }
            }

            // ── Вкладка «Модулі» ─────────────────────────────────────────
            ScrollView {
                id: pageModules
                contentWidth: availableWidth
                clip: true

                ColumnLayout {
                    width: pageModules.availableWidth
                    spacing: 10

                    Rectangle {
                        Layout.fillWidth: true
                        visible: controller.translator_enabled
                        implicitHeight: warnText.implicitHeight + 20
                        color: Qt.rgba(0.91, 0.27, 0.38, 0.14)
                        border.color: theme.accent
                        border.width: 1
                        radius: 6
                        Label {
                            id: warnText
                            anchors.fill: parent
                            anchors.margins: 10
                            wrapMode: Text.WordWrap
                            color: theme.text
                            text: "Увімкнено перекладач — модулі нижче зараз мовчать. "
                                + "У чатбоксі лише 144 символи, тож живий переклад і статистика "
                                + "різали б одне одного. Налаштування збережені: вимкни перекладач, "
                                + "і все повернеться."
                        }
                    }

                    Section {
                        title: "Особистий статус"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            ThemedSwitch {
                                text: "Увімкнено"
                                checked: controller.status_enabled
                                onCheckedChanged: { controller.status_enabled = checked; scheduleApply() }
                            }
                            ThemedField {
                                placeholderText: "Рядок 1..."; text: controller.status_line1
                                Layout.fillWidth: true
                                onTextChanged: { controller.status_line1 = text; scheduleApply() }
                            }
                            ThemedField {
                                placeholderText: "Рядок 2..."; text: controller.status_line2
                                Layout.fillWidth: true
                                onTextChanged: { controller.status_line2 = text; scheduleApply() }
                            }
                            ThemedField {
                                placeholderText: "Рядок 3..."; text: controller.status_line3
                                Layout.fillWidth: true
                                onTextChanged: { controller.status_line3 = text; scheduleApply() }
                            }
                            ThemedField {
                                placeholderText: "Рядок 4..."; text: controller.status_line4
                                Layout.fillWidth: true
                                onTextChanged: { controller.status_line4 = text; scheduleApply() }
                            }
                            ThemedField {
                                placeholderText: "Рядок 5..."; text: controller.status_line5
                                Layout.fillWidth: true
                                onTextChanged: { controller.status_line5 = text; scheduleApply() }
                            }
                            ThemedField {
                                placeholderText: "Рядок 6..."; text: controller.status_line6
                                Layout.fillWidth: true
                                onTextChanged: { controller.status_line6 = text; scheduleApply() }
                            }
                            Hint { text: "Непорожні рядки чергуються приблизно раз на 6 секунд." }
                        }
                    }

                    Section {
                        title: "Час"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            ThemedSwitch {
                                text: "Увімкнено"
                                checked: controller.time_enabled
                                onCheckedChanged: { controller.time_enabled = checked; scheduleApply() }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Label { text: "Формат:"; color: theme.text; Layout.preferredWidth: 96 }
                                ThemedField {
                                    text: controller.time_format
                                    Layout.fillWidth: true
                                    onTextChanged: { controller.time_format = text; scheduleApply() }
                                }
                            }
                            Hint { text: "Формат strftime: %H:%M — 14:05, %H:%M:%S — з секундами." }
                        }
                    }

                    Section {
                        title: "Мережа"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            ThemedSwitch {
                                text: "Увімкнено"
                                checked: controller.network_enabled
                                onCheckedChanged: { controller.network_enabled = checked; scheduleApply() }
                            }
                            Hint { text: "Перше значення з'являється з другого тику — інакше показувало б увесь трафік від старту системи." }
                        }
                    }

                    Section {
                        title: "Музика"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            ThemedSwitch {
                                text: "Увімкнено"
                                checked: controller.media_enabled
                                onCheckedChanged: { controller.media_enabled = checked; scheduleApply() }
                            }
                            Hint { text: "Потрібен playerctl. Пріоритет — Spotify, інакше перший знайдений плеєр." }
                        }
                    }

                    Section {
                        title: "Дані про систему"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            ThemedSwitch {
                                text: "Увімкнено"
                                checked: controller.system_details_enabled
                                onCheckedChanged: { controller.system_details_enabled = checked; scheduleApply() }
                            }
                            Hint { text: "ОС, процесор, відеокарта і обсяг пам'яті чергуються по черзі." }
                        }
                    }

                    Section {
                        title: "Пульс (Pulsoid)"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            ThemedSwitch {
                                text: "Увімкнено"
                                checked: controller.heartrate_enabled
                                onCheckedChanged: { controller.heartrate_enabled = checked; scheduleApply() }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Label { text: "Токен:"; color: theme.text; Layout.preferredWidth: 96 }
                                ThemedField {
                                    text: controller.heartrate_token
                                    echoMode: TextInput.Password
                                    Layout.fillWidth: true
                                    onTextChanged: { controller.heartrate_token = text; scheduleApply() }
                                }
                            }
                            Hint {
                                color: theme.bad
                                text: "Не працює: клієнт WebSocket до Pulsoid ще не написаний, значення пульсу нізвідки не надходить."
                            }
                        }
                    }
                }
            }

            // ── Вкладка «Метрики» ────────────────────────────────────────
            ScrollView {
                id: pageStats
                contentWidth: availableWidth
                clip: true

                ColumnLayout {
                    width: pageStats.availableWidth
                    spacing: 10

                    Section {
                        title: "Навантаження"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            ThemedSwitch {
                                text: "Увімкнено"
                                checked: controller.stats_enabled
                                onCheckedChanged: { controller.stats_enabled = checked; scheduleApply() }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 16
                                ThemedCheck {
                                    text: "Процесор"
                                    checked: controller.stats_show_cpu
                                    onCheckedChanged: { controller.stats_show_cpu = checked; scheduleApply() }
                                }
                                ThemedCheck {
                                    text: "Пам'ять"
                                    checked: controller.stats_show_ram
                                    onCheckedChanged: { controller.stats_show_ram = checked; scheduleApply() }
                                }
                                ThemedCheck {
                                    text: "Температури"
                                    checked: controller.stats_show_temps
                                    onCheckedChanged: { controller.stats_show_temps = checked; scheduleApply() }
                                }
                                Item { Layout.fillWidth: true }
                            }
                        }
                    }

                    Section {
                        title: "Датчики"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6

                            RowLayout {
                                Layout.fillWidth: true
                                ThemedButton {
                                    text: "Оновити список"
                                    onClicked: controller.refreshHwOptions()
                                }
                                Hint {
                                    text: "Знайдено датчиків: "
                                        + (root.hwmonEntries.length - 1)
                                        + ", відеокарт: "
                                        + (root.cardEntries.length - 1)
                                        + " (/sys/class/hwmon, /sys/class/drm)"
                                }
                            }

                            GridLayout {
                                Layout.fillWidth: true
                                columns: 2
                                columnSpacing: 8
                                rowSpacing: 6

                                Label { text: "Темп. CPU:"; color: theme.text }
                                IdCombo {
                                    Layout.fillWidth: true
                                    model: root.hwmonEntries
                                    currentId: controller.stats_cpu_temp_hwmon
                                    onPicked: function (id) { controller.stats_cpu_temp_hwmon = id; scheduleApply() }
                                }

                                Label { text: "Темп. GPU:"; color: theme.text }
                                IdCombo {
                                    Layout.fillWidth: true
                                    model: root.hwmonEntries
                                    currentId: controller.stats_gpu_temp_hwmon
                                    onPicked: function (id) { controller.stats_gpu_temp_hwmon = id; scheduleApply() }
                                }

                                Label { text: "Вентилятор:"; color: theme.text }
                                IdCombo {
                                    Layout.fillWidth: true
                                    model: root.hwmonEntries
                                    currentId: controller.stats_fan_hwmon
                                    onPicked: function (id) { controller.stats_fan_hwmon = id; scheduleApply() }
                                }

                                Label { text: "Відеокарта:"; color: theme.text }
                                IdCombo {
                                    Layout.fillWidth: true
                                    model: root.cardEntries
                                    currentId: controller.stats_gpu_card
                                    onPicked: function (id) { controller.stats_gpu_card = id; scheduleApply() }
                                }

                                Label { text: "VRAM, ГБ:"; color: theme.text }
                                RowLayout {
                                    Layout.fillWidth: true
                                    ThemedSpin {
                                        value: controller.stats_gpu_vram_total_gb
                                        from: 0; to: 256; stepSize: 1
                                        onValueChanged: { controller.stats_gpu_vram_total_gb = value; scheduleApply() }
                                    }
                                    Hint { text: "0 — показувати «?»" }
                                }

                                Label { text: "RAM, ГБ:"; color: theme.text }
                                RowLayout {
                                    Layout.fillWidth: true
                                    ThemedSpin {
                                        value: controller.stats_ram_total_gb
                                        from: 0; to: 1024; stepSize: 4
                                        onValueChanged: { controller.stats_ram_total_gb = value; scheduleApply() }
                                    }
                                    Hint { text: "0 — брати як є від системи" }
                                }
                            }
                        }
                    }

                    Section {
                        title: "Характеристики ПК"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6

                            ThemedSwitch {
                                text: "Періодично показувати"
                                checked: controller.stats_show_specs
                                onCheckedChanged: { controller.stats_show_specs = checked; scheduleApply() }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                Label { text: "Раз на, с:"; color: theme.text; Layout.preferredWidth: 96 }
                                ThemedSpin {
                                    value: controller.stats_specs_interval_secs
                                    from: 5; to: 3600; stepSize: 5
                                    onValueChanged: { controller.stats_specs_interval_secs = value; scheduleApply() }
                                }
                                Label { text: "показувати, с:"; color: theme.text }
                                ThemedSpin {
                                    value: controller.stats_specs_duration_secs
                                    from: 1; to: 120; stepSize: 1
                                    onValueChanged: { controller.stats_specs_duration_secs = value; scheduleApply() }
                                }
                                Item { Layout.fillWidth: true }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                ThemedCheck {
                                    text: "Визначити автоматично"
                                    checked: controller.stats_specs_auto
                                    onCheckedChanged: { controller.stats_specs_auto = checked; scheduleApply() }
                                }
                                ThemedButton {
                                    text: "Визначити зараз"
                                    onClicked: { controller.detectSpecs(); scheduleApply() }
                                }
                                Item { Layout.fillWidth: true }
                            }

                            Label {
                                Layout.fillWidth: true
                                visible: controller.stats_specs_auto
                                text: controller.stats_specs_detected !== ""
                                      ? controller.stats_specs_detected
                                      : "Ще не визначено — натисніть «Визначити зараз»."
                                color: theme.textDim
                                wrapMode: Text.WordWrap
                            }

                            ThemedField {
                                Layout.fillWidth: true
                                visible: !controller.stats_specs_auto
                                placeholderText: "Свій текст (рядки через \\n)..."
                                text: controller.stats_specs_manual
                                onTextChanged: { controller.stats_specs_manual = text; scheduleApply() }
                            }
                        }
                    }
                }
            }

            // ── Вкладка «Перекладач» ─────────────────────────────────────
            ScrollView {
                id: pageTranslator
                contentWidth: availableWidth
                clip: true

                ColumnLayout {
                    width: pageTranslator.availableWidth
                    spacing: 10

                    Section {
                        title: "Голосовий переклад"
                        ColumnLayout {
                            width: parent.width
                            spacing: 8

                            ThemedSwitch {
                                text: "Увімкнено"
                                checked: controller.translator_enabled
                                onCheckedChanged: {
                                    controller.translator_enabled = checked
                                    scheduleApply()
                                }
                            }
                            Hint {
                                text: "Перекладач запускається як окремий процес VRC-Translator. "
                                    + "Поки він увімкнений, решта модулів у чатбокс не пише."
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                Rectangle {
                                    width: 10; height: 10; radius: 5
                                    color: !controller.translator_enabled ? theme.textDim
                                           : controller.translator_status.indexOf("Error") === 0
                                             || controller.translator_status.indexOf("процес завершився") === 0
                                           ? theme.bad
                                           : controller.translator_status.indexOf("мікрофон увімкнено") >= 0
                                           ? theme.ok : theme.warn
                                }
                                Label {
                                    Layout.fillWidth: true
                                    wrapMode: Text.WordWrap
                                    text: controller.translator_status !== ""
                                          ? controller.translator_status : "вимкнено"
                                    color: controller.translator_status.indexOf("Error") === 0
                                           ? theme.bad : theme.textDim
                                }
                            }
                        }
                    }

                    Section {
                        title: "Мова"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            RowLayout {
                                Layout.fillWidth: true
                                Label { text: "Говорю:"; color: theme.text; Layout.preferredWidth: 96 }
                                ThemedField {
                                    Layout.preferredWidth: 70
                                    text: controller.translator_src_lang
                                    onTextChanged: { controller.translator_src_lang = text; scheduleApply() }
                                }
                                Label { text: "перекладати на:"; color: theme.text }
                                ThemedField {
                                    Layout.preferredWidth: 70
                                    text: controller.translator_dest_lang
                                    onTextChanged: { controller.translator_dest_lang = text; scheduleApply() }
                                }
                                Item { Layout.fillWidth: true }
                            }
                            Hint { text: "Коди мов: uk, en, pl, de, ja, ko, zh-cn, es, fr." }
                        }
                    }

                    Section {
                        title: "Розпізнавання"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6

                            GridLayout {
                                Layout.fillWidth: true
                                columns: 2
                                columnSpacing: 8
                                rowSpacing: 6

                                Label { text: "Бекенд:"; color: theme.text }
                                IdCombo {
                                    Layout.fillWidth: true
                                    model: root.deviceEntries
                                    currentId: controller.translator_device
                                    onPicked: function (id) {
                                        controller.translator_device = id
                                        // Список моделей у кожного бекенда свій:
                                        // лишити стару назву означало б передати
                                        // дочірньому процесу неіснуючу модель.
                                        controller.translator_model = root.defaultModelFor(id)
                                        scheduleApply()
                                    }
                                }

                                Label { text: "Модель:"; color: theme.text }
                                IdCombo {
                                    Layout.fillWidth: true
                                    model: root.modelEntries(controller.translator_device)
                                    currentId: controller.translator_model
                                    onPicked: function (id) {
                                        controller.translator_model = id
                                        scheduleApply()
                                    }
                                }

                                Label { text: "Режим:"; color: theme.text }
                                IdCombo {
                                    Layout.fillWidth: true
                                    model: root.modeEntries
                                    currentId: controller.translator_mode
                                    onPicked: function (id) {
                                        controller.translator_mode = id
                                        scheduleApply()
                                    }
                                }

                                Label { text: "Поріг шуму:"; color: theme.text }
                                RowLayout {
                                    Layout.fillWidth: true
                                    ThemedSpin {
                                        value: controller.translator_threshold
                                        from: 100; to: 5000; stepSize: 50
                                        onValueChanged: {
                                            controller.translator_threshold = value
                                            scheduleApply()
                                        }
                                    }
                                    Hint { text: "Більше — менше реагує на шум" }
                                }
                            }
                            Hint {
                                color: theme.textDim
                                text: "За заміром на цьому залізі Parakeet q8_0 дає 5.7% помилок проти "
                                    + "11.2% у найкращого whisper і працює вдесятеро швидше."
                            }
                        }
                    }

                    Section {
                        title: "Вигляд у чатбоксі"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            ThemedCheck {
                                text: "Показувати оригінал під перекладом"
                                checked: controller.translator_show_original
                                onCheckedChanged: {
                                    controller.translator_show_original = checked
                                    scheduleApply()
                                }
                            }
                            ThemedCheck {
                                text: "Показувати мовну мітку 🌐 [UK➔EN]"
                                checked: controller.translator_show_lang_tag
                                onCheckedChanged: {
                                    controller.translator_show_lang_tag = checked
                                    scheduleApply()
                                }
                            }
                            Label {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                color: theme.textDim
                                text: controller.translator_preview !== ""
                                      ? "Останнє: " + controller.translator_preview
                                      : "Ще нічого не розпізнано."
                            }
                        }
                    }

                    Section {
                        title: "Розташування VRC-Translator"
                        ColumnLayout {
                            width: parent.width
                            spacing: 6
                            ThemedField {
                                Layout.fillWidth: true
                                text: controller.translator_project_dir
                                placeholderText: "/шлях/до/VRC-Translator"
                                onTextChanged: {
                                    controller.translator_project_dir = text
                                    scheduleApply()
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                ThemedButton {
                                    text: "Перевірити теку"
                                    onClicked: controller.checkTranslatorDir()
                                }
                                Hint { text: "Потрібні translate_bot.py і venv/bin/python усередині." }
                            }
                            Label {
                                Layout.fillWidth: true
                                visible: controller.translator_log !== ""
                                wrapMode: Text.WrapAnywhere
                                font.family: "monospace"
                                font.pixelSize: 10
                                color: theme.textDim
                                text: controller.translator_log
                            }
                        }
                    }
                }
            }
        }
    }

    Component.onCompleted: {
        loadSettings()
        // Списки датчиків читаються з /sys — це дешево, тож наповнюємо одразу,
        // інакше збережений вибір нічому не відповідав би.
        controller.refreshHwOptions()
        // Якщо режим автовизначення увімкнений, а тексту ще немає — визначаємо
        // одразу, щоб функція працювала без ручного натискання кнопки.
        if (controller.stats_specs_auto && controller.stats_specs_detected === "") {
            controller.detectSpecs()
            scheduleApply()   // визначене треба ще й зберегти
        }
    }
}
