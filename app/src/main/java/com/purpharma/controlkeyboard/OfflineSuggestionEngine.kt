package com.purpharma.controlkeyboard

import android.content.Context
import android.content.SharedPreferences
import java.text.Normalizer
import java.util.Locale
import kotlin.math.abs
import kotlin.math.min

/**
 * Compact offline suggestion engine. Nothing here touches the network.
 *
 * - Built-in word lists live in assets (dictionary_en.txt, dictionary_ar.txt), most
 *   frequent word first.
 * - Words and word pairs learned on this device stay in private app storage
 *   (SharedPreferences "offline_suggestions"), are capped, and can be wiped with
 *   [clearLearned].
 * - Everything is loaded once on a background thread ([warmUp]) and then served from
 *   memory, so typing never waits on disk.
 *
 * All calls except [warmUp]'s background loading must happen on the main thread.
 */
class OfflineSuggestionEngine(private val context: Context) {

    private val prefs: SharedPreferences =
        context.getSharedPreferences("offline_suggestions", Context.MODE_PRIVATE)

    private class DictWord(val word: String, val norm: String, val bonus: Int)

    @Volatile private var ready = false
    @Volatile private var warming = false

    private var dictionary: List<DictWord> = emptyList()
    private val learned = HashMap<String, Int>()
    private val learnedNorm = HashMap<String, String>()
    private val bigrams = HashMap<String, HashMap<String, Int>>()
    private var bigramTotal = 0

    private val seedNext: Map<String, List<String>> = mapOf(
        "صباح" to listOf("الخير"),
        "مساء" to listOf("الخير", "النور"),
        "السلام" to listOf("عليكم"),
        "وعليكم" to listOf("السلام"),
        "ازيك" to listOf("عامل", "عاملة"),
        "عامل" to listOf("ايه"),
        "انا" to listOf("عايز", "عاوز", "محتاج"),
        "عايز" to listOf("اعرف", "اشتري", "اسأل"),
        "محتاج" to listOf("مساعدة", "اعرف"),
        "شكرا" to listOf("جدا"),
        "على" to listOf("فكرة", "الطول"),
        "ان" to listOf("شاء"),
        "شاء" to listOf("الله"),
        "ما" to listOf("شاء"),
        "الحمد" to listOf("لله"),
        "جزاك" to listOf("الله"),
        "مع" to listOf("السلامة"),
        "تصبح" to listOf("على"),
        "كل" to listOf("عام", "حاجة"),
        "how" to listOf("are"),
        "are" to listOf("you"),
        "good" to listOf("morning", "to"),
        "thank" to listOf("you"),
        "thanks" to listOf("a"),
        "i" to listOf("am", "need"),
        "can" to listOf("you"),
        "see" to listOf("you"),
        "let" to listOf("me"),
        "looking" to listOf("forward")
    ).entries.associate { normalize(it.key) to it.value }

    // ---------------------------------------------------------------- loading

    /** Loads the dictionary and learned data off the main thread. Safe to call repeatedly. */
    fun warmUp() {
        if (ready || warming) return
        warming = true
        Thread {
            try {
                val dict = loadDictionary()
                loadLearned()
                dictionary = dict
                ready = true
            } catch (_: Exception) {
                // Stay not-ready: suggestions simply remain empty until the next warmUp.
            } finally {
                warming = false
            }
        }.start()
    }

    private fun loadDictionary(): List<DictWord> {
        val out = ArrayList<DictWord>()
        val seen = HashSet<String>()

        fun add(raw: String, rank: Int) {
            val w = raw.trim()
            if (w.isEmpty() || w.length > 32) return
            val n = normalize(w)
            if (n.isEmpty() || !seen.add(n)) return
            out.add(DictWord(w, n, (24 - rank / 25).coerceAtLeast(0)))
        }

        for (name in DICTIONARY_FILES) {
            try {
                context.assets.open(name).bufferedReader(Charsets.UTF_8).useLines { lines ->
                    var rank = 0
                    for (line in lines) {
                        add(line, rank)
                        rank++
                    }
                }
            } catch (_: Exception) {
                // A missing file only reduces the vocabulary.
            }
        }
        SEED_WORDS.split(WORD_SPLIT).forEach { add(it, 1000) }
        return out
    }

