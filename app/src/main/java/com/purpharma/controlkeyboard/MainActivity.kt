package com.purpharma.controlkeyboard

import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.graphics.Color
import android.view.Gravity
import android.view.View
import android.provider.Settings
import android.view.WindowInsets
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

class MainActivity : Activity() {
    private lateinit var status: TextView
    private lateinit var enableButton: Button
    private lateinit var defaultButton: Button
    private lateinit var clearLearnedButton: Button
    private lateinit var privacyButton: Button

    // Public address of the privacy policy page. While this is empty the button shows the
    // same policy as text inside the app. Put the published page address here (for example
    // a GitHub Pages link) before the Google Play release.
    private val privacyPolicyUrl = ""

    private fun imeComponent() = ComponentName(this, ControlKeyboardService::class.java)

    private fun isEnabled(): Boolean {
        val imm = getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager
        val target = imeComponent().flattenToString()
        return imm.enabledInputMethodList.any { it.id == target }
    }

    private fun isDefault(): Boolean {
        val current = Settings.Secure.getString(
            contentResolver,
            Settings.Secure.DEFAULT_INPUT_METHOD
        )
        return current == imeComponent().flattenToString()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(28), dp(36), dp(28), dp(28))
        }

        val title = TextView(this).apply {
            text = "إعداد Control Keyboard"
            textSize = 25f
            gravity = Gravity.START
            textAlignment = View.TEXT_ALIGNMENT_VIEW_START
        }
        status = TextView(this).apply {
            textSize = 18f
            gravity = Gravity.START
            textAlignment = View.TEXT_ALIGNMENT_VIEW_START
            setPadding(0, dp(24), 0, dp(24))
        }
        enableButton = Button(this).apply {
            text = "1. تفعيل لوحة المفاتيح"
            setOnClickListener {
                startActivity(Intent(Settings.ACTION_INPUT_METHOD_SETTINGS))
            }
        }
        defaultButton = Button(this).apply {
            text = "2. اختيارها كلوحة افتراضية"
            setOnClickListener {
                val imm = getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager
                imm.showInputMethodPicker()
            }
        }
        clearLearnedButton = Button(this).apply {
            text = "مسح الكلمات المتعلمة"
            setOnClickListener {
                AlertDialog.Builder(this@MainActivity)
                    .setTitle("مسح الكلمات المتعلمة")
                    .setMessage("سيتم حذف الكلمات والسياقات التي تعلمتها لوحة المفاتيح من هذا الجهاز. لن تتأثر الكلمات الأساسية أو إعدادات الكيبورد.")
                    .setNegativeButton("إلغاء", null)
                    .setPositiveButton("مسح") { _, _ ->
                        // Same engine instance the keyboard uses, so the keyboard
                        // forgets the words immediately too.
                        OfflineSuggestionEngine.get(this@MainActivity).clearLearned()
                        status.text = "تم مسح الكلمات المتعلمة من هذا الجهاز."
                    }
                    .show()
            }
        }
        privacyButton = Button(this).apply {
            text = "سياسة الخصوصية"
            setOnClickListener { showPrivacyPolicy() }
        }

        listOf(enableButton, defaultButton, clearLearnedButton, privacyButton).forEach(::styleActionButton)

        root.addView(title)
        root.addView(status)
        root.addView(enableButton)
        root.addView(defaultButton)
        root.addView(clearLearnedButton)
        val privacyDivider = View(this).apply {
            setBackgroundColor(Color.rgb(220, 220, 220))
        }
        root.addView(privacyDivider, LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, dp(1)
        ).apply {
            topMargin = dp(12)
            bottomMargin = dp(8)
        })
        root.addView(privacyButton)

        val scroll = ScrollView(this).apply { addView(root) }

        // Android 15+ draws apps edge to edge: keep the content clear of the system bars.
        if (Build.VERSION.SDK_INT >= 35) {
            scroll.setOnApplyWindowInsetsListener { v, insets ->
                val bars = insets.getInsets(WindowInsets.Type.systemBars())
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom)
                insets
            }
        }

        setContentView(scroll)
        refreshSetup()
    }

    override fun onResume() {
        super.onResume()
        if (::status.isInitialized) refreshSetup()
    }

    private fun dp(value: Int): Int =
        (value * resources.displayMetrics.density + 0.5f).toInt()

    private fun styleActionButton(button: Button) {
        button.gravity = Gravity.CENTER_VERTICAL or Gravity.START
        button.textAlignment = View.TEXT_ALIGNMENT_VIEW_START
        button.setPadding(dp(16), dp(8), dp(16), dp(8))
    }

    private fun showPrivacyPolicy() {
        if (privacyPolicyUrl.isNotBlank()) {
            try {
                startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(privacyPolicyUrl)))
                return
            } catch (_: ActivityNotFoundException) {
                // No browser available: fall back to the in-app text below.
            }
        }
        AlertDialog.Builder(this)
            .setTitle("سياسة الخصوصية")
            .setMessage(PRIVACY_SUMMARY)
            .setPositiveButton("حسنًا", null)
            .show()
    }

    private fun refreshSetup() {
        val enabled = isEnabled()
        val selected = isDefault()

        status.text = when {
            !enabled -> "الخطوة الأولى مطلوبة: فعّل Control Keyboard من إعدادات أندرويد. لن نختارها بدلًا منك."
            !selected -> "تم التفعيل. الخطوة الثانية: اختر Control Keyboard بنفسك من نافذة لوحات المفاتيح."
            else -> "اكتمل الإعداد. Control Keyboard مفعّلة ومختارة كلوحة افتراضية."
        }

        enableButton.isEnabled = !enabled
        defaultButton.isEnabled = enabled && !selected
    }

    private companion object {
        const val PRIVACY_SUMMARY =
            "لا يجمع Control Keyboard أي بيانات، ولا يرسل ما تكتبه إلى أي جهة، " +
            "ولا يطلب أي صلاحيات، ولا حتى الإنترنت.\n\n" +
            "تُحفظ الكلمات المتعلَّمة (حروف فقط) وأزواج الكلمات على جهازك فقط، بحد أقصى، " +
            "ولا تدخل في النسخ الاحتياطي، ويمكنك مسحها من هذه الشاشة.\n\n" +
            "لا يتعلم التطبيق ولا يقترح في حقول كلمات المرور والبريد الإلكتروني والروابط والعناوين، " +
            "ولا في الحقول التي تطلب عدم التعلم الشخصي، ولا في المتصفحات ومحاكيات الطرفية " +
            "ومحررات الأكواد وتطبيقات كلمات المرور والبنوك والمحافظ والدفع والعملات الرقمية والمصادقة.\n\n" +
            "قد تُقرأ الحافظة أثناء ظهور لوحة المفاتيح لعرض معاينة قصيرة للنص المنسوخ " +
            "خلال آخر 5 دقائق، وذلك في حقول النص العادية فقط. تُخفى المعاينة في حقول " +
            "كلمات المرور والبريد الإلكتروني والروابط والعناوين والحقول التي تطلب عدم " +
            "الاقتراحات أو التعلم الشخصي، وكذلك في المتصفحات ومحررات الأكواد والتطبيقات " +
            "الحساسة مثل تطبيقات البنوك ومديري كلمات المرور. لا تُخزَّن بيانات الحافظة " +
            "ولا تدخل في التعلم ولا تُرسَل. ويُتجاهل المحتوى الذي يعلّمه التطبيق المصدر " +
            "على أنه حساس. لا يُدرَج نص المعاينة إلا عندما تضغط عليه؛ وتظل أوامر اللصق " +
            "الصريحة المنفصلة متاحة وفق التطبيق والحقل المستهدف.\n\n" +
            "لا توجد إعلانات ولا أدوات تحليل."
    }
}