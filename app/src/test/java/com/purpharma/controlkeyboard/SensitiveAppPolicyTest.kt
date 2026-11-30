package com.purpharma.controlkeyboard

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SensitiveAppPolicyTest {
    @Test fun blocksPaymentCryptoAndAuthenticatorApps() {
        listOf("com.paypal.android.p2pmobile","com.venmo","com.revolut.revolut",
            "com.coinbase.android","com.kraken.trade","io.metamask",
            "com.wallet.crypto.trustapp","com.authy.authy","com.duosecurity.duomobile")
            .forEach { assertTrue("$it should be excluded", SensitiveAppPolicy.isSensitivePackage(it)) }
    }
    @Test fun blocksExistingSensitiveTokensIgnoringCase() {
        assertTrue(SensitiveAppPolicy.isSensitivePackage("com.example.Bitwarden"))
        assertTrue(SensitiveAppPolicy.isSensitivePackage("com.example.bankapp"))
    }
    @Test fun allowsOrdinaryAppsAndBlankNames() {
        assertFalse(SensitiveAppPolicy.isSensitivePackage("com.whatsapp"))
        assertFalse(SensitiveAppPolicy.isSensitivePackage("com.google.android.gboard"))
        assertFalse(SensitiveAppPolicy.isSensitivePackage(" "))
    }
}
