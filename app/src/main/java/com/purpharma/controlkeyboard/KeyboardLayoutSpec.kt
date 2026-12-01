package com.purpharma.controlkeyboard

/**
 * Pure layout decisions shared by the keyboard UI and unit tests.
 * The UI still creates every key as a normal Android Button.
 */
internal object KeyboardLayoutSpec {
    const val SYMBOL_KEY_WIDTH_DP = 48
    const val CALCULATOR_BOTTOM_ROW_HEIGHT_DP = 48
    const val ONE_HAND_WIDTH_FRACTION = 0.84f

    const val ONE_HAND_MODE_OFF = 0
    const val ONE_HAND_MODE_LEFT = 1
    const val ONE_HAND_MODE_RIGHT = 2

    const val ARROW_TAB_KEY = "TAB"

    val PROGRAMMING_NAVIGATION_KEYS = listOf("HOME", "END", "DEL")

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

    fun verticalScale(isLandscape: Boolean, screenHeightDp: Int): Float = when {
        isLandscape -> 0.62f
        screenHeightDp in 1..639 -> 0.86f
        else -> 1f
    }

    fun nextOneHandMode(mode: Int): Int = when (mode) {
        ONE_HAND_MODE_OFF -> ONE_HAND_MODE_LEFT
        ONE_HAND_MODE_LEFT -> ONE_HAND_MODE_RIGHT
        else -> ONE_HAND_MODE_OFF
    }

    fun oneHandWidth(screenWidthPx: Int): Int =
        (screenWidthPx * ONE_HAND_WIDTH_FRACTION).toInt().coerceAtLeast(1)
}
