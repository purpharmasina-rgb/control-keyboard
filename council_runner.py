"""محرك مجلس القرار: جولة عمياء، جولة رد، ثم حكم.

التدفق:
1. جولة أولى عمياء: كل عضو يجيب على السؤال دون أن يرى إجابات الآخرين، فالحكم لا يتأثر بالوفاق المبكر.
2. جولة رد: كل عضو يرى آراء الآخرين ويكتب ردًا، ويعلن صراحة هل غيّر رأيه أم تمسك به.
3. حكم: عضو رابع يقرأ كل شيء ويكتب أي حجة أقوى ولماذا، ومن غيّر رأيه ومن ثبت.

كل نص يُسجَّل منفصلًا (المرحلة، الدور، الموديل، النص) في ملف JSON بجانب الماركداون.

تشغيل حقيقي:  OPENROUTER_API_KEY=... python council_runner.py
تشغيل وهمي بدون شبكة:  python council_runner.py --backend stub --council-file /tmp/c.md --json-out /tmp/c.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:  # الحزمة مطلوبة فقط للموديل الحقيقي؛ الاختبار الوهمي يعمل بدونها
    import requests
except ImportError:  # pragma: no cover
    requests = None  # type: ignore[assignment]

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_COUNCIL_FILE = Path("council.md")
DEFAULT_JSON_FILE = Path("council_output.json")
OUTPUT_MARKER = "<!-- COUNCIL:OUTPUT -->"
DONE_MARKER = "<!-- COUNCIL_DONE -->"
PARTIAL_PREFIX = "<!-- COUNCIL_PARTIAL:"
TIMEOUT = (10, 90)

STAGE_BLIND = "blind"
STAGE_REBUTTAL = "rebuttal"
STAGE_VERDICT = "verdict"

STANCE_CHANGED = "changed"
STANCE_HELD = "held"
STANCE_UNKNOWN = "unknown"

STANCE_LABELS = {
    STANCE_CHANGED: "غيّر رأيه",
    STANCE_HELD: "تمسك برأيه",
    STANCE_UNKNOWN: "لم يحدد موقفه",
}

# كل معرّفات الموديلات هنا مأخوذة من قائمة OpenRouter الحية للموديلات المجانية
# (https://openrouter.ai/api/v1/models، الموديلات المنتهية بـ :free) وقت بناء هذه النسخة.
ROLES: List[Dict[str, Any]] = [
    {
        "key": "architect",
        "role": "المعماري الإبداعي وتجربة المستخدم",
        "instruction": "اكتشف فرصة ابتكار كبيرة، وصغ تجربة استخدام مختلفة وقابلة للتطبيق.",
        "models": [
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "z-ai/glm-5.3:free",
            "google/gemma-4-31b-it:free",
            "nvidia/nemotron-3.5-super-vl:free",
        ],
    },
    {
        "key": "engineer",
        "role": "كبير المهندسين ومراجع المعمارية",
        "instruction": "حوّل الفكرة إلى بنية تقنية، وحدد المكونات والبيانات والخصوصية والمخاطر وخطة بناء واقعية.",
        "models": [
            "nvidia/nemotron-3.5-lightning:free",
            "google/gemma-4-26b-a4b-it:free",
            "recursive/flint-v1.1:free",
            "nvidia/nemotron-3.5-super-vl:free",
        ],
    },
    {
        "key": "strategist",
        "role": "استراتيجي المنتج وناقد السيناريوهات",
        "instruction": "اختبر الفكرة ضد الاستخدام الحقيقي والمنافسة والقيود، ثم اقترح خطة MVP ومقاييس نجاح.",
        "models": [
            "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
            "google/gemma-4-31b-it:free",
            "z-ai/glm-5.3:free",
            "nvidia/nemotron-3.5-lightning:free",
        ],
    },
]

JUDGE: Dict[str, Any] = {
    "key": "judge",
    "role": "الحكم",
    "instruction": "اقرأ كل الآراء والردود، واحكم على الحجج بمعيار الحكم المذكور فقط.",
    "models": [
        "nvidia/nemotron-3-ultra-550b-a55b:free",
        "z-ai/glm-5.3:free",
        "google/gemma-4-31b-it:free",
        "google/gemma-4-26b-a4b-it:free",
        "recursive/flint-v1.1:free",
        "nvidia/nemotron-3.5-super-vl:free",
        "nvidia/nemotron-3.5-lightning:free",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    ],
}

SYSTEM_PROMPT = (
    "أنت عضو متخصص في مجلس قرار. اكتب الرأي النهائي بالعربية فقط. "
    "لا تكتب خطة صياغة أو ملاحظات تحضيرية أو تعليمات للمحرر. "
    "لا تعرض التفكير الداخلي. ابدأ مباشرة بالرأي والتحليل والقرارات."
)

JUDGE_SYSTEM_PROMPT = (
    "أنت حكم في مجلس قرار. اكتب حكمك بالعربية فقط. "
    "لا تعرض التفكير الداخلي، ولا تضف حججًا جديدة من عندك، "
    "ولا تجامل أحدًا: احكم على الحجج كما وردت وبمعيار الحكم المذكور."
)

META_MARKERS = (
    "we need to produce", "need to produce", "let's craft", "lets craft",
    "let's draft", "lets draft", "now check", "word count", "need mention",
    "must act as", "we need answer", "we need to write", "we need to respond",
    "i should answer", "i need to", "we should", "let me", "chain of thought",
    "internal reasoning", "final only", "the user asked", "the user wants",
    "proceed:", "let's write", "lets write", "here is the plan",
    "here's the plan", "write in arabic", "around 500 words",
    "check word count", "سأقوم بكتابة", "سأكتب الإجابة",
    "يجب أن أقدم", "دعني أصوغ", "أحتاج إلى كتابة", "الآن سأكتب",
    "سأقوم بصياغة",
)


class CouncilInputError(ValueError):
    """ملف council.md لا يحتوي سؤالًا أو معيار حكم صالحًا."""


class CouncilBackendError(RuntimeError):
    """إعداد الموديل الحقيقي ناقص."""


# --------------------------------------------------------------------------
# قراءة council.md
# --------------------------------------------------------------------------

@dataclass
class CouncilInput:
    head: str        # كل ما قبل علامة الإخراج، يُعاد كما هو
    question: str
    criterion: str
    context: str


def extract_section(text: str, title: str) -> str:
    pattern = re.compile(
        rf"^##\s*{re.escape(title)}\s*$(.*?)(?=^##\s+|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(text)
    return match.group(1).strip() if match else ""


def count_list_items(text: str) -> int:
    return len(re.findall(r"^\s*(?:\d+[.)]|[-*•])\s+\S", text, re.MULTILINE))


def split_head(text: str) -> str:
    """كل ما قبل سطر علامة الإخراج. القطع على السطر نفسه فقط، لا على أي ذكر لها في نص."""
    pattern = re.compile(rf"^{re.escape(OUTPUT_MARKER)}\s*$", re.MULTILINE)
    match = pattern.search(text)
    head = text[: match.start()] if match else text
    return head.rstrip() + "\n"


def parse_council(text: str) -> CouncilInput:
    head = split_head(text)
    question = extract_section(head, "السؤال")
    criterion = extract_section(head, "معيار الحكم")
    context = extract_section(head, "السياق والقيود")
    if len(question) < 40:
        raise CouncilInputError(
            "حقل «## السؤال» مفقود أو أقصر من 40 حرفًا. "
            "المجلس يحتاج سؤالًا محددًا يمكن الحكم على إجابته، لا سؤال رأي عام."
        )
    if len(criterion) < 40 or count_list_items(criterion) < 2:
        raise CouncilInputError(
            "حقل «## معيار الحكم» مفقود أو بلا معايير. "
            "اكتب معيارين مرقمين على الأقل يحكم بهما الحكم على الآراء."
        )
    return CouncilInput(head=head, question=question, criterion=criterion, context=context)


# --------------------------------------------------------------------------
# فحص جودة النص
# --------------------------------------------------------------------------

def validate_text(text: str, min_chars: int, min_arabic: int) -> str:
    """يعيد سبب الرفض، أو نصًا فارغًا إذا كان الرد صالحًا."""
    answer = (text or "").strip()
    if not answer:
        return "Empty response"
    if answer.endswith("**") and answer.count("**") % 2 == 1:
        answer = answer[:-2].rstrip()
    lowered = answer.lower()
    if any(marker in lowered for marker in META_MARKERS):
        return f"Rejected output quality; sample={answer[:90]!r}"
    arabic_chars = len(re.findall(r"[\u0600-\u06FF]", answer))
    if arabic_chars < min_arabic or len(answer) < min_chars:
        return (
            f"Rejected output quality (arabic={arabic_chars} chars={len(answer)}); "
            f"sample={answer[:90]!r}"
        )
    return ""


def parse_stance(text: str) -> str:
    head = (text or "")[:400]
    match = re.search(r"الموقف\s*[:\-]\s*(غيّرت|غيرت|غَيّرت|تمسكت|متمسك|ثابت)", head)
    if not match:
        return STANCE_UNKNOWN
    return STANCE_CHANGED if "غ" in match.group(1) else STANCE_HELD


# --------------------------------------------------------------------------
# بناء الطلبات
# --------------------------------------------------------------------------

def build_blind_prompt(cfg: CouncilInput, role_cfg: Dict[str, Any]) -> str:
    return f"""أنت عضو في مجلس قرار، ودورك: {role_cfg['role']}
