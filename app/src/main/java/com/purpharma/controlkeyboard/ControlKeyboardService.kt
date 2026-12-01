package com.purpharma.controlkeyboard

import android.content.ClipDescription
import android.content.ClipboardManager
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.StateListDrawable
import android.inputmethodservice.InputMethodService
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.InputType
import android.text.TextUtils
import android.view.Gravity
import android.widget.FrameLayout
import android.view.HapticFeedbackConstants
import android.view.KeyCharacterMap
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsets
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.ExtractedTextRequest
import android.view.inputmethod.InputConnection
import android.widget.Button
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.PopupWindow
import android.widget.Space

class ControlKeyboardService : InputMethodService() {

    private var shiftOn = false
    private var capsLock = false
    private var ctrlOn = false
    private var altOn = false
    private var arabicOn = false
    private var numberPage = false
    private var symbolPage = 0
    private var programmingMode = false
    private var programmingToolsExpanded = false
    private var oneHandMode = KeyboardLayoutSpec.ONE_HAND_MODE_OFF

    // browserMode: the target app is a web browser (e.g. Cloudflare's Monaco editor).
    // In that mode we send real Ctrl key events instead of context-menu actions,
    // because the editor keeps only the current line in its hidden text field.
    // forceKeyMode: manual override, toggled by long-pressing ALL.
    private var browserMode = false
    private var forceKeyMode = false
    private val keyMode: Boolean get() = browserMode || forceKeyMode

    // vScale shrinks key heights (never font sizes) in landscape / short screens.
    private var vScale = 1f

    private val uiHandler = Handler(Looper.getMainLooper())
    private var popup: PopupWindow? = null
    private var activeRepeat: Runnable? = null
    private var pendingInputAction: Runnable? = null
    private var suggestionUpdateRunnable: Runnable? = null
    private var lastLearnedFingerprint: String? = null
    private lateinit var suggestionPanel: LinearLayout
    private val suggestionButtons = mutableListOf<Button>()
    private val suggestionEngine by lazy { OfflineSuggestionEngine.get(this) }

    // Clipboard chip state. Only a short preview is kept in memory, never persisted,
    // and never fed into learning.
    private val clipboardManager by lazy { getSystemService(CLIPBOARD_SERVICE) as ClipboardManager }
    private var clipboardListenerRegistered = false
    private var clipPreview: String? = null
    private var clipChangedAt = 0L
    private var usedClipHash = 0
    private val clipboardListener = ClipboardManager.OnPrimaryClipChangedListener {
        uiHandler.post {
            clipChangedAt = System.currentTimeMillis()
            usedClipHash = 0
            refreshClipboardPreview()
        }
    }

    private val modifierButtons = mutableMapOf<String, MutableList<Button>>()
    private val letterButtons = mutableMapOf<String, Button>()
    private val lastActive = mutableMapOf<String, Boolean>()
    private var languageButton: Button? = null
    private val languageButtons = mutableListOf<Button>()
    private lateinit var dailyPanel: LinearLayout
    private lateinit var programmingPanel: LinearLayout
    private lateinit var programmingToolsRow: LinearLayout
    private var toolsToggleButton: Button? = null
    private var oneHandButton: Button? = null
    private var keyboardContent: LinearLayout? = null
    private var topShiftButton: Button? = null
    private var symbolPageButton: Button? = null
    private var allButton: Button? = null

    private lateinit var lettersPanel: LinearLayout
    private lateinit var letterRowsPanel: LinearLayout
    private lateinit var numbersPanel: LinearLayout

    private val keyColor = Color.rgb(75, 75, 75)
    private val keyPressed = Color.rgb(125, 125, 125)
    private val activeColor = Color.rgb(35, 105, 190)
    private val activePressed = Color.rgb(75, 145, 230)

    private val keyFlags = KeyEvent.FLAG_SOFT_KEYBOARD or KeyEvent.FLAG_KEEP_TOUCH_MODE
    private val ctrlMeta = KeyEvent.META_CTRL_ON or KeyEvent.META_CTRL_LEFT_ON
    private val shiftMeta = KeyEvent.META_SHIFT_ON or KeyEvent.META_SHIFT_LEFT_ON
    private val altMeta = KeyEvent.META_ALT_ON or KeyEvent.META_ALT_LEFT_ON

    private val repeatKeys = setOf("←", "→", "↑", "↓", "BACK", "DEL")
    private val suggestionTokenSplit = Regex("[\\s،؛؟,.!;:]+")
    private val learningTokenSplit = Regex("[^\\p{L}\\p{N}'\u2019]+")

    private val browserPackages = setOf(
        "com.android.chrome", "com.chrome.beta", "com.chrome.dev", "com.chrome.canary",
        "org.chromium.chrome", "org.mozilla.firefox", "org.mozilla.firefox_beta",
        "org.mozilla.fenix", "com.brave.browser", "com.microsoft.emmx",
        "com.sec.android.app.sbrowser", "com.sec.android.app.sbrowser.beta",
        "com.opera.browser", "com.opera.mini.native", "com.kiwibrowser.browser",
        "com.duckduckgo.mobile.android", "com.vivaldi.browser"
    )

    // Arabic key positions follow the Samsung layout shown by the user.
    private val arabic = mapOf(
        "Q" to "ض", "W" to "ص", "E" to "ث", "R" to "ق",
        "T" to "ف", "Y" to "غ", "U" to "ع", "I" to "ه",
        "O" to "خ", "P" to "ح", "BRACKET_LEFT" to "ج",
        "A" to "ش", "S" to "س", "D" to "ي", "F" to "ب",
        "G" to "ل", "H" to "ا", "J" to "ت", "K" to "ن",
        "L" to "م", "SEMICOLON" to "ك", "APOSTROPHE" to "ط",
        "BACKTICK" to "ذ", "X" to "ء", "C" to "ؤ",
        "V" to "ر", "N" to "ى", "M" to "ة",
        "COMMA" to "و", "PERIOD" to "ز", "SLASH" to "ظ",
        "BRACKET_RIGHT" to "د"
    )

    // Long-press alternatives for Arabic letters (key names follow the map above).
    private val arabicLetterPopups = mapOf(
        "H" to listOf("أ", "إ", "آ"),
        "D" to listOf("ئ"),
        "V" to listOf("لا"),
        "X" to listOf(
            "\u064B", "\u064C", "\u064D", "\u064E",
            "\u064F", "\u0650", "\u0651", "\u0652"
        )
    )

    private val arabicRow1 = listOf(
        "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "BRACKET_LEFT"
    )
    private val arabicRow2 = listOf(
        "A", "S", "D", "F", "G", "H", "J", "K", "L", "SEMICOLON", "APOSTROPHE"
    )
    private val arabicRow3 = listOf(
        "BACKTICK", "X", "C", "V", "N", "M", "COMMA", "PERIOD", "SLASH", "BRACKET_RIGHT"
    )

