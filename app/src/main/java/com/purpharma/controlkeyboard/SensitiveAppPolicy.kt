package com.purpharma.controlkeyboard

/** Conservative exclusions for clipboard previews and personalized input. */
internal object SensitiveAppPolicy {
    private val exactSensitivePackages = setOf(
        "com.paypal.android.p2pmobile", "com.venmo", "com.revolut.revolut",
        "com.coinbase.android", "com.kraken.trade", "io.metamask",
        "com.wallet.crypto.trustapp", "com.authy.authy", "com.duosecurity.duomobile"
    )
    private val sensitivePackageTokens = listOf(
        "password", "keepass", "bitwarden", "lastpass", "1password",
        "authenticator", "vault", "wallet", "bank"
    )
    fun isSensitivePackage(packageName: String): Boolean {
        val normalized = packageName.trim().lowercase()
        return normalized.isNotEmpty() && (
            normalized in exactSensitivePackages ||
            sensitivePackageTokens.any { normalized.contains(it) }
        )
    }
}