مهمتك: {role_cfg['instruction']}

## السؤال
{cfg.question}

## معيار الحكم الذي سيُحكم به على الآراء
{cfg.criterion}

## السياق والقيود
{cfg.context or "لا توجد قيود إضافية."}

## المطلوب الآن (جولة أولى عمياء)
اكتب رأيك المستقل قبل أن ترى أي رأي آخر. لا أحد من الأعضاء قرأ ردك، وأنت لم تقرأ ردودهم.
- ابدأ بقرار صريح يجيب عن السؤال.
- ادعمه بحجتين على الأكثر، كل حجة مرتبطة بمعيار الحكم.
- اذكر أقوى اعتراض على رأيك ثم رد عليه.
- التزم بالقيود المذكورة، ولا تفترض ميزانية أو خدمات مدفوعة.
- اكتب بين 150 و250 كلمة، بالعربية فقط، بدون مقدمة ولا ملاحظات عن طريقة إعداد الإجابة.
"""


def build_rebuttal_prompt(
    cfg: CouncilInput,
    role_cfg: Dict[str, Any],
    own: "StageResult",
    others: Sequence["StageResult"],
) -> str:
    others_block = "\n\n".join(
        f"### {item.role}\n{item.text}" for item in others
    ) or "لم ينجح أي عضو آخر في الجولة الأولى."
    return f"""أنت عضو في مجلس قرار، ودورك: {role_cfg['role']}