    private companion object {
        const val CLIP_TAG = "clip"
        const val EXTRA_IS_SENSITIVE = "android.content.extra.IS_SENSITIVE"
        const val CLIP_MAX_AGE_MS = 5 * 60 * 1000L
        const val CLIP_MAX_CHARS = 200_000
        const val CLIP_PREVIEW_CHARS = 28
        const val REPEAT_START_KEYS_MS = 380L
        const val REPEAT_START_LETTERS_MS = 520L
        const val REPEAT_INTERVAL_MS = 60L
        const val BOUNDARY_CHARS = "،؛؟,.!;:"

        val SENTENCE_ENDERS = charArrayOf('.', '!', '?', '؟')
        val WHITESPACE = Regex("\\s+")

        val PASSWORD_VARIATIONS = setOf(
            InputType.TYPE_TEXT_VARIATION_PASSWORD,
            InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD,
            InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD
        )
        val PRIVATE_VARIATIONS = PASSWORD_VARIATIONS + setOf(
            InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS,
            InputType.TYPE_TEXT_VARIATION_WEB_EMAIL_ADDRESS,
            InputType.TYPE_TEXT_VARIATION_URI,
            InputType.TYPE_TEXT_VARIATION_POSTAL_ADDRESS
        )

        val EXCLUDED_PACKAGES = setOf("com.foxdebug.acode", "com.aide.ui", "com.rhmsoft.code")
        val CODE_KEYWORDS = listOf("terminal", "codeeditor", "code_editor", ".ide")
        val SENSITIVE_KEYWORDS = listOf(
            "password", "keepass", "bitwarden", "lastpass", "1password",
            "authenticator", "vault", "wallet", "bank"
        )
    }

    // ---------------------------------------------------------------- lifecycle

    override fun onCreate() {
        super.onCreate()
        // Loads the dictionary and learned words on a background thread.
        suggestionEngine.warmUp()
    }

    // The default full-screen "extract" editor in landscape hides the app being typed into.
    override fun onEvaluateFullscreenMode(): Boolean = false

    override fun onStartInputView(info: EditorInfo?, restarting: Boolean) {
        super.onStartInputView(info, restarting)
        stopRepeat()
        cancelPendingInputAction()
        browserMode = (info?.packageName ?: "") in browserPackages
        lastLearnedFingerprint = null
        registerClipboardListener()
        dismissPopup()
        updateKeyboard()
    }

    override fun onFinishInputView(finishingInput: Boolean) {
        stopRepeat()
        cancelPendingInputAction()
        cancelSuggestionUpdate()
        unregisterClipboardListener()
        clipPreview = null
        dismissPopup()
        super.onFinishInputView(finishingInput)
    }

    override fun onWindowHidden() {
        stopRepeat()
        cancelPendingInputAction()
        cancelSuggestionUpdate()
        unregisterClipboardListener()
        clipPreview = null
        dismissPopup()
        super.onWindowHidden()
    }

