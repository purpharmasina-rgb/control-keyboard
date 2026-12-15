package com.purpharma.controlkeyboard

/**
 * Pure layout decisions shared by the keyboard UI and unit tests.
 * The UI still creates every key as a normal Android Button.
 */
internal object KeyboardLayoutSpec {
    const val SYMBOL_KEY_WIDTH_DP = 48
    const val CALCULATOR_BOTTOM_ROW_HEIGHT_DP = 48
    const val ARROW_TAB_KEY = "TAB"

    val PROGRAMMING_NAVIGATION_KEYS = listOf("HOME", "END", "DEL")
    val PROGRAMMING_ARROW_ROW = listOf("↑", "←", "↓", "→", "TAB")

    val PROGRAMMING_SYMBOL_ROWS = listOf(
        listOf("(", ")", "{", "}", "[", "]", ";", ":", "'", "\""),
        listOf("=", "+", "-", "*", "/", "%", "!", "?", "&", "|"),
        listOf("<", ">", "_", "\\", "`", "~", "^", "#", "@", "$")
    )

    val CALCULATOR_ROWS = listOf(
        listOf("1", "2", "3", "%"),
        listOf("4", "5", "6", "⌫"),
        listOf("7", "8", "9", "="),
        listOf("ABC", "!?#", ",", "0", "ENTER")
    )

    val CALCULATOR_OPERATIONS = listOf(".", "-", "*", "/", "+")

    /** Fixed touch height for the calculator's bottom action row; other rows share remaining space. */
    fun calculatorRowHeightDp(index: Int): Int =
        if (index == CALCULATOR_ROWS.lastIndex) CALCULATOR_BOTTOM_ROW_HEIGHT_DP else 0

    fun verticalScale(isLandscape: Boolean, screenHeightDp: Int): Float = when {
        isLandscape -> 0.62f
        screenHeightDp in 1..639 -> 0.86f
        else -> 1f
    }

}