    @Synchronized
    private fun loadLearned() {
        for ((key, value) in prefs.all) {
            if (value !is Int) continue
            when {
                key.startsWith("w:") -> {
                    val word = canonical(key.substring(2))
                    if (isLearnable(word)) learned[word] = (learned[word] ?: 0) + value
                }
                key.startsWith("b:") -> {
                    val rest = key.substring(2)
                    val bar = rest.indexOf('|')
                    if (bar > 0) {
                        val prev = rest.substring(0, bar)
                        val word = canonical(rest.substring(bar + 1))
                        if (isLearnable(word)) {
                            val inner = bigrams.getOrPut(prev) { HashMap() }
                            if (inner[word] == null) bigramTotal++
                            inner[word] = (inner[word] ?: 0) + value
                        }
                    }
                }
            }
        }
        learned.keys.forEach { learnedNorm[it] = normalize(it) }
        // Enforce the storage limits for data written by older app versions too.
        pruneIfNeeded()
    }

    // ---------------------------------------------------------------- suggestions

    @Synchronized
    fun suggestions(prefix: String, previousWord: String, limit: Int = 3): List<String> {
        if (!ready) return emptyList()
        val ctx = contextScores(normalize(previousWord))

        if (prefix.isBlank()) {
            val contextual = ctx.entries.sortedByDescending { it.value }.map { it.key }
            val frequent = learned.entries
                .filter { it.value >= MIN_COUNT }
                .sortedByDescending { it.value }
                .map { it.key }
            return (contextual + frequent).distinct().take(limit)
        }

        val target = normalize(prefix)
        val scored = ArrayList<Pair<String, Int>>()
        val seen = HashSet<String>()

        for ((word, count) in learned) {
            if (count < MIN_COUNT) continue
            val norm = learnedNorm[word] ?: continue
            val score = scoreWord(prefix, word, norm, target, count, 0, ctx) ?: continue
            scored.add(word to score)
            seen.add(norm)
        }
        for (entry in dictionary) {
            if (entry.norm in seen) continue
            val score = scoreWord(prefix, entry.word, entry.norm, target, 0, entry.bonus, ctx)
                ?: continue
            scored.add(entry.word to score)
        }

        return scored.sortedByDescending { it.second }
            .map { matchCase(prefix, it.first) }
            .distinct()
            .take(limit)
    }

    private fun contextScores(prevNorm: String): Map<String, Int> {
        if (prevNorm.isEmpty()) return emptyMap()
        val result = HashMap<String, Int>()
        bigrams[prevNorm]?.forEach { (word, count) ->
            if (count >= MIN_COUNT) result[word] = count
        }
        seedNext[prevNorm]?.forEach { word ->
            result[word] = (result[word] ?: 0) + 2
        }
        return result
    }

    private fun scoreWord(
        typed: String,
        word: String,
        norm: String,
        target: String,
        learnedCount: Int,
        dictBonus: Int,
        ctx: Map<String, Int>
    ): Int? {
        if (word == typed) return null
        val prefixMatch = norm.startsWith(target)
        val distance = when {
            prefixMatch -> 0
            target.length >= 3 -> fuzzyDistance(target, norm)
            else -> 2
        }
        if (!prefixMatch && distance > 1) return null
        val lengthGap = (norm.length - target.length).coerceAtLeast(0)
        return (if (prefixMatch) 100 else 35) +
            min(learnedCount, 40) * 4 +
            dictBonus +
            (ctx[word] ?: 0) * 9 -
            distance * 12 -
            lengthGap
    }