    override fun onCreateInputView(): View {
        modifierButtons.clear()
        languageButtons.clear()
        letterButtons.clear()
        suggestionButtons.clear()
        lastActive.clear()

        val cfg = resources.configuration
        vScale = KeyboardLayoutSpec.verticalScale(
            isLandscape = cfg.orientation == Configuration.ORIENTATION_LANDSCAPE,
            screenHeightDp = cfg.screenHeightDp
        )

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(3), dp(4), dp(3), dp(4))
            setBackgroundColor(Color.rgb(30, 30, 30))
        }

        // Android 15+ (targetSdk 35+): keep the bottom row clear of the navigation bar.
        if (Build.VERSION.SDK_INT >= 35) {
            root.setOnApplyWindowInsetsListener { v, insets ->
                val bottom = insets.getInsets(WindowInsets.Type.navigationBars()).bottom
                v.setPadding(dp(3), dp(4), dp(3), dp(4) + bottom)
                insets
            }
        }

        dailyPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
        }
        programmingPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = View.GONE
        }

        // Shared toolbar stays in the same position in daily and programming modes.
        // TOOLS appears only in programming mode; ONE cycles through left/right one-hand layouts.
        addControlRow(root, listOf("LANG", "SHIFT", "😊", "</>", "TOOLS", "ONE"))

        // Advanced modifiers stay grouped near the top and collapsed until requested.
        programmingToolsRow = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = View.GONE
        }
        addControlRow(programmingToolsRow, listOf("ALT", "CTRL", "SHIFT"))
        programmingPanel.addView(programmingToolsRow)
        addControlRow(programmingPanel, listOf("ESC", "HOME", "END", "DEL"))
        addArrowLanguageRow(programmingPanel)
        addControlRow(programmingPanel, listOf("LINE", "ALL", "COPY", "CUT", "PASTE", "REPL", "CLR"))
        KeyboardLayoutSpec.PROGRAMMING_SYMBOL_ROWS.forEach { keys ->
            addControlRow(programmingPanel, keys, scrollable = true)
        }

        lettersPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
        }

        // One bar for both the clipboard chip (first slot, when available) and suggestions.
        suggestionPanel = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            layoutDirection = View.LAYOUT_DIRECTION_LTR
            visibility = View.INVISIBLE
        }
        repeat(3) {
            val slot = makeButton("", 15f, 34)
            slot.visibility = View.INVISIBLE
            slot.setOnClickListener { v ->
                if (v.tag == CLIP_TAG) insertClipboardText()
                else applySuggestion((v as Button).text.toString())
            }
            suggestionButtons.add(slot)
            suggestionPanel.addView(slot, LinearLayout.LayoutParams(0, vdp(34), 1f).apply {
                setMargins(dp(2), dp(2), dp(2), dp(2))
            })
        }

        letterRowsPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
        }
        lettersPanel.addView(suggestionPanel)
        lettersPanel.addView(letterRowsPanel)
        rebuildLetterRows()
        addControlRow(lettersPanel, listOf("123", ",", "SPACE", ".", "ENTER"))

        numbersPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = View.GONE
        }

        rebuildNumberRows()

        dailyPanel.addView(lettersPanel)
        dailyPanel.addView(numbersPanel)
        root.addView(dailyPanel)
        root.addView(programmingPanel)

        keyboardContent = root
        val frame = FrameLayout(this).apply {
            setBackgroundColor(Color.rgb(30, 30, 30))
            layoutDirection = View.LAYOUT_DIRECTION_LTR
            addView(
                root,
                FrameLayout.LayoutParams(oneHandWidth(), FrameLayout.LayoutParams.WRAP_CONTENT, oneHandGravity())
            )
        }

        updateKeyboard()
        return frame
    }

    // ---------------------------------------------------------------- building UI

    private fun addControlRow(root: LinearLayout, keys: List<String>, scrollable: Boolean = false) {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            // Keep the authored key order stable on RTL Android locales.
            layoutDirection = View.LAYOUT_DIRECTION_LTR
        }

        keys.forEach { key ->
            val button = makeButton(key, 12f, 38)

            if (key in listOf("CTRL", "SHIFT", "ALT")) {
                modifierButtons.getOrPut(key) { mutableListOf() }.add(button)
            }
            if (key == "SHIFT" && topShiftButton == null) topShiftButton = button
            if (key == "LANG") {
                languageButton = button
                languageButtons.add(button)
            }
            if (key == "PAGE") symbolPageButton = button
            if (key == "ALL") allButton = button
            if (key == "TOOLS") toolsToggleButton = button
            if (key == "ONE") oneHandButton = button

            if (key in repeatKeys) {
                attachRepeat(button, key)
            } else {
                button.setOnClickListener {
                    buzz(it)
                    when (key) {
                        "😊" -> showEmojiPicker(button)
                        "</>", "DAILY" -> toggleProgrammingMode(button)
                        "TOOLS" -> toggleProgrammingTools(button)
                        "ONE" -> cycleOneHandMode(button)
                        else -> handleKey(key)
                    }
                }
                when (key) {
                    ".", "," -> button.setOnLongClickListener { longPressFor(button, key) }
                    "ALL" -> button.setOnLongClickListener {
                        toggleForceKeyMode(button)
                        true
                    }
                }
            }

            val keyWeight = if (key == "SPACE") 2.5f else 1f
            val params = if (scrollable) {
                LinearLayout.LayoutParams(
                    dp(KeyboardLayoutSpec.SYMBOL_KEY_WIDTH_DP), vdp(38)
                ).apply {
                    setMargins(dp(3), dp(2), dp(3), dp(2))
                }
            } else {
                LinearLayout.LayoutParams(0, vdp(38), keyWeight).apply {
                    setMargins(dp(2), dp(2), dp(2), dp(2))
                }
            }
            row.addView(button, params)
        }

        if (scrollable) {
            val scroll = HorizontalScrollView(this).apply {
                isHorizontalScrollBarEnabled = false
                isFillViewport = false
                overScrollMode = View.OVER_SCROLL_NEVER
                layoutDirection = View.LAYOUT_DIRECTION_LTR
                clipToPadding = false
                setPadding(dp(2), 0, dp(2), 0)
                addView(
                    row,
                    FrameLayout.LayoutParams(
                        LinearLayout.LayoutParams.WRAP_CONTENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    )
                )
            }
            root.addView(scroll, LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, vdp(38) + dp(4)
            ))
        } else {
            root.addView(row)
        }
    }

    // LANG on the far left; the four arrows form a cross around TAB.
    private fun addArrowLanguageRow(root: LinearLayout) {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            layoutDirection = View.LAYOUT_DIRECTION_LTR
        }

        val cluster = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            layoutDirection = View.LAYOUT_DIRECTION_LTR
        }
        fun clusterRow(left: String?, center: String, right: String?) {
            val line = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER
                layoutDirection = View.LAYOUT_DIRECTION_LTR
            }
            val single = left == null && right == null
            if (single) addSpacer(line, 1f)
            val keys = if (single) listOf(center) else listOf(left, center, right)
            keys.forEach { key ->
                val button = makeButton(key ?: "", if (key == KeyboardLayoutSpec.ARROW_TAB_KEY) 12f else 16f, 30)
                if (key == KeyboardLayoutSpec.ARROW_TAB_KEY) {
                    button.setOnClickListener { buzz(it); handleKey(KeyboardLayoutSpec.ARROW_TAB_KEY) }
                }
                else attachRepeat(button, key!!)
                line.addView(button, LinearLayout.LayoutParams(0, vdp(30), 1f).apply {
                    setMargins(dp(2), dp(1), dp(2), dp(1))
                })
            }
            if (single) addSpacer(line, 1f)
            cluster.addView(line, LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, vdp(32)
            ))
        }
        clusterRow(null, "↑", null)
        clusterRow("←", KeyboardLayoutSpec.ARROW_TAB_KEY, "→")
        clusterRow(null, "↓", null)
        row.addView(cluster, LinearLayout.LayoutParams(0, vdp(96), 1f))
        root.addView(row)
    }

    private fun addLetterRow(
        root: LinearLayout,
        keys: List<String>,
        centered: Boolean = false,
        backOnly: Boolean = false,
        sideSpacerWeight: Float = 0.5f
    ) {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            layoutDirection = View.LAYOUT_DIRECTION_LTR
        }

        if (centered) addSpacer(row, sideSpacerWeight)

        keys.forEach { key ->
            val button = makeButton(
                if (key == "CAPS") "CAPS" else if (arabicOn) arabic[key] ?: key else key,
                if (key == "CAPS") 12f else 21f,
                48
            )

            if (key == "CAPS") {
                modifierButtons.getOrPut("CAPS") { mutableListOf() }.add(button)
                button.setOnClickListener {
                    buzz(it)
                    capsLock = !capsLock
                    shiftOn = false
                    updateKeyboard()
                }
                row.addView(button, LinearLayout.LayoutParams(0, vdp(48), 1.2f).apply {
                    setMargins(dp(1), dp(2), dp(1), dp(2))
                })
                return@forEach
            }

            letterButtons[key] = button
            if (arabicOn && arabicLetterPopups.containsKey(key)) {
                // Arabic letters with alternate characters keep their long-press popup.
                button.setOnClickListener {
                    buzz(it)
                    handleLetter(key)
                }
                button.setOnLongClickListener { longPressFor(button, key) }
            } else {
                // Ordinary letters repeat while the key is held down (slightly longer
                // initial delay than the arrows, to avoid accidental double letters).
                attachRepeatAction(button, REPEAT_START_LETTERS_MS) { handleLetter(key) }
            }

            row.addView(
                button,
                LinearLayout.LayoutParams(0, vdp(48), 1f).apply {
                    setMargins(dp(1), dp(2), dp(1), dp(2))
                }
            )
        }

        if (centered) addSpacer(row, sideSpacerWeight)

        if (backOnly) {
            val back = makeButton("⌫", 19f, 48)
            back.contentDescription = "Backspace"
            attachRepeat(back, "BACK")
            row.addView(back, LinearLayout.LayoutParams(0, vdp(48), 1.5f).apply {
                setMargins(dp(1), dp(2), dp(1), dp(2))
            })
        }

        root.addView(row)
    }

    private fun addCalculatorLayout(root: LinearLayout) {
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutDirection = View.LAYOUT_DIRECTION_LTR
        }
        val operations = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutDirection = View.LAYOUT_DIRECTION_LTR
        }
        KeyboardLayoutSpec.CALCULATOR_OPERATIONS.forEach { key ->
            val button = makeButton(key, 20f, 36)
            button.setOnClickListener { buzz(it); handleKey(key) }
            operations.addView(button, LinearLayout.LayoutParams(
                0, vdp(36), 1f
            ).apply { setMargins(dp(2), dp(2), dp(2), dp(2)) })
        }
        operations.addView(Space(this), LinearLayout.LayoutParams(1, vdp(36)))
        body.addView(operations, LinearLayout.LayoutParams(
            0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f
        ))

        val grid = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutDirection = View.LAYOUT_DIRECTION_LTR
        }
        fun addGridRow(keys: List<String>, height: Int) {
            val line = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                layoutDirection = View.LAYOUT_DIRECTION_LTR
            }
            keys.forEach { key ->
                val button = makeButton(key, 19f, height)
                if (key == "⌫") {
                    button.contentDescription = "Backspace"
                    attachRepeat(button, "BACK")
                } else {
                    button.setOnClickListener {
                        buzz(it)
                        when (key) {
                            "ABC" -> handleKey("ABC")
                            "PAGE" -> handleKey("PAGE")
                            "ENTER" -> handleKey("ENTER")
                            "!?#" -> showPopup(button, listOf("!", "?", "#", "$", "%", "&"))
                            else -> handleKey(key)
                        }
                    }
                }
                line.addView(button, LinearLayout.LayoutParams(
                    0, vdp(height), 1f
                ).apply { setMargins(dp(2), dp(2), dp(2), dp(2)) })
            }
            grid.addView(line)
        }
        KeyboardLayoutSpec.CALCULATOR_ROWS.forEachIndexed { index, keys ->
            val height = if (index == KeyboardLayoutSpec.CALCULATOR_ROWS.lastIndex) {
                KeyboardLayoutSpec.CALCULATOR_BOTTOM_ROW_HEIGHT_DP
            } else {
                44
            }
            addGridRow(keys, height)
        }
        body.addView(grid, LinearLayout.LayoutParams(
            0, LinearLayout.LayoutParams.WRAP_CONTENT, 3f
        ))
        root.addView(body)
    }

    private fun addNumberRow(root: LinearLayout, keys: List<String>) {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutDirection = View.LAYOUT_DIRECTION_LTR
        }

        keys.forEach { key ->
            val button = makeButton(key, 18f, 44)
            button.setOnClickListener {
                buzz(it)
                handleKey(key)
            }

            row.addView(
                button,
                LinearLayout.LayoutParams(0, vdp(44), 1f).apply {
                    setMargins(dp(2), dp(2), dp(2), dp(2))
                }
            )
        }

        root.addView(row)
    }

    private fun rebuildNumberRows() {
        if (!::numbersPanel.isInitialized) return
        numbersPanel.removeAllViews()

        // One compact number screen; programming symbols remain in the dedicated </> mode.
        symbolPage = 0
        addCalculatorLayout(numbersPanel)
    }

    private fun addSpacer(row: LinearLayout, weight: Float) {
        row.addView(
            Space(this),
            LinearLayout.LayoutParams(0, 1, weight)
        )
    }

    private fun keyBg(normal: Int, pressed: Int): StateListDrawable {
        fun shape(color: Int) = GradientDrawable().apply {
            setColor(color)
            cornerRadius = dp(6).toFloat()
        }
        return StateListDrawable().apply {
            addState(intArrayOf(android.R.attr.state_pressed), shape(pressed))
            addState(intArrayOf(), shape(normal))
        }
    }

    private fun makeButton(
        label: String,
        size: Float,
        height: Int
    ): Button {
        return Button(this).apply {
            text = label
            textSize = size
            isAllCaps = false
            minWidth = 0
            minHeight = 0
            setPadding(dp(2), dp(1), dp(2), dp(1))
            gravity = Gravity.CENTER
            isSingleLine = true
            ellipsize = TextUtils.TruncateAt.END
            includeFontPadding = false
            setTextColor(Color.WHITE)
            background = keyBg(keyColor, keyPressed)
            layoutParams = LinearLayout.LayoutParams(
                0, vdp(height), 1f
            )
        }
    }

    private fun updateKeyboard() {
        modifierButtons.forEach { (key, buttons) ->
            val active = when (key) {
                "CTRL" -> ctrlOn
                "SHIFT" -> shiftOn || capsLock
                "ALT" -> altOn
                "CAPS" -> capsLock
                else -> false
            }
            buttons.forEach { button ->
                button.background =
                    if (active) keyBg(activeColor, activePressed)
                    else keyBg(keyColor, keyPressed)
            }
        }

        languageButtons.forEach { it.text = if (arabicOn) "EN" else "عربي" }
        symbolPageButton?.text = "${symbolPage + 1}/4"
        allButton?.text = if (forceKeyMode) "ALL*" else "ALL"
        scheduleSuggestionBarUpdate()

        if (::dailyPanel.isInitialized && ::programmingPanel.isInitialized) {
            dailyPanel.visibility = if (programmingMode) View.GONE else View.VISIBLE
            programmingPanel.visibility = if (programmingMode) View.VISIBLE else View.GONE
        }

        if (::lettersPanel.isInitialized && ::numbersPanel.isInitialized) {
            lettersPanel.visibility = if (numberPage) View.GONE else View.VISIBLE
            numbersPanel.visibility = if (numberPage) View.VISIBLE else View.GONE
        }

        topShiftButton?.visibility = if (programmingMode) View.GONE else View.VISIBLE

        toolsToggleButton?.apply {
            visibility = if (programmingMode) View.VISIBLE else View.GONE
            text = if (programmingToolsExpanded) "TOOLS−" else "TOOLS+"
            contentDescription = if (programmingToolsExpanded) "إخفاء أدوات البرمجة" else "إظهار أدوات البرمجة"
        }
        if (::programmingToolsRow.isInitialized) {
            programmingToolsRow.visibility = if (programmingMode && programmingToolsExpanded) View.VISIBLE else View.GONE
        }
        oneHandButton?.apply {
            text = when (oneHandMode) {
                KeyboardLayoutSpec.ONE_HAND_MODE_LEFT -> "◀"
                KeyboardLayoutSpec.ONE_HAND_MODE_RIGHT -> "▶"
                else -> "↔"
            }
            contentDescription = when (oneHandMode) {
                KeyboardLayoutSpec.ONE_HAND_MODE_LEFT -> "لوحة المفاتيح بمحاذاة اليسار"
                KeyboardLayoutSpec.ONE_HAND_MODE_RIGHT -> "لوحة المفاتيح بمحاذاة اليمين"
                else -> "وضع الاستخدام بيد واحدة متوقف"
            }
        }
        updateOneHandLayout()
    }

    private fun rebuildLetterRows() {
        if (!::letterRowsPanel.isInitialized) return
        letterRowsPanel.removeAllViews()
        letterButtons.clear()

        // The top SHIFT control stays the active modifier in both layouts.
        if (arabicOn) {
            addLetterRow(letterRowsPanel, arabicRow1)
            addLetterRow(letterRowsPanel, arabicRow2)
            addLetterRow(letterRowsPanel, arabicRow3, backOnly = true)
        } else {
            addLetterRow(
                letterRowsPanel,
                listOf("Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P")
            )
            addLetterRow(
                letterRowsPanel,
                listOf("CAPS", "A", "S", "D", "F", "G", "H", "J", "K", "L")
            )
            addLetterRow(
                letterRowsPanel,
                listOf("Z", "X", "C", "V", "B", "N", "M"),
                backOnly = true
            )
        }
    }

    // ---------------------------------------------------------------- field checks

    private fun isTextField(info: EditorInfo?): Boolean =
        info != null && (info.inputType and InputType.TYPE_MASK_CLASS) == InputType.TYPE_CLASS_TEXT

    private fun variationOf(info: EditorInfo): Int =
        info.inputType and InputType.TYPE_MASK_VARIATION

    private fun currentPackage(): String =
        currentInputEditorInfo?.packageName.orEmpty().lowercase()

    private fun isCodeOrBrowserApp(pkg: String): Boolean =
        pkg in browserPackages ||
            pkg.startsWith("com.termux") ||
            pkg in EXCLUDED_PACKAGES ||
            CODE_KEYWORDS.any { pkg.contains(it) }

    private fun isSensitiveApp(pkg: String): Boolean =
        SensitiveAppPolicy.isSensitivePackage(pkg)

    // Suggestions and learning: off for passwords, e-mail/URL/address fields,
    // fields that ask for no learning/suggestions, browsers, terminals, code editors
    // and password-manager / banking style apps.
    private fun isPersonalizedInputAllowed(): Boolean {
        val info = currentInputEditorInfo ?: return false
        if (!isTextField(info)) return false
        if (variationOf(info) in PRIVATE_VARIATIONS) return false
        if ((info.inputType and InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS) != 0) return false
        if ((info.imeOptions and EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING) != 0) return false
        val pkg = currentPackage()
        if (isCodeOrBrowserApp(pkg) || isSensitiveApp(pkg)) return false
        return true
    }

    // Clipboard preview is limited to ordinary text fields. Keep explicit paste
    // actions separate: this guard controls automatic preview/read for the chip only.
    private fun isClipboardChipAllowed(): Boolean {
        val info = currentInputEditorInfo ?: return false
        if (!isTextField(info)) return false
        if (variationOf(info) in PRIVATE_VARIATIONS) return false
        if ((info.inputType and InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS) != 0) return false
        if ((info.imeOptions and EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING) != 0) return false
        val pkg = currentPackage()
        if (isCodeOrBrowserApp(pkg) || isSensitiveApp(pkg)) return false
        return true
    }

    // ---------------------------------------------------------------- clipboard chip

    private fun registerClipboardListener() {
        if (clipboardListenerRegistered) return
        try {
            clipboardManager.addPrimaryClipChangedListener(clipboardListener)
            clipboardListenerRegistered = true
        } catch (_: Exception) {
            clipboardListenerRegistered = false
        }
        refreshClipboardPreview()
    }

    private fun unregisterClipboardListener() {
        if (!clipboardListenerRegistered) return
        try {
            clipboardManager.removePrimaryClipChangedListener(clipboardListener)
        } catch (_: Exception) {
        }
        clipboardListenerRegistered = false
    }

    private fun isClipFresh(desc: ClipDescription): Boolean {
        val copiedAt = if (Build.VERSION.SDK_INT >= 26) desc.timestamp else clipChangedAt
        return copiedAt > 0 && System.currentTimeMillis() - copiedAt <= CLIP_MAX_AGE_MS
    }

    // Returns clipboard text only for an ordinary, non-sensitive text field and only
    // when the clip is plain text, recent, and not marked sensitive by its source app.
    private fun readClipboardText(): String? {
        if (!isClipboardChipAllowed()) return null
        return try {
            val clip = clipboardManager.primaryClip ?: return null
            if (clip.itemCount == 0) return null
            val desc = clip.description
            if (Build.VERSION.SDK_INT >= 28 &&
                desc.extras?.getBoolean(EXTRA_IS_SENSITIVE, false) == true
            ) return null
            if (!desc.hasMimeType(ClipDescription.MIMETYPE_TEXT_PLAIN) &&
                !desc.hasMimeType(ClipDescription.MIMETYPE_TEXT_HTML)
            ) return null
            if (!isClipFresh(desc)) return null
            val text = clip.getItemAt(0).coerceToText(this)?.toString().orEmpty().trim()
            if (text.isEmpty() || text.length > CLIP_MAX_CHARS) null else text
        } catch (_: Exception) {
            null
        }
    }

    // Called on keyboard start, on clipboard change and after an insert (not per keystroke).
    private fun refreshClipboardPreview() {
        val text = readClipboardText()
        clipPreview =
            if (text == null || text.hashCode() == usedClipHash) null
            else text.take(200).replace(WHITESPACE, " ").trim().take(CLIP_PREVIEW_CHARS)
        scheduleSuggestionBarUpdate()
    }

    private fun insertClipboardText() {
        val ic = currentInputConnection ?: return
        val text = readClipboardText() ?: return
        suggestionButtons.firstOrNull()?.let { buzz(it) }
        if (!keyMode && !text.contains('\n')) {
            ic.commitText(text, 1)
        } else {
            // Multi-line text and web/code editors: use the editor's own paste so
            // line breaks and indentation are handled by the editor.
            clipboardAction(ic, android.R.id.paste, KeyEvent.KEYCODE_V)
        }
        usedClipHash = text.hashCode()
        clipPreview = null
        scheduleSuggestionBarUpdate()
    }

    // ---------------------------------------------------------------- suggestions

    private fun cancelSuggestionUpdate() {
        suggestionUpdateRunnable?.let { uiHandler.removeCallbacks(it) }
        suggestionUpdateRunnable = null
    }

    private fun scheduleSuggestionBarUpdate() {
        if (!::suggestionPanel.isInitialized) return
        suggestionUpdateRunnable?.let { uiHandler.removeCallbacks(it) }
        val task = Runnable {
            suggestionUpdateRunnable = null
            updateSuggestionBar()
        }
        suggestionUpdateRunnable = task
        uiHandler.postDelayed(task, 65)
    }

    private fun hideSuggestionChoices() {
        if (!::suggestionPanel.isInitialized) return
        suggestionButtons.forEach {
            it.visibility = View.INVISIBLE
            it.tag = null
        }
        suggestionPanel.visibility = View.INVISIBLE
    }

    private fun splitContext(before: String): Pair<String, String> {
        val parts = before.split(suggestionTokenSplit)
        val boundary = before.isEmpty() ||
            before.last().isWhitespace() ||
            before.last() in BOUNDARY_CHARS
        val prefix = if (boundary) "" else parts.lastOrNull().orEmpty()
        val previous = if (prefix.isBlank()) parts.lastOrNull { it.isNotBlank() }.orEmpty()
            else parts.getOrNull(parts.lastIndex - 1).orEmpty()
        return prefix to previous
    }

    private fun updateSuggestionBar() {
        if (!::suggestionPanel.isInitialized) return

        val slots = ArrayList<Pair<String, Boolean>>() // text to isClipboard
        clipPreview?.let { slots.add(it to true) }

        if (isPersonalizedInputAllowed()) {
            val ic = currentInputConnection
            if (ic != null) {
                val before = ic.getTextBeforeCursor(100, 0)?.toString().orEmpty()
                val (prefix, previous) = splitContext(before)
                suggestionEngine.suggestions(prefix, previous).forEach {
                    if (slots.size < 3) slots.add(it to false)
                }
            }
        }

        if (slots.isEmpty()) {
            hideSuggestionChoices()
            return
        }

        suggestionButtons.forEachIndexed { index, button ->
            val slot = slots.getOrNull(index)
            if (slot == null) {
                button.visibility = View.INVISIBLE
                button.text = ""
                button.tag = null
            } else {
                val isClip = slot.second
                button.visibility = View.VISIBLE
                button.text = if (isClip) "📋 ${slot.first}" else slot.first
                button.tag = if (isClip) CLIP_TAG else null
                // The preview is not exposed to accessibility services.
                button.contentDescription = if (isClip) "Insert copied text" else null
                button.background =
                    if (isClip) keyBg(activeColor, activePressed)
                    else keyBg(keyColor, keyPressed)
            }
        }
        suggestionPanel.visibility = View.VISIBLE
    }

    private fun learningFingerprint(text: String): String =
        text.trim().split(learningTokenSplit).filter { it.isNotBlank() }.joinToString(" ")

    private fun learnBeforeDelimiter(ic: InputConnection) {
        if (!isPersonalizedInputAllowed()) return
        val before = ic.getTextBeforeCursor(120, 0)?.toString().orEmpty()
        val fingerprint = learningFingerprint(before)
        if (fingerprint.isBlank() || fingerprint == lastLearnedFingerprint) return
        suggestionEngine.learnSentenceContext(before)
        lastLearnedFingerprint = fingerprint
    }

    private fun applySuggestion(word: String) {
        if (word.isBlank() || !isPersonalizedInputAllowed()) return
        val ic = currentInputConnection ?: return
        val before = ic.getTextBeforeCursor(100, 0)?.toString().orEmpty()
        val (current, _) = splitContext(before)
        val boundary = current.isEmpty()
        val completedContext =
            if (boundary) before + word
            else before.dropLast(current.length) + word
        if (!boundary) ic.deleteSurroundingText(current.length, 0)
        ic.commitText(if (boundary) "$word " else word, 1)
        suggestionEngine.learnSentenceContext(completedContext)
        lastLearnedFingerprint = learningFingerprint(completedContext)
        buzz(suggestionPanel)
        scheduleSuggestionBarUpdate()
    }

    override fun onUpdateSelection(
        oldSelStart: Int, oldSelEnd: Int, newSelStart: Int, newSelEnd: Int,
        candidatesStart: Int, candidatesEnd: Int
    ) {
        super.onUpdateSelection(
            oldSelStart, oldSelEnd, newSelStart, newSelEnd, candidatesStart, candidatesEnd
        )
        scheduleSuggestionBarUpdate()
    }

    // ---------------------------------------------------------------- touch helpers

    private fun buzz(v: View) {
        v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
    }

    // Press once = one action; holding repeats the supplied key action.
    private fun attachRepeat(button: Button, key: String) {
        attachRepeatAction(button) { handleKey(key) }
    }

    private fun attachRepeatAction(
        button: Button,
        startDelayMs: Long = REPEAT_START_KEYS_MS,
        action: () -> Unit
    ) {
        // Touch events are consumed below, so this listener only fires for accessibility
        // services (for example a TalkBack double-tap).
        button.setOnClickListener { action() }
        button.setOnTouchListener { v, event ->
            when (event.action) {
                MotionEvent.ACTION_DOWN -> {
                    stopRepeat()
                    v.isPressed = true
                    buzz(v)
                    action()
                    val repeater = object : Runnable {
                        override fun run() {
                            if (!v.isPressed) {
                                if (activeRepeat === this) activeRepeat = null
                                return
                            }
                            action()
                            uiHandler.postDelayed(this, REPEAT_INTERVAL_MS)
                        }
                    }
                    activeRepeat = repeater
                    uiHandler.postDelayed(repeater, startDelayMs)
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    v.isPressed = false
                    stopRepeat()
                }
            }
            true
        }
    }

    private fun stopRepeat() {
        activeRepeat?.let { uiHandler.removeCallbacks(it) }
        activeRepeat = null
    }

    private fun cancelPendingInputAction() {
        pendingInputAction?.let { uiHandler.removeCallbacks(it) }
        pendingInputAction = null
    }

    private fun scheduleInputAction(action: () -> Unit) {
        cancelPendingInputAction()
        val task = Runnable {
            pendingInputAction = null
            action()
            updateKeyboard()
        }
        pendingInputAction = task
        uiHandler.postDelayed(task, 150)
    }

    private fun toggleProgrammingMode(v: View) {
        programmingMode = !programmingMode
        if (!programmingMode) programmingToolsExpanded = false
        dismissPopup()
        buzz(v)
        updateKeyboard()
    }

    private fun toggleProgrammingTools(v: View) {
        programmingToolsExpanded = !programmingToolsExpanded
        buzz(v)
        updateKeyboard()
    }

    private fun cycleOneHandMode(v: View) {
        oneHandMode = KeyboardLayoutSpec.nextOneHandMode(oneHandMode)
        buzz(v)
        updateKeyboard()
    }

    private fun oneHandWidth(): Int =
        if (oneHandMode == KeyboardLayoutSpec.ONE_HAND_MODE_OFF) {
            FrameLayout.LayoutParams.MATCH_PARENT
        } else {
            KeyboardLayoutSpec.oneHandWidth(resources.displayMetrics.widthPixels)
        }

    private fun oneHandGravity(): Int = Gravity.BOTTOM or when (oneHandMode) {
        KeyboardLayoutSpec.ONE_HAND_MODE_LEFT -> Gravity.LEFT
        KeyboardLayoutSpec.ONE_HAND_MODE_RIGHT -> Gravity.RIGHT
        else -> Gravity.CENTER_HORIZONTAL
    }

    private fun updateOneHandLayout() {
        val content = keyboardContent ?: return
        val params = content.layoutParams as? FrameLayout.LayoutParams ?: return
        val width = oneHandWidth()
        val gravity = oneHandGravity()
        if (params.width != width || params.gravity != gravity) {
            params.width = width
            params.gravity = gravity
            content.layoutParams = params
        }
    }

    private fun showEmojiPicker(anchor: View) {
        val emoji = listOf(
            "😀", "😂", "🥰", "😍", "😘", "😊", "😉", "😭", "😎", "🤔",
            "👍", "👏", "🙏", "❤️", "🔥", "✨", "🎉", "💯", "🌹", "🤝",
            "😢", "😡", "🤩", "🙌", "💔", "☀️", "🌙", "⚽", "☕", "🚀"
        )
        showPopup(anchor, emoji)
    }

    private fun toggleForceKeyMode(v: View) {
        forceKeyMode = !forceKeyMode
        buzz(v)
        updateKeyboard()
    }

    // ---------------------------------------------------------------- popups

    private fun popupItems(key: String): List<String> {
        return if (arabicOn && !numberPage) {
            when (key) {
                "." -> listOf("؟", "!", "،", "؛", ":", "…")
                "," -> listOf("-", "_", "'", "\"", "(", ")", "/", "@")
                else -> arabicLetterPopups[key] ?: emptyList()
            }
        } else {
            when (key) {
                "." -> listOf("?", "!", ":", ";", "…")
                "," -> listOf("-", "_", "'", "\"", "(", ")", "/", "@")
                else -> emptyList()
            }
        }
    }

    private fun longPressFor(button: Button, key: String): Boolean {
        val items = popupItems(key)
        if (items.isEmpty()) return false
        buzz(button)
        showPopup(button, items)
        return true
    }

    private fun popupLabel(item: String): String {
        // Show Arabic diacritics attached to a tatweel so they are visible.
        return if (item.length == 1 && item[0] in '\u064B'..'\u0652') "\u0640$item" else item
    }

    private fun showPopup(anchor: View, items: List<String>) {
        dismissPopup()

        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutDirection = View.LAYOUT_DIRECTION_LTR
            setPadding(dp(4), dp(4), dp(4), dp(4))
            background = GradientDrawable().apply {
                setColor(Color.rgb(50, 50, 50))
                cornerRadius = dp(8).toFloat()
            }
        }

        items.forEach { item ->
            val b = Button(this).apply {
                text = popupLabel(item)
                textSize = 20f
                isAllCaps = false
                minWidth = 0
                minHeight = 0
                setPadding(0, 0, 0, 0)
                includeFontPadding = false
                setTextColor(Color.WHITE)
                background = keyBg(keyColor, keyPressed)
            }
            b.setOnClickListener {
                buzz(it)
                if (item in setOf("؟", "!", "،", "؛", ".", ",", ":", "…")) {
                    currentInputConnection?.let { ic -> learnBeforeDelimiter(ic) }
                }
                currentInputConnection?.commitText(item, 1)
                shiftOn = false
                dismissPopup()
                updateKeyboard()
            }
            row.addView(
                b,
                LinearLayout.LayoutParams(dp(40), dp(44)).apply {
                    setMargins(dp(2), dp(2), dp(2), dp(2))
                }
            )
        }

        val scroll = HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = false
            row.layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.MATCH_PARENT
            )
            addView(row)
        }
        val desiredWidth = items.size * dp(44) + dp(8)
        val width = minOf(desiredWidth, resources.displayMetrics.widthPixels - dp(16))
        val height = dp(44) + dp(4) + dp(8)

        val pw = PopupWindow(scroll, width, height)
        pw.isOutsideTouchable = true
        pw.isFocusable = false
        pw.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        popup = pw

        try {
            pw.showAsDropDown(anchor, 0, -(anchor.height + height + dp(4)))
        } catch (e: Exception) {
            popup = null
        }
    }

    private fun dismissPopup() {
        popup?.dismiss()
        popup = null
    }

    // ---------------------------------------------------------------- input handling

    private fun handleLetter(key: String) {
        val ic = currentInputConnection ?: return

        if (ctrlOn || altOn) {
            val code = letterKeyCode(key)
            if (ctrlOn) sendCtrlShortcut(ic, code) else sendKey(ic, code)
            updateKeyboard()
            return
        }

        val value = if (arabicOn) {
            arabic[key] ?: key
        } else {
            val autoCap = !shiftOn && !capsLock && shouldAutoCapitalize(ic)
            if (shiftOn || capsLock || autoCap) key else key.lowercase()
        }

        ic.commitText(value, 1)
        shiftOn = false
        updateKeyboard()
    }

    // Capitalize at the start of a sentence only: empty field, after a line break,
    // or after . ! ? followed by a space (so "file.txt" is never changed).
    private fun shouldAutoCapitalize(ic: InputConnection): Boolean {
        val info = currentInputEditorInfo ?: return false
        if (!isTextField(info)) return false
        if (variationOf(info) in PASSWORD_VARIATIONS) return false
        if ((info.inputType and InputType.TYPE_TEXT_FLAG_CAP_SENTENCES) == 0) return false
        if (isCodeOrBrowserApp(currentPackage())) return false
        val before = ic.getTextBeforeCursor(80, 0)?.toString().orEmpty()
        if (before.isEmpty()) return true
        if (before.last() == '\n') return true
        if (!before.last().isWhitespace()) return false
        val last = before.trimEnd().lastOrNull() ?: return true
        return last in SENTENCE_ENDERS
    }

    private fun letterKeyCode(key: String): Int {
        return when (key) {
            "BRACKET_LEFT" -> KeyEvent.KEYCODE_LEFT_BRACKET
            "SEMICOLON" -> KeyEvent.KEYCODE_SEMICOLON
            "APOSTROPHE" -> KeyEvent.KEYCODE_APOSTROPHE
            "BACKTICK" -> KeyEvent.KEYCODE_GRAVE
            "COMMA" -> KeyEvent.KEYCODE_COMMA
            "PERIOD" -> KeyEvent.KEYCODE_PERIOD
            "SLASH" -> KeyEvent.KEYCODE_SLASH
            "BRACKET_RIGHT" -> KeyEvent.KEYCODE_RIGHT_BRACKET
            "A" -> KeyEvent.KEYCODE_A
            "B" -> KeyEvent.KEYCODE_B
            "C" -> KeyEvent.KEYCODE_C
            "D" -> KeyEvent.KEYCODE_D
            "E" -> KeyEvent.KEYCODE_E
            "F" -> KeyEvent.KEYCODE_F
            "G" -> KeyEvent.KEYCODE_G
            "H" -> KeyEvent.KEYCODE_H
            "I" -> KeyEvent.KEYCODE_I
            "J" -> KeyEvent.KEYCODE_J
            "K" -> KeyEvent.KEYCODE_K
            "L" -> KeyEvent.KEYCODE_L
            "M" -> KeyEvent.KEYCODE_M
            "N" -> KeyEvent.KEYCODE_N
            "O" -> KeyEvent.KEYCODE_O
            "P" -> KeyEvent.KEYCODE_P
            "Q" -> KeyEvent.KEYCODE_Q
            "R" -> KeyEvent.KEYCODE_R
            "S" -> KeyEvent.KEYCODE_S
            "T" -> KeyEvent.KEYCODE_T
            "U" -> KeyEvent.KEYCODE_U
            "V" -> KeyEvent.KEYCODE_V
            "W" -> KeyEvent.KEYCODE_W
            "X" -> KeyEvent.KEYCODE_X
            "Y" -> KeyEvent.KEYCODE_Y
            "Z" -> KeyEvent.KEYCODE_Z
            else -> 0
        }
    }

    private fun handleKey(key: String) {
        val ic = currentInputConnection ?: return

        when (key) {
            "CTRL" -> ctrlOn = !ctrlOn
            "SHIFT" -> {
                if (capsLock) {
                    capsLock = false
                    shiftOn = false
                } else if (shiftOn) {
                    capsLock = true
                    shiftOn = false
                } else {
                    shiftOn = true
                }
            }
            "ALT" -> altOn = !altOn
            "CAPS" -> {
                capsLock = !capsLock
                shiftOn = false
            }

            "LANG" -> {
                dismissPopup()
                arabicOn = !arabicOn
                rebuildLetterRows()
            }

            "123" -> numberPage = true
            "ABC" -> numberPage = false
            "PAGE" -> {
                symbolPage = (symbolPage + 1) % 4
                rebuildNumberRows()
            }

            "HOME" -> sendKey(ic, KeyEvent.KEYCODE_MOVE_HOME)
            "END" -> sendKey(ic, KeyEvent.KEYCODE_MOVE_END)
            "DEL" -> sendKey(ic, KeyEvent.KEYCODE_FORWARD_DEL)
            "BACK" -> sendKey(ic, KeyEvent.KEYCODE_DEL)

            "←" -> sendKey(ic, KeyEvent.KEYCODE_DPAD_LEFT)
            "→" -> sendKey(ic, KeyEvent.KEYCODE_DPAD_RIGHT)
            "↑" -> sendKey(ic, KeyEvent.KEYCODE_DPAD_UP)
            "↓" -> sendKey(ic, KeyEvent.KEYCODE_DPAD_DOWN)

            "TAB" -> sendKey(ic, KeyEvent.KEYCODE_TAB)
            "ESC" -> sendKey(ic, KeyEvent.KEYCODE_ESCAPE)
            "ENTER" -> {
                learnBeforeDelimiter(ic)
                sendEnter(ic)
            }

            "SPACE" -> {
                learnBeforeDelimiter(ic)
                ic.commitText(" ", 1)
                shiftOn = false
            }

            "LINE" -> selectCurrentLine(ic)
            "ALL" -> selectAll(ic)
            "COPY" -> clipboardAction(ic, android.R.id.copy, KeyEvent.KEYCODE_C)
            "CUT" -> clipboardAction(ic, android.R.id.cut, KeyEvent.KEYCODE_X)
            "PASTE" -> clipboardAction(ic, android.R.id.paste, KeyEvent.KEYCODE_V)
            "REPL" -> replaceAll()
            "CLR" -> clearAll()

            "," -> { learnBeforeDelimiter(ic); ic.commitText(",", 1) }
            "." -> { learnBeforeDelimiter(ic); ic.commitText(".", 1) }
            ":" -> { learnBeforeDelimiter(ic); ic.commitText(":", 1) }
            "?", "!", ";" -> { learnBeforeDelimiter(ic); ic.commitText(key, 1) }

            in "0".."9" -> ic.commitText(key, 1)

            // Any other single-character symbol key (-, /, @, #, $, %, &, *, +, =, (, ),
            // \, _, ", ', [, ], {, }, <, >, |, ~, ^, €, £, ¥, °, …, `, §, ©, ®).
            else -> if (key.length == 1) ic.commitText(key, 1)
        }

        updateKeyboard()
    }

    // ---------------------------------------------------------------- select / copy / paste

    private fun selectAll(ic: InputConnection) {
        if (keyMode) {
            // Browsers / web editors: send a real Ctrl+A so the page selects everything.
            sendCtrlShortcut(ic, KeyEvent.KEYCODE_A)
            return
        }
        // Normal fields: try the editor's native Select All first.
        if (ic.performContextMenuAction(android.R.id.selectAll)) {
            resetModifiers()
        } else {
            sendCtrlShortcut(ic, KeyEvent.KEYCODE_A)
        }
    }

    private fun clipboardAction(ic: InputConnection, actionId: Int, code: Int) {
        if (keyMode) {
            sendCtrlShortcut(ic, code)
            return
        }
        if (ic.performContextMenuAction(actionId)) {
            resetModifiers()
        } else {
            sendCtrlShortcut(ic, code)
        }
    }

    // Select everything, then paste the clipboard over it (replace a whole file in one tap).
    private fun replaceAll() {
        val ic = currentInputConnection ?: return
        selectAll(ic)
        scheduleInputAction {
            clipboardAction(ic, android.R.id.paste, KeyEvent.KEYCODE_V)
        }
    }

    // Select everything, then delete it.
    private fun clearAll() {
        val ic = currentInputConnection ?: return
        selectAll(ic)
        scheduleInputAction {
            sendRaw(ic, KeyEvent.KEYCODE_DEL, 0)
        }
    }

    private fun selectCurrentLine(ic: InputConnection) {
        if (keyMode) {
            // Web editors only expose the current line to us, so use Home + Shift+End.
            sendRaw(ic, KeyEvent.KEYCODE_MOVE_HOME, 0)
            sendRaw(ic, KeyEvent.KEYCODE_MOVE_END, shiftMeta)
            return
        }

        val extracted = ic.getExtractedText(
            ExtractedTextRequest(), 0
        ) ?: return

        val text = extracted.text?.toString() ?: return
        val cursor = extracted.selectionEnd.coerceIn(0, text.length)

        val previous = text.lastIndexOf(
            '\n', (cursor - 1).coerceAtLeast(0)
        )
        val next = text.indexOf('\n', cursor)

        val start = if (previous < 0) 0 else previous + 1
        val end = if (next < 0) text.length else next

        ic.setSelection(
            extracted.startOffset + start,
            extracted.startOffset + end
        )
    }

    // ---------------------------------------------------------------- key events

    private fun dp(value: Int): Int =
        (value * resources.displayMetrics.density + 0.5f).toInt()

    // Height in dp scaled for landscape / short screens (fonts are never scaled).
    private fun vdp(value: Int): Int =
        maxOf(1, (value * vScale * resources.displayMetrics.density + 0.5f).toInt())

    private fun resetModifiers() {
        shiftOn = false
        ctrlOn = false
        altOn = false
    }

    private fun deviceId(): Int =
        if (keyMode) KeyCharacterMap.VIRTUAL_KEYBOARD else 0

    private fun keyEvent(
        downTime: Long,
        action: Int,
        code: Int,
        meta: Int
    ): KeyEvent {
        return KeyEvent(
            downTime, SystemClock.uptimeMillis(), action, code, 0,
            meta, deviceId(), 0, keyFlags
        )
    }

    private fun sendRaw(ic: InputConnection, code: Int, meta: Int) {
        if (code == 0) return
        val downTime = SystemClock.uptimeMillis()
        ic.sendKeyEvent(keyEvent(downTime, KeyEvent.ACTION_DOWN, code, meta))
        ic.sendKeyEvent(keyEvent(downTime, KeyEvent.ACTION_UP, code, meta))
    }

    private fun currentMeta(): Int {
        var meta = 0
        if (shiftOn) meta = meta or shiftMeta
        if (ctrlOn) meta = meta or ctrlMeta
        if (altOn) meta = meta or altMeta
        return meta
    }

    private fun sendKey(ic: InputConnection, code: Int) {
        if (code == 0) return
        sendRaw(ic, code, currentMeta())
        resetModifiers()
    }

    private fun sendCtrlShortcut(ic: InputConnection, code: Int) {
        if (code == 0) return

        var meta = ctrlMeta
        if (shiftOn) meta = meta or shiftMeta
        if (altOn) meta = meta or altMeta

        if (keyMode) {
            // Behave like a real keyboard: Ctrl down, key down/up, Ctrl up.
            val t = SystemClock.uptimeMillis()
            ic.sendKeyEvent(keyEvent(t, KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_CTRL_LEFT, ctrlMeta))
            sendRaw(ic, code, meta)
            ic.sendKeyEvent(keyEvent(t, KeyEvent.ACTION_UP, KeyEvent.KEYCODE_CTRL_LEFT, 0))
        } else {
            sendRaw(ic, code, meta)
        }

        resetModifiers()
    }

    // ENTER runs the field's action (search / send / go) when it has one.
    private fun sendEnter(ic: InputConnection) {
        val options = currentInputEditorInfo?.imeOptions ?: 0
        val action = options and EditorInfo.IME_MASK_ACTION
        val noEnterAction = (options and EditorInfo.IME_FLAG_NO_ENTER_ACTION) != 0

        val hasAction = action != EditorInfo.IME_ACTION_NONE &&
            action != EditorInfo.IME_ACTION_UNSPECIFIED

        if (!noEnterAction && hasAction) {
            ic.performEditorAction(action)
            resetModifiers()
        } else {
            sendKey(ic, KeyEvent.KEYCODE_ENTER)
        }
    }
}