مهمتك: {role_cfg['instruction']}

## السؤال
{cfg.question}

## معيار الحكم
{cfg.criterion}

## السياق والقيود
{cfg.context or "لا توجد قيود إضافية."}

## رأيك في الجولة الأولى (عمياء)
{own.text}

## آراء الأعضاء الآخرين في الجولة الأولى
{others_block}

## المطلوب الآن (جولة الرد)
اقرأ آراء الآخرين بجدية، ثم اكتب ردًا:
- ابدأ بسطر واحد فقط بهذا الشكل بالضبط: «الموقف: غيّرت رأيي» أو «الموقف: تمسكت برأيي».
- بيّن أقوى نقطة عند كل عضو آخر، وهل حرّكت موقفك أم لا.
- إن غيّرت رأيك، قل بوضوح إلى أي رأي انتقلت وبأي حجة.
- إن تمسكت، رد على أقوى اعتراض وُجّه إليك تحديدًا، لا على رأيك السابق.
- لا تكرر رأيك الأول كاملًا، ولا تخرج عن السؤال.
- اكتب بين 120 و220 كلمة، بالعربية فقط، بدون مقدمة ولا ملاحظات عن الصياغة.
"""


def build_verdict_prompt(
    cfg: CouncilInput,
    blind: Sequence["StageResult"],
    rebuttals: Sequence["StageResult"],
) -> str:
    blind_block = "\n\n".join(
        f"### {item.role}\n{item.text}" for item in blind if item.text
    )
    rebuttal_block = "\n\n".join(
        f"### {item.role} — ({STANCE_LABELS.get(item.stance, STANCE_LABELS[STANCE_UNKNOWN])})\n{item.text}"
        for item in rebuttals
        if item.text
    )
    missing = [item.role for item in blind if not item.text]
    missing_line = (
        f"\nملاحظة: هذه الأدوار لم تُنتج رأيًا صالحًا: {', '.join(missing)}.\n"
        if missing
        else ""
    )
    return f"""أنت حكم المجلس. لا رأي لك في موضوع السؤال، ومهمتك الحكم على الحجج المقدمة.

## السؤال
{cfg.question}