    // Keeps the typed capitalization for Latin words (He -> Hello, HE -> HELLO).
    private fun matchCase(typed: String, word: String): String {
        if (typed.isEmpty() || word.none { it in 'a'..'z' }) return word
        val letters = typed.filter { it.isLetter() }
        return when {
            letters.length > 1 && letters.all { it.isUpperCase() } -> word.uppercase(Locale.ROOT)
            typed[0].isUpperCase() -> word.replaceFirstChar { it.uppercaseChar() }
            else -> word
        }
    }

    // ---------------------------------------------------------------- learning

    @Synchronized
    fun learnSentenceContext(textBeforeCursor: String) {
        if (!ready) return
        val tokens = textBeforeCursor.trim().split(WORD_SPLIT).filter { it.isNotBlank() }
        if (tokens.isEmpty()) return
        val current = tokens.last()
        if (!isLearnable(current)) return

        val word = canonical(current)
        val previous = tokens.getOrNull(tokens.lastIndex - 1)?.takeIf { isLearnable(it) }

        val editor = prefs.edit()
        val newCount = ((learned[word] ?: 0) + 1).coerceAtMost(MAX_COUNT)
        learned[word] = newCount
        learnedNorm[word] = normalize(word)
        editor.putInt("w:$word", newCount)

        if (previous != null) {
            val prevNorm = normalize(previous)
            val inner = bigrams.getOrPut(prevNorm) { HashMap() }
            val old = inner[word]
            if (old == null) bigramTotal++
            val pairCount = ((old ?: 0) + 1).coerceAtMost(MAX_COUNT)
            inner[word] = pairCount
            editor.putInt("b:$prevNorm|$word", pairCount)
        }
        editor.apply()
        pruneIfNeeded()
    }

    /** Deletes only locally learned words and pairs; the built-in vocabulary stays. */
    @Synchronized
    fun clearLearned() {
        learned.clear()
        learnedNorm.clear()
        bigrams.clear()
        bigramTotal = 0
        prefs.edit().clear().apply()
    }

    // Keeps storage bounded: drops one-off entries first, then rarely used ones.
    @Synchronized
    private fun pruneIfNeeded() {
        if (learned.size <= MAX_WORDS && bigramTotal <= MAX_PAIRS) return
        val editor = prefs.edit()
        for (pass in 1..2) {
            val wordIt = learned.entries.iterator()
            while (wordIt.hasNext()) {
                val e = wordIt.next()
                if (e.value <= pass) {
                    editor.remove("w:${e.key}")
                    learnedNorm.remove(e.key)
                    wordIt.remove()
                }
            }
            val outerIt = bigrams.entries.iterator()
            while (outerIt.hasNext()) {
                val outer = outerIt.next()
                val innerIt = outer.value.entries.iterator()
                while (innerIt.hasNext()) {
                    val e = innerIt.next()
                    if (e.value <= pass) {
                        editor.remove("b:${outer.key}|${e.key}")
                        bigramTotal--
                        innerIt.remove()
                    }
                }
                if (outer.value.isEmpty()) outerIt.remove()
            }
            if (learned.size <= MAX_WORDS && bigramTotal <= MAX_PAIRS) break
        }
        editor.apply()
    }

    // Letters (and inner apostrophes) only, 2..32 chars: no numbers, codes, links or keys.
    private fun isLearnable(word: String): Boolean {
        if (word.length !in 2..32) return false
        if (!word.first().isLetter() || !word.last().isLetter()) return false
        return word.all { it.isLetter() || it == '\'' || it == '\u2019' }
    }

    // Stored form: no Arabic diacritics, Latin words in lower case.
    private fun canonical(word: String): String {
        val clean = word.replace(MARKS, "")
        return if (clean.any { it in 'a'..'z' || it in 'A'..'Z' }) clean.lowercase(Locale.ROOT)
        else clean
    }

    // ---------------------------------------------------------------- text helpers

