package com.purpharma.controlkeyboard

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class KeyboardLayoutSpecTest {
    @Test
    fun tabAppearsOnlyInTheArrowCluster() {
        assertFalse(KeyboardLayoutSpec.PROGRAMMING_NAVIGATION_KEYS.contains("TAB"))
        assertEquals("TAB", KeyboardLayoutSpec.ARROW_TAB_KEY)
    }

    @Test
    fun programmingSymbolRowsAreScrollableSizedRows() {
        assertEquals(3, KeyboardLayoutSpec.PROGRAMMING_SYMBOL_ROWS.size)
        assertTrue(KeyboardLayoutSpec.PROGRAMMING_SYMBOL_ROWS.all { it.size == 10 })
        assertEquals(48, KeyboardLayoutSpec.SYMBOL_KEY_WIDTH_DP)
    }

    @Test
    fun calculatorKeepsAllDigitsAndUsesOneUniformBottomRow() {
        val keys = KeyboardLayoutSpec.CALCULATOR_ROWS.flatten()
        assertEquals(10, ('0'..'9').count { digit -> keys.count { it == digit.toString() } == 1 })
        assertEquals(listOf("ABC", "!?#", ",", "0", "ENTER"), KeyboardLayoutSpec.CALCULATOR_ROWS.last())
        assertEquals(48, KeyboardLayoutSpec.CALCULATOR_BOTTOM_ROW_HEIGHT_DP)
        assertTrue(KeyboardLayoutSpec.CALCULATOR_OPERATIONS.containsAll(listOf(".", "-", "*", "/", "+")))
        assertTrue(keys.contains("="))
    }

    @Test
    fun verticalScaleAccountsForLandscapeAndShortScreens() {
        assertEquals(0.62f, KeyboardLayoutSpec.verticalScale(true, 800), 0.001f)
        assertEquals(0.86f, KeyboardLayoutSpec.verticalScale(false, 600), 0.001f)
        assertEquals(1.0f, KeyboardLayoutSpec.verticalScale(false, 700), 0.001f)
    }

    @Test
    fun oneHandModeCyclesOffLeftRightAndBack() {
        assertEquals(KeyboardLayoutSpec.ONE_HAND_MODE_LEFT,
            KeyboardLayoutSpec.nextOneHandMode(KeyboardLayoutSpec.ONE_HAND_MODE_OFF))
        assertEquals(KeyboardLayoutSpec.ONE_HAND_MODE_RIGHT,
            KeyboardLayoutSpec.nextOneHandMode(KeyboardLayoutSpec.ONE_HAND_MODE_LEFT))
        assertEquals(KeyboardLayoutSpec.ONE_HAND_MODE_OFF,
            KeyboardLayoutSpec.nextOneHandMode(KeyboardLayoutSpec.ONE_HAND_MODE_RIGHT))
        assertEquals(840, KeyboardLayoutSpec.oneHandWidth(1000))
    }
}