## معيار الحكم
{cfg.criterion}

## السياق والقيود
{cfg.context or "لا توجد قيود إضافية."}

## آراء الجولة الأولى (عمياء)
{blind_block}

## ردود الجولة الثانية
{rebuttal_block}
{missing_line}
## المطلوب الآن
اكتب حكمك في 200 إلى 300 كلمة، بالعربية، بهذا الترتيب:
1. أقوى حجة في المجلس كله: صاحبها، ونصها في سطر، ولماذا هي الأقوى بحسب معيار الحكم.
2. أضعف حجة أو أضعف رد: صاحبها ولماذا سقط.
3. من غيّر رأيه ومن تمسك به، وهل كان التغيير مبررًا أم مجاملة.
4. القرار النهائي الذي ترجحه أنت كحكم، مع سبب واحد حاسم.
لا تضف حججًا جديدة، ولا تصف نبرة الكلام، والتزم بمعيار الحكم المذكور وحده.
"""


# --------------------------------------------------------------------------
# الواجهات الخلفية للموديلات
# --------------------------------------------------------------------------

class StubBackend:
    """موديل وهمي: بلا مفتاح وبلا شبكة. يسجّل كل طلب ليُفحص الترتيب والعزل."""

    name = "stub"

    def __init__(self, overrides: Optional[Dict[Tuple[str, str], str]] = None):
        self.calls: List[Dict[str, Any]] = []
        self.overrides = overrides or {}

    def complete_once(
        self, model_id: str, prompt: str, meta: Dict[str, Any]
    ) -> Tuple[str, str, str]:
        self.calls.append({"model": model_id, "prompt": prompt, **meta})
        key = (meta.get("stage", ""), meta.get("role_key", ""))
        text = self.overrides.get(key) or stub_answer(meta)
        return text, model_id, ""


def stub_answer(meta: Dict[str, Any]) -> str:
    stage = meta.get("stage", "")
    role_key = meta.get("role_key", "")
    token = f"[[{stage}:{role_key}]]"
    if stage == STAGE_VERDICT:
        body = (
            "أقوى حجة في المجلس هي حجة كبير المهندسين، لأنها حوّلت الادعاء إلى قياس "
            "يمكن التحقق منه: زمن استجابة أقل من خمسين مللي ثانية وحجم ملف لا يتجاوز "
            "أربعة ميجابايت على جهاز متوسط. أضعف حجة هي حجة المعماري، لأنها وعدت "
            "بتحليل نحوي كامل بلا تقدير تكلفة ولا خطة قياس. غيّر كبير المهندسين رأيه "
            "بعد رد الاستراتيجي عندما قبل تأجيل تحليل الجملة الكامل، وكان تغييره "
            "مبررًا لأنه استند إلى قياس لا إلى مجاملة. القرار النهائي: نبني نموذجًا "
            "صغيرًا للتنبؤ بوسم الكلمة التالية على الجهاز أولًا، ونؤجل التحليل النحوي "
            "الكامل حتى تثبت الأرقام أن الجهاز المتوسط يحتمله."
        )
    elif stage == STAGE_REBUTTAL:
        if role_key == "engineer":
            body = (
                "الموقف: غيّرت رأيي. أقوى نقطة عند الاستراتيجي أن المستخدم لا يشتري "
                "تحليلًا نحويًا، بل يشتري كتابة أسرع، وأن أي ميزة لا تُقاس بزمن استجابة "
                "لا يمكن الدفاع عنها أمام المنافسة. لذلك أنتقل إلى رأيه جزئيًا: نبدأ "
                "بالتنبؤ بوسم الكلمة التالية على الجهاز، ونقيس زمن الاستجابة قبل أي "
                "توسع. أما اعتراض المعماري بأن التأجيل يقتل التميز فهو صحيح جزئيًا، "
                "لكن التميز الذي لا يعمل على جهاز متوسط ليس تميزًا. أضعف نقطة عند "
                "المعماري أنه لم يذكر كيف نقيس جودة التحليل النحوي أصلًا."
            )
        else:
            body = (
                "الموقف: تمسكت برأيي. أقوى نقطة عند كبير المهندسين أن الخدمة تُقتل عند "
                "ضغط الذاكرة، وهذا قيد حقيقي لا يُتجاوز بالحماس. لكن اعتراضه لا يهدم "
                "رأيي: طلبت تحليلًا نحويًا خفيفًا لا نموذجًا كاملًا، وهو نفسه اقترح "
                "وسم الكلمة التالية، وهو جزء من التحليل النحوي. أما الاستراتيجي فأقوى "
                "نقطة عنده أن المستخدم يقيس السرعة لا الوصف النحوي، وأنا أوافقه على "
                "المقياس وأختلف على الترتيب. أضعف نقطة عنده أنه يؤجل كل تميز إلى ما "
                "بعد قياس لم يحدد له رقمًا. أتمسك بالبناء الآن مع مقياس واضح للجودة."
            )
    else:
        bodies = {
            "architect": (
                "القرار: نبني ميزة واحدة هي شريط اقتراح سياقي يفهم الجملة العربية، "
                "ونلتزم بها في الإصدار القادم بدل الاكتفاء بتصحيح إملائي محسّن. "
                "الحجة الأولى: التصحيح المحسّن ميزة يملكها كل منافس، فلا تعطي المستخدم "
                "سببًا للانتقال إلينا. الحجة الثانية: المستخدم العربي يكتب جملًا طويلة "
                "فيقل خطؤه إذا عرف السياق لا الكلمة فقط. أقوى اعتراض: النموذج قد يثقل "
                "على الهاتف المتوسط، والرد أننا نبدأ بنموذج صغير جدًا ونقيسه قبل التوسع."
            ),
            "engineer": (
                "القرار: نبني تنبؤًا بوسم الكلمة التالية على الجهاز، ونؤجل التحليل "
                "النحوي الكامل. الحجة الأولى: خدمة لوحة المفاتيح تُقتل عند ضغط الذاكرة، "
                "فحجم النموذج وزمن تحميله هما القرار الحقيقي. الحجة الثانية: كل ميزة "
                "بلا قياس معلن لا يمكن الدفاع عنها. أقوى اعتراض: التأجيل يمحو التميز، "
                "والرد أن التميز القابل للقياس هو ما يبقى بعد أول تحديث."
            ),
            "strategist": (
                "القرار: نبدأ بتصحيح وتنبؤ محسّنين، ونؤجل أي وعد بفهم الجملة حتى نرى "
                "أرقام احتفاظ حقيقية. الحجة الأولى: المستخدم يقيس سرعة الكتابة لا عمق "
                "التحليل. الحجة الثانية: كل أسبوع في ميزة غير مقيسة يؤخر الإطلاق. "
                "أقوى اعتراض: التأجيل يجعلنا نسخة من المنافس، والرد أن السعر والسرعة "
                "هما التميز في هذا السوق."
            ),
        }
        body = bodies.get(role_key, "القرار: نبني الميزة الأصغر القابلة للقياس أولًا.")
    return f"{token}\n{body}"


class OpenRouterBackend:
    name = "openrouter"

    def __init__(
        self,
        api_key: str,
        url: str = OPENROUTER_URL,
        timeout: Tuple[int, int] = TIMEOUT,
        session: Any = None,
    ):
        if requests is None:
            raise CouncilBackendError(
                "حزمة requests غير مثبتة: python -m pip install requests"
            )
        if not (api_key or "").strip():
            raise CouncilBackendError("OPENROUTER_API_KEY is missing.")
        self.api_key = api_key.strip()
        self.url = url
        self.timeout = timeout
        self.session = session or requests.Session()

    def complete_once(
        self, model_id: str, prompt: str, meta: Dict[str, Any]
    ) -> Tuple[str, str, str]:
        system_prompt = (
            JUDGE_SYSTEM_PROMPT if meta.get("stage") == STAGE_VERDICT else SYSTEM_PROMPT
        )
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/purpharmasina-rgb/control-keyboard",
            "X-Title": "PurePharma AI Council - Free Models",
        }
        payload: Dict[str, Any] = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": meta.get("max_tokens", 1400),
            "temperature": meta.get("temperature", 0.3),
        }
        if model_id.startswith("nvidia/nemotron") or model_id.startswith("inclusionai/"):
            # نحفظ ميزانية الإخراج للإجابة الظاهرة، لا للتفكير المخفي.
            payload["reasoning"] = {"enabled": False}
        if model_id.startswith("nvidia/nemotron"):
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        try:
            response = self.session.post(
                self.url, headers=headers, json=payload, timeout=self.timeout
            )
        except requests.Timeout:
            return "", model_id, "Request timeout"
        except requests.RequestException as exc:
            return "", model_id, str(exc)[:180]
        if not response.ok:
            return "", model_id, f"HTTP {response.status_code}: {response.text[:260]}"
        try:
            result = response.json()
        except ValueError:
            return "", model_id, "Invalid JSON response"
        served_model = str(result.get("model") or model_id)
        choices = result.get("choices") or []
        if choices and choices[0].get("finish_reason") == "length":
            return "", served_model, "Output truncated at max_tokens; retrying another free endpoint"
        message = (choices[0].get("message") or {}) if choices else {}
        content = message.get("content")
        if isinstance(content, list):
            content = "\n".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        content = (content or "").strip()
        if not content:
            return "", served_model, "Empty response"
        return content, served_model, ""


# --------------------------------------------------------------------------
# تشغيل المجلس
# --------------------------------------------------------------------------

@dataclass
class StageResult:
    stage: str
    role_key: str
    role: str
    model: str = ""
    text: str = ""
    stance: str = STANCE_UNKNOWN
    error: str = ""


@dataclass
class CouncilRun:
    blind: List[StageResult] = field(default_factory=list)
    rebuttals: List[StageResult] = field(default_factory=list)
    verdict: Optional[StageResult] = None

    @property
    def complete(self) -> bool:
        return (
            bool(self.verdict and self.verdict.text)
            and all(item.text for item in self.blind)
            and all(item.text for item in self.rebuttals)
        )


def ask_role(
    backend: Any,
    config: Dict[str, Any],
    prompt: str,
    taken_models: set,
    stage: str,
    min_chars: int,
    min_arabic: int,
    log=print,
    sleep=time.sleep,
    avoid_models: Sequence[str] = (),
) -> Tuple[str, str, str]:
    """يجرّب موديلات الدور بالترتيب.

    taken_models: موديلات استُخدمت في الجولة نفسها؛ لا نكررها داخل الجولة الواحدة
    حتى يبقى كل عضو صوتًا مستقلًا. العضو نفسه يجوز أن يحتفظ بموديله بين الجولتين.
    avoid_models: موديلات نفضّل ألا يستخدمها هذا الدور (الحكم يتجنب موديلات الأعضاء).
    """
    errors: List[str] = []
    pool = [m for m in config["models"] if m not in taken_models]
    preferred = [m for m in pool if m not in avoid_models] or pool
    for model_id in preferred:
        budget = 1400 if stage == STAGE_REBUTTAL else 1600
        for attempt in range(2):
            meta = {
                "stage": stage,
                "role_key": config["key"],
                "role": config["role"],
                "max_tokens": budget,
            }
            text, served_model, error = backend.complete_once(model_id, prompt, meta)
            if text and served_model not in taken_models:
                problem = validate_text(text, min_chars, min_arabic)
                if not problem:
                    log(f"PASS | {stage} | {config['role']} | {served_model}", flush=True)
                    return text.strip(), served_model, ""
                error = problem
            elif text:
                error = f"Duplicate served model in this stage rejected: {served_model}"
            errors.append(f"{model_id}: {error}")
            if "truncated" in str(error).lower() and attempt == 0:
                # بعض الموديلات تصرف الميزانية على تفكير مخفي؛ نعيد بميزانية أكبر.
                budget = 3000
                continue
            if "429" in str(error) and attempt == 0:
                sleep(3)
                continue
            if "timeout" in str(error).lower() and attempt == 0:
                continue
            break
    return "", "", " | ".join(errors[-6:])


def run_council(
    cfg: CouncilInput,
    backend: Any,
    roles: Sequence[Dict[str, Any]] = ROLES,
    judge: Dict[str, Any] = JUDGE,
    log=print,
    sleep=time.sleep,
) -> CouncilRun:
    run = CouncilRun()
    stage_models: set = set()

    # 1) الجولة العمياء: لا أحد يرى أحدًا، وكل عضو بصوت موديل مختلف داخل الجولة.
    for role_cfg in roles:
        prompt = build_blind_prompt(cfg, role_cfg)
        text, model, error = ask_role(
            backend, role_cfg, prompt, stage_models, STAGE_BLIND, 120, 40, log, sleep
        )
        if text:
            stage_models.add(model)
        run.blind.append(
            StageResult(STAGE_BLIND, role_cfg["key"], role_cfg["role"], model, text, error=error)
        )

    # 2) جولة الرد: كل عضو يرى رأيه ورأي الآخرين في الجولة الأولى فقط.
    rebuttal_models: set = set()
    for role_cfg, own in zip(roles, run.blind):
        if not own.text:
            run.rebuttals.append(
                StageResult(
                    STAGE_REBUTTAL,
                    role_cfg["key"],
                    role_cfg["role"],
                    error="لم يكمل العضو الجولة الأولى، فلا رد عليه.",
                )
            )
            continue
        others = [item for item in run.blind if item.role_key != role_cfg["key"] and item.text]
        prompt = build_rebuttal_prompt(cfg, role_cfg, own, others)
        text, model, error = ask_role(
            backend, role_cfg, prompt, rebuttal_models, STAGE_REBUTTAL, 60, 20, log, sleep
        )
        if text:
            rebuttal_models.add(model)
        run.rebuttals.append(
            StageResult(
                STAGE_REBUTTAL,
                role_cfg["key"],
                role_cfg["role"],
                model,
                text,
                stance=parse_stance(text) if text else STANCE_UNKNOWN,
                error=error,
            )
        )

    # 3) الحكم: يقرأ كل شيء ويكتب الحكم.
    blind_ok = [item for item in run.blind if item.text]
    rebuttal_ok = [item for item in run.rebuttals if item.text]
    if len(blind_ok) >= 2 and rebuttal_ok:
        prompt = build_verdict_prompt(cfg, run.blind, run.rebuttals)
        member_models = {
            item.model for item in list(run.blind) + list(run.rebuttals) if item.model
        }
        text, model, error = ask_role(
            backend,
            judge,
            prompt,
            set(),
            STAGE_VERDICT,
            200,
            60,
            log,
            sleep,
            avoid_models=sorted(member_models),
        )
        run.verdict = StageResult(
            STAGE_VERDICT, judge["key"], judge["role"], model, text, error=error
        )
    else:
        run.verdict = StageResult(
            STAGE_VERDICT,
            judge["key"],
            judge["role"],
            error="لم تتوفر آراء كافية للحكم (يلزم رأيان ورد واحد على الأقل).",
        )
    return run


# --------------------------------------------------------------------------
# الإخراج
# --------------------------------------------------------------------------

def render_markdown(cfg: CouncilInput, run: CouncilRun) -> str:
    lines: List[str] = [cfg.head.rstrip(), "", OUTPUT_MARKER, ""]

    lines.append("## الجولة الأولى: آراء عمياء")
    lines.append("كل عضو أجاب على السؤال قبل أن يرى إجابات الآخرين.")
    for item in run.blind:
        lines.append("")
        lines.append(f"### {item.role}")
        if item.text:
            lines.append(item.text)
            lines.append("")
            lines.append(f"**الموديل المنفذ فعليًا:** {item.model}")
        else:
            lines.append("لم يجتز أي موديل مجاني لهذا الدور فحص جودة الإجابة؛ لم نعتمد ردًا غير صالح.")
            lines.append(f"**تفاصيل الفشل:** {item.error}")

    lines.append("")
    lines.append("## الجولة الثانية: الردود")
    lines.append("كل عضو قرأ آراء الآخرين في الجولة الأولى فقط، وأعلن هل غيّر رأيه أم تمسك به.")
    for item in run.rebuttals:
        lines.append("")
        lines.append(f"### {item.role} — {STANCE_LABELS.get(item.stance, STANCE_LABELS[STANCE_UNKNOWN])}")
        if item.text:
            lines.append(item.text)
            lines.append("")
            lines.append(f"**الموديل المنفذ فعليًا:** {item.model}")
        else:
            lines.append("لا يوجد رد معتمد لهذا العضو.")
            lines.append(f"**تفاصيل الفشل:** {item.error}")

    lines.append("")
    lines.append("## الحكم")
    lines.append("الحكم يقرأ الآراء والردود كلها ويحكم بمعيار الحكم المذكور في أعلى الملف.")
    lines.append("")
    verdict = run.verdict
    if verdict and verdict.text:
        lines.append(verdict.text)
        lines.append("")
        lines.append(f"**الموديل المنفذ فعليًا:** {verdict.model}")
    else:
        lines.append("لم يصدر حكم في هذه الجلسة.")
        lines.append(f"**تفاصيل الفشل:** {verdict.error if verdict else 'لا يوجد حكم.'}")

    if run.complete:
        lines.append("")
        lines.append(DONE_MARKER)
    else:
        done = sum(1 for item in list(run.blind) + list(run.rebuttals) if item.text)
        total = len(run.blind) + len(run.rebuttals) + 1
        lines.append("")
        lines.append(f"{PARTIAL_PREFIX} {done}/{total} -->")
    return "\n".join(lines).rstrip() + "\n"


def build_payload(cfg: CouncilInput, run: CouncilRun, backend_name: str) -> Dict[str, Any]:
    segments: List[Dict[str, Any]] = []
    order = 0
    for item in run.blind:
        if not item.text:
            continue
        order += 1
        segments.append(
            {
                "order": order,
                "stage": STAGE_BLIND,
                "role_key": item.role_key,
                "role": item.role,
                "model": item.model,
                "stance": None,
                "text": item.text,
            }
        )
    for item in run.rebuttals:
        if not item.text:
            continue
        order += 1
        segments.append(
            {
                "order": order,
                "stage": STAGE_REBUTTAL,
                "role_key": item.role_key,
                "role": item.role,
                "model": item.model,
                "stance": item.stance,
                "text": item.text,
            }
        )
    verdict = run.verdict
    if verdict and verdict.text:
        order += 1
        segments.append(
            {
                "order": order,
                "stage": STAGE_VERDICT,
                "role_key": verdict.role_key,
                "role": verdict.role,
                "model": verdict.model,
                "stance": None,
                "text": verdict.text,
            }
        )

    failures = [
        {"stage": item.stage, "role": item.role, "error": item.error}
        for item in list(run.blind) + list(run.rebuttals) + ([verdict] if verdict else [])
        if not item.text
    ]

    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "backend": backend_name,
        "complete": run.complete,
        "question": cfg.question,
        "criterion": cfg.criterion,
        "context": cfg.context,
        "segments": segments,
        "rounds": {
            STAGE_BLIND: [
                {
                    "role_key": item.role_key,
                    "role": item.role,
                    "model": item.model,
                    "text": item.text,
                    "error": item.error,
                }
                for item in run.blind
            ],
            STAGE_REBUTTAL: [
                {
                    "role_key": item.role_key,
                    "role": item.role,
                    "model": item.model,
                    "stance": item.stance,
                    "text": item.text,
                    "error": item.error,
                }
                for item in run.rebuttals
            ],
            STAGE_VERDICT: (
                {
                    "role_key": verdict.role_key,
                    "role": verdict.role,
                    "model": verdict.model,
                    "text": verdict.text,
                    "error": verdict.error,
                }
                if verdict
                else None
            ),
        },
        "failures": failures,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="محرك مجلس القرار: جولة عمياء + رد + حكم.")
    parser.add_argument("--backend", choices=["openrouter", "stub"], default="openrouter")
    parser.add_argument("--council-file", default=str(DEFAULT_COUNCIL_FILE))
    parser.add_argument("--json-out", default=str(DEFAULT_JSON_FILE))
    parser.add_argument(
        "--no-write", action="store_true", help="اعرض النتيجة بدون كتابة أي ملف."
    )
    args = parser.parse_args(argv)

    council_path = Path(args.council_file)
    if not council_path.is_file():
        print(f"Error: {council_path} was not found.", file=sys.stderr)
        return 1
    try:
        cfg = parse_council(council_path.read_text(encoding="utf-8"))
    except CouncilInputError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        if args.backend == "stub":
            backend: Any = StubBackend()
        else:
            backend = OpenRouterBackend(os.environ.get("OPENROUTER_API_KEY", ""))
    except CouncilBackendError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    run = run_council(cfg, backend)

    if not args.no_write:
        council_path.write_text(render_markdown(cfg, run), encoding="utf-8")
        payload = build_payload(cfg, run, backend.name)
        Path(args.json_out).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    total = len(run.blind) + len(run.rebuttals) + 1
    done = sum(1 for item in list(run.blind) + list(run.rebuttals) if item.text)
    if run.verdict and run.verdict.text:
        done += 1
    if run.complete:
        print(f"COUNCIL_COMPLETE: {done}/{total} نصًا (آراء + ردود + حكم) من موديلات مختلفة.")
        return 0
    failed = [item.role for item in list(run.blind) + list(run.rebuttals) if not item.text]
    print(f"COUNCIL_INCOMPLETE: {done}/{total}; failed roles: {', '.join(failed) or 'verdict'}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