    private fun normalize(value: String): String {
        val noMarks = Normalizer.normalize(value, Normalizer.Form.NFD)
            .replace(MARKS, "")
        return noMarks.lowercase(Locale.ROOT)
            .replace("\u0640", "")
            .replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
            .replace('ى', 'ي').replace('ة', 'ه')
    }

    // Distance (0, 1 or 2 meaning "too far") between what was typed and a word, also
    // comparing against the word's beginning so mid-word typos are still caught.
    private fun fuzzyDistance(target: String, norm: String): Int {
        var best = editDistanceAtMostOne(target, norm)
        if (best == 0) return 0
        val n = target.length
        for (len in (n - 1)..(n + 1)) {
            if (len < 2 || len >= norm.length) continue
            best = min(best, editDistanceAtMostOne(target, norm.substring(0, len)))
        }
        return best
    }

    // 0 = same, 1 = one substitution / insertion / deletion / adjacent swap, 2 = farther.
    private fun editDistanceAtMostOne(a: String, b: String): Int {
        if (abs(a.length - b.length) > 1) return 2
        if (a.length == b.length) {
            val mismatches = a.indices.filter { a[it] != b[it] }
            return when (mismatches.size) {
                0 -> 0
                1 -> 1
                2 -> {
                    val i = mismatches[0]
                    val j = mismatches[1]
                    if (j == i + 1 && a[i] == b[j] && a[j] == b[i]) 1 else 2
                }
                else -> 2
            }
        }
        val shorter = if (a.length < b.length) a else b
        val longer = if (a.length < b.length) b else a
        var i = 0
        var j = 0
        var edits = 0
        while (i < shorter.length && j < longer.length) {
            if (shorter[i] == longer[j]) {
                i++
                j++
            } else {
                edits++
                if (edits > 1) return 2
                j++
            }
        }
        edits += (shorter.length - i) + (longer.length - j)
        return if (edits <= 1) edits else 2
    }

    companion object {
        @Volatile
        private var instance: OfflineSuggestionEngine? = null

        /**
         * One engine per app process, shared by the keyboard service and the setup screen,
         * so "clear learned words" also empties what the running keyboard holds in memory.
         */
        fun get(context: Context): OfflineSuggestionEngine =
            instance ?: synchronized(this) {
                instance ?: OfflineSuggestionEngine(context.applicationContext).also {
                    instance = it
                }
            }

        private const val MIN_COUNT = 2
        private const val MAX_COUNT = 500
        private const val MAX_WORDS = 4000
        private const val MAX_PAIRS = 8000

        private val DICTIONARY_FILES = listOf("dictionary_en.txt", "dictionary_ar.txt")

        // Splits on anything that is not a letter, digit or apostrophe.
        private val WORD_SPLIT = Regex("[^\\p{L}\\p{N}'\u2019]+")
        private val MARKS = Regex("\\p{Mn}+")

        private const val SEED_WORDS =
            "انا انت انتي احنا هو هي هم ده دي دول اللي اللى على علي في فى من الى مع مش كان كانت يكون " +
            "عايز عاوز عايزة ممكن لو طيب تمام شكرا شكراً معلش ازيك عامل اخبار ايه ليه امتى فين " +
            "صباح الخير مساء النور السلام عليكم وعليكم حاضر بعدين دلوقتي النهارده بكرة امبارح " +
            "البيت الشغل الشركة الموبايل الكمبيوتر الكيبورد الكتابة رسالة جديدة ابعت ابعتلي " +
            "محتاج محتاجه عايزك تساعدني خلينا نكمل الموضوع الفكرة المشروع التطبيق البرنامج " +
            "كبير صغير كويس ممتاز جميل جديد قديم سريع سهل صعب مضبوط صح غلط جدا قوي اوي " +
            "مصر القاهرة اسكندرية الاسكندرية العربية الانجليزي عربي انجليزي كلمة كلمات توقع اقتراح " +
            "keyboard control phone android samsung hello hi thanks thank please yes no " +
            "message word words suggestion prediction smart offline project app application mobile"
    }
}